# Deploying Ante Mortem

Local dev, then production on a Hetzner CX23 (2 vCPU, 4 GB, 40 GB) of its own. Everything here is driven by the `Makefile`; run `make help` for the target list.

```
your machine ── make push-backend ──▶ GHCR image (antemortem-backend:main-<sha>)
      │                                      │
      └── make deploy-backend ── ssh ──▶ box: ./deploy.sh pulls, backs up, migrates, restarts, health-checks
                                         caddy (TLS) → backend (gunicorn) + celery + celery-beat + postgres + redis
```

Keys only ever touch the mobile app. The server stores ciphertext, emails and timestamps.

## 0. Tools

Docker (with Compose v2), Python 3.12, Node 22.13+ or 24.3+, `git`, `make`. For local Android builds: JDK 17 and the Android SDK. For production add `hcloud`, `ssh`, `age` (`age-keygen`), and an Expo account with `eas-cli` for store builds.

## 1. One-time repo prep (do this first)

The repo ships without two generated artifacts. Without them the image won't build and the database will have no tables.

```bash
# Lockfiles (the Dockerfile uses `npm ci`, which refuses to run without one)
(cd packages/crypto && npm install)
(cd packages/core && npm install)

# Migrations
pip install -r backend/requirements.txt
(cd backend && DEBUG=1 python manage.py makemigrations core)

git add -A && git commit -m "Add lockfiles and initial migrations"
```

Check: `ls backend/core/migrations/0001_initial.py packages/crypto/package-lock.json`.

## 2. Local dev

### Backend

```bash
make dev                      # Postgres, Redis, Django on :8000, Celery worker + beat; auto-migrates
curl localhost:8000/api/health/ready/
docker compose exec api python manage.py createsuperuser     # admin at /admin/
```

- With no `POSTMARK_TOKEN`, emails are printed to the `api`/`worker` logs instead of sent: `docker compose logs -f worker`.
- Code is bind-mounted, so Django reloads on save. The image's built tlock CLI stays available at `/app/crypto`.
- The web Necropolis is at `http://localhost:8000/necropolis/`.

### Tests

```bash
make test        # (runs with DEBUG=1) Django tests (SQLite fallback) + crypto tests incl. TS↔Python Shamir cross-check
```

Needs `pip install -r backend/requirements.txt` and `npm install` in `packages/crypto` first.

### Mobile

Needs Node 22.13+ or 24.3+, and for Android builds JDK 17 plus the Android SDK (Android Studio installs it). The make targets check Node and JDK and say what's wrong.

```bash
make setup-mobile     # installs the app at the pinned SDK (UPGRADE=1 moves to the newest)
git add app/package.json app/package-lock.json && git commit -m "Pin mobile deps"
make android          # builds the dev build and installs it on a USB device or emulator
make mobile           # afterwards: just start Metro for the installed dev build
```

- **Expo Go won't work.** `react-native-libsodium` is native code that Expo Go doesn't contain, so always use the dev build from `make android`.
- `make mobile` and `make android` point the app at `http://<this machine's LAN IP>:8000`, because a phone can't reach `localhost`. Override with `MOBILE_API=…`.
- `app/android/` is generated from `app.json` and gitignored. If a native build fails after a dependency or config change, run `make android-clean` to regenerate it.
- Commit `app/package.json` and `app/package-lock.json` after every setup: EAS builds install exactly what they list.
- Universal links need the real domain and don't work locally. To test the contact flow, open the scheme directly with a token from the admin: `npx uri-scheme open antemortem://c/<token> --android`.

## 3. Production, first deploy

### 3.1 Accounts and keys

| What | How |
|---|---|
| Hetzner project + API token (read/write) | `hcloud context create antemortem` |
| Two SSH keys | `ssh-keygen -t ed25519 -f ~/.ssh/antemortem_deploy` and `... -f ~/.ssh/antemortem_admin` |
| GHCR token | GitHub PAT with `write:packages`; `echo $PAT \| docker login ghcr.io -u <user> --password-stdin` |
| Postmark | A server with a stream named `antemortem`; verify the domain (SPF + DKIM), or release emails will land in spam |
| Backups | An R2 bucket `antemortem-backups` plus an API token; `age-keygen -o backup.key` and **keep `backup.key` off the box** |
| Domain | `antemortem.fyi`, auto-renew on, registrar lock on |

Make the GHCR package public after the first push (GitHub → Packages → antemortem-backend → settings). The code is open source, so the box then needs no registry login.

### 3.2 Config files

```bash
cp .hetzner.env.example .hetzner.env && chmod 600 .hetzner.env     # JUMP_IP = your static IP
mkdir -p secrets && cp .env.production.example secrets/.env.prod && chmod 600 secrets/.env.prod
cp .deploy.env.example .deploy.env
```

Fill `secrets/.env.prod`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"   # DJANGO_SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(32))"   # DB_PASSWORD
```

Also set `SITE_DOMAIN=antemortem.fyi` (the landing page), `POSTMARK_TOKEN`, `BACKUP_AGE_RECIPIENT` (the `age1…` public key from `backup.key`), and `GHCR_OWNER`. Leave `IOS_APP_ID` and `ANDROID_CERT_FINGERPRINTS` until the app is in the stores (section 5). Delete the unused `app.antemortem.fyi` CORS/CSRF entries if you like; there is no web client.

`.deploy.env` gets `PROD_HOST` once you know the IP.

### 3.3 Landing page fonts (once)

The landing page serves its own fonts, so visitors never touch Google. Download them once and commit them:

```bash
make site-fonts && git add site && git commit -m "Self-hosted landing fonts"
make site        # optional: preview at http://localhost:8080
```

### 3.4 Provision the box

Run from the machine whose IP is `JUMP_IP`. This creates the firewall, SSH key and server, bootstraps it (ufw, fail2ban, key-only SSH, swap, auto-updates, backup timer), and uploads compose, Caddyfile, scripts and `.env`.

```bash
RUN_DEPLOY=0 ./scripts/provision-hetzner.sh
```

The default server type is `cx23`; if `hcloud` rejects it, run `hcloud server-type list` and set `DN_SERVER_TYPE`. `docker-compose.prod.yml` is sized for 4 GB (memory limits total about 2.7 GB); on a bigger box raise `shared_buffers` and `WEB_CONCURRENCY`. The script prints the IP; put it in `.deploy.env` as `PROD_HOST`.

### 3.5 DNS

Add three **A records**, all pointing at the server IP: `api.antemortem.fyi` (the backend), `antemortem.fyi` (the landing page) and `www.antemortem.fyi` (redirects to the bare domain). Do it now: Caddy needs them, and port 80 reachable, to get each certificate on its first request.

### 3.6 First deploy

```bash
make deploy-backend NO_CACHE=1 FORCE=1
```

This builds the image locally, pushes it, then the box takes a pre-deploy backup, pulls, migrates, restarts and checks health. `FORCE=1` skips the clean-tree check, which needs a git upstream; drop it once the repo is on GitHub. The last step, `make health`, fails until DNS resolves. If that happens, the deploy itself still succeeded: fix DNS and run `make health`.

### 3.7 Finish setup

```bash
make superuser SU_USER=you SU_EMAIL=you@example.com SU_PASSWORD='…'   # lands in shell history; clear it
make smoke                                                            # black-box check of the public URL
curl -sI https://antemortem.fyi/ | head -1                            # landing page answers
make env-check                                                        # required vars present, values hidden
make ssh                                                              # then, ON the box, as the deploy user:
  rclone config                                                       #   create a remote named r2 (S3 API → R2)
  ./deploy.sh backup-offsite                                          #   test a real off-site backup
  systemctl list-timers | grep antemortem                             #   confirm the nightly 03:15 timer
```

The timer runs as `deploy`, so `rclone config` must be done as that user.

Restore test: download an `.age` file from R2, decrypt it with `age -d -i backup.key`, and restore it on a scratch box. A backup you've never restored is a guess.

## 4. Day to day

| Task | Command |
|---|---|
| Ship a change | `make deploy-backend` (tree must be clean and pushed) |
| Status / logs | `make status`, `make logs SVC=celery` (backend, celery, celery-beat, caddy, db) |
| Undo a bad deploy | `make rollback` (previous image; the deploy also fails loudly on a bad health check) |
| Changed `.env` on the box | edit it, then `make restart-hard` |
| Changed compose or Caddyfile | `make sync && make restart-hard` |
| Changed the landing page | `make deploy-site` (live immediately, no restart) |
| Migration drift check | `make migrate-check` |
| One-off Django command | `make manage ARGS='showmigrations'` (non-interactive), `make shell`, `make dbshell` |
| Backup now | `make backup` (dump kept on the box) / `make backup-offsite` (age-encrypted to R2) |
| Restore a dump | on the box: `./deploy.sh restore backups/<file>.sql.gz` (takes a safety backup, recreates the DB, loads the dump) |
| Wipe pre-launch data | `make db-reset I_UNDERSTAND=destroy-production-data` (asks you to retype the host) |

`make deploy-backend NO_CACHE=1` forces a fresh image build if you suspect a stale layer.

## 5. Mobile release

Store submission (listing copy, privacy answers, review notes, the Play closed-testing rule, and what to set on the server after signing) is in [store/STORE.md](store/STORE.md). In short: `make store-ios` and `make store-android` build on EAS and submit; the first Android upload is manual.

## 6. If you're not around

- SSH is locked to `JUMP_IP` in both the Hetzner firewall and `ufw`. A successor on another network can't connect until they edit the Hetzner firewall rule from the Hetzner web console and, on the box, `ufw allow from <their IP> to any port 22`. Write this in the runbook.
- What a successor needs: Hetzner login, domain registrar, GHCR, Postmark, R2, the age private key, the two SSH keys, and `secrets/.env.prod`. Keep them in a password manager with emergency access.
- The box runs unattended: Docker restart policies, automatic security updates, Caddy cert renewal, and the nightly backup timer.

## 7. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `docker build` fails at `npm ci` | No `package-lock.json` in `packages/crypto`: section 1 |
| Deploy "healthy" but pages 500, or `relation … does not exist` | No migrations committed: section 1, then redeploy |
| `make health` fails right after first deploy | DNS not pointing yet; Caddy gets the cert on the first request after it does |
| 400 Bad Request on every call | `ALLOWED_HOSTS` doesn't include the host you're calling |
| `CORS_ALLOWED_ORIGINS must be set in production` | In prod, set it in `.env`. On your own machine the process had no `DEBUG=1`: `settings.py` doesn't read `.env`, so export it or prefix the command (`DEBUG=1 python manage.py …`) |
| `deploy.sh deploy` says health HTTP 000 | `make logs SVC=backend`; if it's a bad release, `make rollback` |
| `backup-offsite` fails | `age`/`rclone` missing, no `r2` remote for the deploy user, or `BACKUP_AGE_RECIPIENT` unset |
| Emails not arriving | Postmark domain not verified, wrong stream name, or `POSTMARK_TOKEN` empty (it only logs) |
| Locked out of SSH | Your IP changed; edit the Hetzner firewall and use the web console |

## 8. Make targets

`dev` `test` `setup-mobile` · `push-backend` `deploy-backend` `deploy-mobile` · `status` `logs` `rollback` `restart` `restart-hard` `ssh` `root-ssh` `shell` `dbshell` `manage` · `backup` `backup-offsite` `migrate` `migrate-check` `superuser` · `health` `smoke` `env-check` · `sync` · `db-reset`. `make help` prints one-line descriptions.

## Not covered yet

- The end-to-end release flow (seal → miss check-ins → cooling-off → attest → open) on the drand testnet. Run it before real users.
- The successor runbook (`RUNBOOK.md`) with the actual account details.
