#!/bin/bash
# Ante Mortem — server-side deploy helper. Lives at /opt/antemortem/deploy.sh.
#
#   ./deploy.sh status | deploy <tag> | rollback | logs [svc] | restart [svc] | restart-hard
#   ./deploy.sh run [flags] <svc> <cmd…> one-shot in a throwaway container at the deployed tag
#   ./deploy.sh backup | backup-offsite | restore <file.sql.gz> | reset-db | notify <subject> [body]
#   ./deploy.sh shell | dbshell | smoke [url] | env-check | prune | test-email <to> | tlock-test | latest-backup
set -euo pipefail
COMPOSE="docker compose -f docker-compose.prod.yml"
cd "$(dirname "$0")"
[ -f .env ] && chmod 600 .env   # secrets: readable by the deploy user only

# A missing key is "", not an error: under pipefail a failed grep would kill the script silently.
read_env() { [ -f .env ] || return 0; { grep -E "^${1}=" .env || true; } | head -1 | cut -d= -f2- | sed -E 's/^"([^"]*)"$/\1/'; }
DB_USER="$(read_env DB_USER)"; DB_USER="${DB_USER:-antemortem}"
DB_NAME="$(read_env DB_NAME)"; DB_NAME="${DB_NAME:-antemortem}"
GHCR_OWNER="$(read_env GHCR_OWNER)"
BACKUP_REMOTE="$(read_env BACKUP_RCLONE_REMOTE)"   # e.g. r2:antemortem-backups

G='\033[0;32m'; Y='\033[1;33m'; R='\033[0;31m'; N='\033[0m'
info() { echo -e "${G}[+]${N} $1"; }; warn() { echo -e "${Y}[!]${N} $1"; }; err() { echo -e "${R}[✗]${N} $1"; }
health() { $COMPOSE exec -T backend curl -sf -o /dev/null -w "%{http_code}" http://localhost:8000/api/health/ready/ 2>/dev/null || echo 000; }
# A cold start (entrypoint waits for the DB, gunicorn boots 3 workers) can take longer than a fixed sleep.
wait_healthy() { local s; for _ in $(seq 1 30); do s=$(health); [ "$s" = 200 ] && break; sleep 2; done; echo "$s"; }
# Prints the new dump's path, or fails: a half-written dump must never pass for a backup.
# Keeps the newest 10 local dumps, and none older than 30 days (deleted accounts leave backups within 30 days).
dump() {
  mkdir -p backups; local f; f="backups/$1_$(date +%Y%m%d_%H%M%S).sql.gz"
  if ! $COMPOSE exec -T db pg_dump -U "$DB_USER" "$DB_NAME" | gzip > "$f" || ! gzip -t "$f"; then
    rm -f "$f"; err "pg_dump failed" >&2; return 1
  fi
  ls -t backups/*.sql.gz | tail -n +11 | xargs -r rm -f
  find backups -name '*.sql.gz' -mtime +30 -delete
  echo "$f"
}
# Email the operator through the running app (it holds the mail credentials).
notify() {
  $COMPOSE exec -T -e SUBJ="$1" -e BODY="$2" backend python manage.py shell -c \
    "import os; from core import mail; from django.conf import settings; mail.try_send(settings.OPS_EMAIL, 'Ante Mortem: ' + os.environ['SUBJ'], os.environ['BODY'] or os.environ['SUBJ'])" \
    >/dev/null 2>&1 || err "couldn't email: $1"
}
app_up() { $COMPOSE up -d --no-deps "$@"; }
deployed_tag() { cat .current-deploy 2>/dev/null || echo main; }
APP_SVCS="backend celery celery-beat"
INGRESS="caddy"
REQUIRED_ENV="DJANGO_SECRET_KEY DOMAIN DB_NAME DB_USER DB_PASSWORD GHCR_OWNER ALLOWED_HOSTS CORS_ALLOWED_ORIGINS APP_URL POSTMARK_TOKEN OPS_EMAIL"
# Not fatal, but missing ones lock you out of admin (GEO_ALLOW_IPS) or turn off off-site backups.
RECOMMENDED_ENV="GEO_ALLOW_IPS BACKUP_RCLONE_REMOTE BACKUP_AGE_RECIPIENT"

case "${1:-help}" in
  status)
    echo "Current:  $(cat .current-deploy 2>/dev/null || echo unknown)"
    echo "Previous: $(cat .previous-deploy 2>/dev/null || echo none)"; echo
    $COMPOSE ps; echo
    df -h / | tail -1 | awk '{print "Disk:", $3, "/", $2, "("$5")"}'
    $COMPOSE exec -T backend curl -sf http://localhost:8000/api/health/ready/ | python3 -m json.tool || err "backend unreachable" ;;

  deploy)
    TAG="${2:?usage: deploy <tag>}"; [ -n "$GHCR_OWNER" ] || { err "GHCR_OWNER missing from .env"; exit 1; }
    info "Deploying $TAG"
    B=$(dump pre-deploy) || { err "Backup failed, so nothing was deployed"; exit 1; }
    info "Pre-deploy backup: $B"
    export DEPLOY_TAG="$TAG"
    $COMPOSE pull backend celery celery-beat $INGRESS
    $COMPOSE run --rm backend python manage.py migrate --noinput
    # Recorded only once the image exists and migrated, so a bad tag never becomes "current".
    CUR=$(cat .current-deploy 2>/dev/null || true); [ -n "$CUR" ] && [ "$CUR" != "$TAG" ] && echo "$CUR" > .previous-deploy
    echo "$TAG" > .current-deploy
    app_up backend; wait_healthy >/dev/null; app_up celery celery-beat $INGRESS
    S=$(wait_healthy); if [ "$S" = 200 ]; then info "✅ $TAG healthy"; else warn "health HTTP $S — consider ./deploy.sh rollback"; exit 1; fi
    docker image prune -f --filter "until=72h" >/dev/null || true ;;

  rollback)
    PREV=$(cat .previous-deploy 2>/dev/null || true); [ -n "$PREV" ] || { err "no previous tag"; exit 1; }
    warn "Rolling back $(cat .current-deploy) → $PREV"
    export DEPLOY_TAG="$PREV"; app_up backend celery celery-beat; echo "$PREV" > .current-deploy
    S=$(wait_healthy); [ "$S" = 200 ] && info "✅ rollback healthy" || { err "health HTTP $S"; exit 1; } ;;

  logs)     $COMPOSE logs -f --tail=100 "${2:-backend}" ;;
  backup)   B=$(dump manual) || exit 1; info "Backup: $B" ;;
  notify)   notify "${2:?usage: notify <subject> [body]}" "${3:-}" ;;

  backup-offsite)
    # Encrypted with age to the public key in .env, pushed with rclone. The ciphertext in the
    # DB is useless without user keys, but the dump still carries emails + schedules — encrypt it.
    [ -n "$BACKUP_REMOTE" ] || { err "BACKUP_RCLONE_REMOTE not set in .env"; exit 1; }
    AGE_PUB="$(read_env BACKUP_AGE_RECIPIENT)"; [ -n "$AGE_PUB" ] || { err "BACKUP_AGE_RECIPIENT not set"; exit 1; }
    # Host tools if installed, otherwise containers: age is in the backend image, rclone has an official image
    # (configure it once as this user: docker run --rm -it -v ~/.config/rclone:/config/rclone rclone/rclone:1.68 config).
    F=$(dump offsite) || exit 1
    # Written to .part first, so a failed encryption never leaves a file that passes for a backup.
    if command -v age >/dev/null; then age -r "$AGE_PUB" -o "$F.age.part" "$F"
    else DEPLOY_TAG="$(deployed_tag)" $COMPOSE run --rm -T --no-deps --entrypoint age backend -r "$AGE_PUB" < "$F" > "$F.age.part"; fi \
      || { rm -f "$F" "$F.age.part"; err "encryption failed"; exit 1; }
    mv "$F.age.part" "$F.age"; rm -f "$F"
    # Off-site copies are pruned after 30 days so deleted accounts leave the backups too (the privacy
    # policy promises this). Change both together.
    if command -v rclone >/dev/null; then
      rclone copy "$F.age" "$BACKUP_REMOTE/db/" && rclone delete --min-age 30d "$BACKUP_REMOTE/db/"
    else
      RC=(docker run --rm -v "$HOME/.config/rclone:/config/rclone:ro" -v "$PWD/backups:/data:ro" rclone/rclone:1.68)
      "${RC[@]}" copy "/data/$(basename "$F.age")" "$BACKUP_REMOTE/db/" && "${RC[@]}" delete --min-age 30d "$BACKUP_REMOTE/db/"
    fi
    info "Uploaded $(basename "$F.age"); off-site copies older than 30 days removed"
    ls -t backups/offsite_*.age | tail -n +8 | xargs -r rm -f
    find backups -name '*.age' -mtime +30 -delete ;;

  restore)
    F="${2:-}"; [ -f "$F" ] || { err "usage: restore <backup.sql.gz>"; ls -lh backups/*.sql.gz 2>/dev/null | tail; exit 1; }
    warn "DESTRUCTIVE: replaces the DB with $F"; read -rp "Type 'yes': " C; [ "$C" = yes ] || exit 1
    B=$(dump pre-restore) || exit 1; info "Safety backup: $B"   # before stopping, so a failed dump leaves prod up
    $COMPOSE stop backend celery celery-beat
    trap 'err "Restore failed. The app is stopped. Load the safety backup: ./deploy.sh restore $B"' ERR
    $COMPOSE exec -T db psql -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 \
      -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='$DB_NAME' AND pid<>pg_backend_pid();" \
      -c "DROP DATABASE IF EXISTS \"$DB_NAME\";" -c "CREATE DATABASE \"$DB_NAME\" OWNER \"$DB_USER\";"
    gunzip -c "$F" | $COMPOSE exec -T db psql -q -U "$DB_USER" -d "$DB_NAME" -v ON_ERROR_STOP=1 >/dev/null
    # An older dump on newer code: bring its schema up to date.
    DEPLOY_TAG="$(deployed_tag)" $COMPOSE run --rm backend python manage.py migrate --noinput
    trap - ERR
    $COMPOSE start backend celery celery-beat; info "health HTTP $(wait_healthy)" ;;

  run)
    # Everything after `run` goes to `docker compose run --rm`, so -e/-v flags before the
    # service name work: ./deploy.sh run -e FOO=1 backend python manage.py …
    shift; [ $# -gt 0 ] || { err "usage: run [flags] <service> <cmd…>"; exit 1; }
    DEPLOY_TAG="$(deployed_tag)" $COMPOSE run --rm "$@" ;;

  restart-hard)
    info "Force-recreating $APP_SVCS $INGRESS at $(deployed_tag) (re-reads .env)"
    DEPLOY_TAG="$(deployed_tag)" $COMPOSE up -d --force-recreate $APP_SVCS $INGRESS
    S=$(wait_healthy); [ "$S" = 200 ] && info "✅ healthy" || { err "health HTTP $S"; exit 1; } ;;

  env-check)
    rc=0
    for v in $REQUIRED_ENV; do
      if grep -qE "^${v}=." .env 2>/dev/null; then echo "  ✓ $v"; else echo "  ✗ $v"; rc=1; fi
    done
    for v in $RECOMMENDED_ENV; do grep -qE "^${v}=." .env 2>/dev/null && echo "  ✓ $v" || echo "  ! $v (recommended)"; done
    exit $rc ;;

  shell)    $COMPOSE exec backend python manage.py shell ;;
  latest-backup) { ls -t backups/${2:-}* 2>/dev/null || true; } | grep -E '\.(sql\.gz|age)$' | head -1 || true ;;

  test-email)
    TO="${2:?usage: test-email <to>}"
    $COMPOSE exec -T -e TO="$TO" backend python manage.py shell -c \
      "import os; from core import mail; mail.send(os.environ['TO'], 'Ante Mortem: test email', 'Postmark works from production.')" \
      && info "sent to $TO" ;;

  tlock-test)
    # Seal to a drand round 30 s out, wait, open it with the same CLI the release path uses.
    info "Sealing to a round 30 s out, then opening it (about 40 s)"
    $COMPOSE exec -T backend sh -c 'cd /app/crypto && node --input-type=module -e "
import { timelockEncrypt, roundAt, mainnetClient } from \"tlock-js\";
const c = mainnetClient(); const r = roundAt(Date.now() + 30000, await c.chain().info());
process.stdout.write(await timelockEncrypt(r, Buffer.from(\"ok\"), c));" > /tmp/ct && sleep 40 &&
      test "$(node dist/cli.js tlock-decrypt quicknet "$(base64 -w0 /tmp/ct)" | base64 -d)" = ok' \
      && info "✅ drand time lock works" || { err "time lock failed"; exit 1; } ;;
  dbshell)  $COMPOSE exec db psql -U "$DB_USER" "$DB_NAME" ;;
  restart)  $COMPOSE restart ${2:-} ;;
  smoke)    ./post-deploy-smoke.sh "${2:-http://localhost:8000}" ;;

  prune)
    # No --volumes: never risk the database volume. Rollback re-pulls any image this removes.
    warn "Removes stopped containers, unused images and build cache."; read -rp "Type 'yes': " C; [ "$C" = yes ] || exit 1
    docker system prune -af ;;

  reset-db)
    warn "DESTRUCTIVE: drops '$DB_NAME'. Pre-launch only."; read -rp "Type 'yes': " C; [ "$C" = yes ] || exit 1
    B=$(dump pre-reset) || exit 1; info "Safety backup: $B"
    $COMPOSE stop backend celery celery-beat
    $COMPOSE exec -T db psql -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 \
      -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='$DB_NAME' AND pid<>pg_backend_pid();" \
      -c "DROP DATABASE IF EXISTS \"$DB_NAME\";" -c "CREATE DATABASE \"$DB_NAME\" OWNER \"$DB_USER\";"
    DEPLOY_TAG="$(deployed_tag)" $COMPOSE run --rm backend python manage.py migrate --noinput
    DEPLOY_TAG="$(deployed_tag)" $COMPOSE up -d $APP_SVCS; info "health HTTP $(wait_healthy)" ;;

  *) sed -n '3,7p' "$0" ;;
esac
