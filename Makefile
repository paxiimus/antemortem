# Ante Mortem deployment driver — run from repo root.
#
# Wraps ./deploy.sh on the production box (rolling restarts, backups, rollback, restore) and adds
# the local steps the box can't do: image build, landing page build, mobile builds, and creating or
# destroying the Hetzner server itself.
#
# ── First-time setup ────────────────────────────────────────────────
#   1. cp .deploy.env.example .deploy.env and fill it in (overrides the defaults below).
#   2. cp .hetzner.env.example .hetzner.env (HCLOUD_TOKEN or an active `hcloud context`, JUMP_IP).
#   3. secrets/.env.prod filled in; optional secrets/rclone.conf (remote "r2") for backups.
#   4. `docker login ghcr.io` works; `npx wrangler login` for the landing page.
#
# ── Cheat sheet ────────────────────────────────────────────────────
#  Iterate (the everyday loop):
#   make deploy                Backend + landing page in one shot
#   make deploy-backend        Build → push → box pulls, migrates, restarts
#   make deploy-backend-fresh  Same, --no-cache
#   make deploy-site           Landing page → Cloudflare Pages
#   make redeploy              Re-pull and restart a tag already in GHCR (TAG=, default main)
#   make rollback              Previous image
#   make env-push              Push secrets/.env.prod to the box and recreate (backs up the old .env)
#   make env-diff              Which keys differ between secrets/.env.prod and the box (no values)
#   make sync                  Push deploy.sh, smoke, compose, Caddyfile
#
#  Wipe and start again:
#   make db-reset              DESTRUCTIVE: drop + recreate the DB, migrate (keeps the box)
#   make rebuild-all           DESTRUCTIVE: fresh image → deploy → db-reset → superuser
#   make server-destroy        DESTRUCTIVE: off-site backup, pull it here, delete the Hetzner server
#   make server-up             Create the server (or resume), bootstrap, first deploy
#   make server-rebuild        server-destroy → server-up → superuser (same IP, so DNS stays)
#   make restore FILE=…        Restore a dump from ./backups (.sql.gz, or .age with IDENTITY=)
#
#  Operate:
#   make status | deployed | logs [SVC=] | logs-recent | restart [SVC=] | restart-hard
#   make ssh | root-ssh | shell | dbshell | manage ARGS='…' | prune
#
#  Data:
#   make backup | backup-offsite | backup-pull | backups | migrate | migrate-check
#
#  Check:
#   make health | smoke | env-check | container-env | test-email EMAIL= | tlock-test
#
#  Mobile:
#   make apk | apk-local | apk-install | deploy-mobile [PLATFORM=ios] | store-android | store-ios
#   make mobile | android | android-clean | setup-mobile
#
#  Local:
#   make dev | test | site | site-preview | info | help

# ── Configuration ───────────────────────────────────────────────────
-include .deploy.env

GHCR_OWNER    ?= paxiimus
PROD_HOST     ?=
SSH_KEY       ?= ~/.ssh/antemortem_deploy
ADMIN_KEY     ?= ~/.ssh/antemortem_admin
PROD_API      ?= https://api.antemortem.fyi
SITE_DOMAIN   ?= antemortem.fyi
PAGES_PROJECT ?= antemortem
APP_DIR       ?= /opt/antemortem
SERVER_NAME   ?= antemortem-prod
IP_NAME       ?= antemortem-ip
IDENTITY      ?= backup.key
SHA           := $(shell git rev-parse HEAD 2>/dev/null || echo nogit)
SHORT         := $(shell git rev-parse --short HEAD 2>/dev/null || echo nogit)

IMAGE  := ghcr.io/$(GHCR_OWNER)/antemortem-backend
SSH    := ssh -i $(SSH_KEY) deploy@$(PROD_HOST)
SCP    := scp -i $(SSH_KEY)
# Remote commands sit in a double-quoted SSH string: escape a literal $ as \$$.
remote  = $(SSH) "cd $(APP_DIR) && $(1)"
ops     = $(call remote,./deploy.sh $(1))
# hcloud with the token from .hetzner.env (or the active hcloud context).
HCLOUD := set -a; [ -f .hetzner.env ] && . ./.hetzner.env; set +a; hcloud
# Typed confirmation for anything destructive: $(1) = phrase for I_UNDERSTAND.
define guard
	@[ "$(I_UNDERSTAND)" = "$(1)" ] || { printf "\033[31m❌ Guard 1/2.\033[0m Re-run with \033[1mI_UNDERSTAND=$(1)\033[0m\n"; exit 1; }
	@printf "  Guard 2/2: type the production host (\033[1m%s\033[0m): " "$(PROD_HOST)"; read H; \
		[ "$$H" = "$(PROD_HOST)" ] || { printf "\033[31m❌ Host mismatch, aborted.\033[0m\n"; exit 1; }
endef
# Cloudflare Pages deploy, retrying once after a fresh `wrangler login` if the auth is stale.
define pages_deploy
out=$$(cd site && npx --yes wrangler@4 pages deploy dist --project-name=$(PAGES_PROJECT) --branch=main --commit-dirty=true 2>&1); rc=$$?; printf '%s\n' "$$out"; \
if [ $$rc -ne 0 ]; then \
  if printf '%s' "$$out" | grep -qiE 'code: 10000|authentication error|retrieve account|not authenticated|wrangler login'; then \
    printf '\n⚠ Cloudflare auth rejected: logging in again and retrying once\n'; \
    npx --yes wrangler@4 logout >/dev/null 2>&1 || true; npx --yes wrangler@4 login && \
    (cd site && npx --yes wrangler@4 pages deploy dist --project-name=$(PAGES_PROJECT) --branch=main --commit-dirty=true); \
  else exit $$rc; fi; \
fi
endef

.DEFAULT_GOAL := help
.PHONY: $(shell awk -F: '/^[a-z][a-z0-9_-]*:/ {print $$1}' $(MAKEFILE_LIST))

# ══════════════════════════════════════════════════════════════════════
#  HELP & INFO
# ══════════════════════════════════════════════════════════════════════

help:  ## Show available targets
	@printf "\nAnte Mortem commands:\n\n"
	@awk -F':.*##' '/^[a-z][a-z0-9_-]*:.*##/ {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@printf "\nPROD_HOST=%s  GHCR_OWNER=%s\n\n" "$(or $(PROD_HOST),unset)" "$(GHCR_OWNER)"

info:  ## Show resolved config
	@printf "PROD_HOST:     %s\nPROD_API:      %s\nSITE_DOMAIN:   %s\nPAGES_PROJECT: %s\n" "$(PROD_HOST)" "$(PROD_API)" "$(SITE_DOMAIN)" "$(PAGES_PROJECT)"
	@printf "SERVER_NAME:   %s\nIP_NAME:       %s\nIMAGE:         %s\nSHA:           %s\n" "$(SERVER_NAME)" "$(IP_NAME)" "$(IMAGE)" "$(SHORT)"
	@printf "SSH_KEY:       %s\n.deploy.env:   %s\n.hetzner.env:  %s\n" "$(SSH_KEY)" "$$([ -f .deploy.env ] && echo yes || echo no)" "$$([ -f .hetzner.env ] && echo yes || echo no)"

deployed: check-config  ## What's running on prod
	@$(call remote,echo \"Current:  \$$(cat .current-deploy 2>/dev/null || echo unknown)\" && echo \"Previous: \$$(cat .previous-deploy 2>/dev/null || echo none)\" && echo && docker compose -f docker-compose.prod.yml ps --format 'table {{.Name}}\t{{.Image}}\t{{.Status}}')

# ══════════════════════════════════════════════════════════════════════
#  LOCAL
# ══════════════════════════════════════════════════════════════════════

dev:  ## Local stack (Postgres, Redis, Django with auto-migrate, worker + beat)
	docker compose up

test:  ## Backend tests + crypto tests (incl. the TS↔Python Shamir cross-check)
	cd backend && DEBUG=1 python manage.py test
	cd packages/crypto && npm test

site:  ## Landing page dev server at http://localhost:4321
	cd site && npm ci && npm run dev

site-preview: build-site  ## Build the landing page, then serve the build locally
	cd site && npx astro preview

# ══════════════════════════════════════════════════════════════════════
#  DEPLOY
# ══════════════════════════════════════════════════════════════════════

deploy: deploy-backend deploy-site  ## Backend + landing page
	@printf "\n\033[32m✓ Full deploy complete @ %s\033[0m\n" "$(SHORT)"

deploy-backend: check-config check-clean push-backend  ## Build → push → box pulls, migrates, restarts
	@printf "\n→ Deploying main-$(SHORT) to $(PROD_HOST)\n"
	@$(call ops,deploy main-$(SHA))
	@$(MAKE) -s health

deploy-backend-fresh:  ## Same, with --no-cache (fixes stale Docker layers)
	@$(MAKE) deploy-backend NO_CACHE=1

redeploy: check-config  ## Re-pull and restart a tag already in GHCR, no build (TAG=main-<sha>, default main)
	@$(call ops,deploy $(or $(TAG),main))
	@$(MAKE) -s health

deploy-site: build-site  ## Landing page → Cloudflare Pages (first time: npx wrangler login). Refuses while privacy/terms have placeholders
	@! grep -l '\[YOUR FULL NAME\]' site/src/pages/*.astro || { printf "\033[31m❌ Put your legal name in the files above first.\033[0m\n"; exit 1; }
	@printf "\n→ Deploying the landing page to Cloudflare Pages\n"
	@$(pages_deploy)
	@curl -sfo /dev/null https://$(SITE_DOMAIN)/ && printf "\033[32m✓ https://$(SITE_DOMAIN)/\033[0m\n" || echo "deployed; https://$(SITE_DOMAIN)/ isn't answering yet (custom domain still being set up?)"

# ══════════════════════════════════════════════════════════════════════
#  BUILD
# ══════════════════════════════════════════════════════════════════════

push-backend:  ## Build + push the backend image to GHCR (NO_CACHE=1 to bypass the cache)
	@printf "→ Building backend image @ $(SHORT) $(if $(NO_CACHE),(no cache),)\n"
	docker build $(if $(NO_CACHE),--no-cache,) -f backend/Dockerfile.prod --build-arg GIT_SHA=$(SHA) \
		-t $(IMAGE):main -t $(IMAGE):main-$(SHA) .
	docker push $(IMAGE):main-$(SHA)
	docker push $(IMAGE):main

push-backend-fresh:  ## Build --no-cache + push
	@$(MAKE) push-backend NO_CACHE=1

build-site:  ## Build the landing page into site/dist
	cd site && npm ci && npm run build

# ══════════════════════════════════════════════════════════════════════
#  ITERATE ON THE BOX
# ══════════════════════════════════════════════════════════════════════

env-push: check-config  ## secrets/.env.prod → box .env (old one kept as .env.bak), then recreate containers
	@[ -f secrets/.env.prod ] || { echo "❌ secrets/.env.prod missing"; exit 1; }
	@$(call remote,cp -p .env .env.bak 2>/dev/null; true)
	@$(SCP) secrets/.env.prod deploy@$(PROD_HOST):$(APP_DIR)/.env
	@$(call remote,chmod 600 .env .env.bak 2>/dev/null; true)
	@printf "\033[32m✓ .env pushed\033[0m (previous: .env.bak on the box)\n"
	@$(MAKE) -s restart-hard

env-diff: check-config  ## Keys that differ between secrets/.env.prod and the box's .env (never prints values)
	@$(SSH) "cat $(APP_DIR)/.env" | python3 -c 'import sys,hashlib; \
	p=lambda t:{l.split("=",1)[0]:hashlib.sha256(l.split("=",1)[1].encode()).hexdigest() for l in t.splitlines() if "=" in l and not l.lstrip().startswith("#")}; \
	box=p(sys.stdin.read()); loc=p(open("secrets/.env.prod").read()); \
	d=[("only here",k) for k in loc.keys()-box.keys()]+[("only on box",k) for k in box.keys()-loc.keys()]+[("differs",k) for k in loc.keys()&box.keys() if loc[k]!=box[k]]; \
	[print(f"  {a:12} {k}") for a,k in sorted(d)] or print("  ✓ identical")'

sync: check-config  ## Push deploy.sh, smoke, compose and Caddyfile to the box
	@$(SCP) scripts/deploy.sh scripts/post-deploy-smoke.sh docker-compose.prod.yml Caddyfile deploy@$(PROD_HOST):$(APP_DIR)/
	@$(call remote,chmod +x deploy.sh post-deploy-smoke.sh)
	@printf "\033[32m✓ synced\033[0m — compose or Caddyfile changes need: make restart-hard\n"

# ══════════════════════════════════════════════════════════════════════
#  OPERATE
# ══════════════════════════════════════════════════════════════════════

status: check-config  ## Containers, disk, health
	@$(call ops,status)

logs: check-config  ## Tail logs (SVC=backend|celery|celery-beat|caddy|db|redis)
	@$(call ops,logs $(or $(SVC),backend))

logs-recent: check-config  ## Last 200 lines, no follow (SVC=)
	@$(call remote,docker compose -f docker-compose.prod.yml logs --tail=200 $(or $(SVC),backend))

rollback: check-config  ## Previous image
	@$(call ops,rollback)

restart: check-config  ## Restart services without a new image (SVC= for one)
	@$(call ops,restart $(SVC))

restart-hard: check-config  ## Force-recreate app + Caddy (re-reads .env)
	@$(call ops,restart-hard)

ssh: check-config  ## Shell on the box
	$(SSH)

root-ssh: check-config  ## Root shell via the admin key (CMD='…' for a one-off)
	ssh -i $(ADMIN_KEY) root@$(PROD_HOST) $(if $(CMD),"$(CMD)")

shell: check-config  ## Django shell
	@$(SSH) -t "cd $(APP_DIR) && ./deploy.sh shell"

dbshell: check-config  ## psql
	@$(SSH) -t "cd $(APP_DIR) && ./deploy.sh dbshell"

manage: check-config  ## One-off manage.py at the deployed tag (ARGS='…')
	@$(call ops,run backend python manage.py $(ARGS))

prune: check-config  ## Aggressive Docker cleanup on the box (asks first)
	@$(SSH) -t "cd $(APP_DIR) && ./deploy.sh prune"

# ══════════════════════════════════════════════════════════════════════
#  DATA
# ══════════════════════════════════════════════════════════════════════

backup: check-config  ## pg_dump on the box (./backups there)
	@$(call ops,backup)

backup-offsite: check-config  ## age-encrypted dump → R2
	@$(call ops,backup-offsite)

backups: check-config  ## List dumps on the box and in R2
	@$(call remote,ls -lht backups/ 2>/dev/null | head -15; R=\$$(grep -E '^BACKUP_RCLONE_REMOTE=' .env | cut -d= -f2-); [ -n \"\$$R\" ] && echo && echo \"R2 (\$$R/db):\" && rclone lsl \"\$$R/db/\" 2>/dev/null | sort -k2 | tail -10 || true)

backup-pull: check-config  ## Download the newest encrypted dump from the box into ./backups
	@F=$$($(call ops,latest-backup offsite_)); [ -n "$$F" ] || { echo "❌ no offsite_*.age on the box: make backup-offsite"; exit 1; }; \
	mkdir -p backups && $(SCP) deploy@$(PROD_HOST):$(APP_DIR)/$$F backups/ && printf "\033[32m✓ backups/%s\033[0m\n" "$$(basename $$F)"

restore: check-config  ## DESTRUCTIVE: replace the prod DB with a local dump (FILE=backups/x.sql.gz, or .age + IDENTITY=backup.key)
	@[ -f "$(FILE)" ] || { echo "❌ FILE=backups/<dump>.sql.gz or .sql.gz.age"; ls -t backups/ 2>/dev/null | head -5; exit 1; }
	@T=$$(mktemp -d); trap 'rm -rf $$T' EXIT; N=restore_$$(date +%Y%m%d_%H%M%S).sql.gz; \
	case "$(FILE)" in *.age) [ -f "$(IDENTITY)" ] || { echo "❌ IDENTITY=$(IDENTITY) not found"; exit 1; }; \
	  age -d -i "$(IDENTITY)" -o $$T/$$N "$(FILE)" || exit 1 ;; *) cp "$(FILE)" $$T/$$N ;; esac; \
	gzip -t $$T/$$N || { echo "❌ not a valid .sql.gz"; exit 1; }; \
	$(SCP) $$T/$$N deploy@$(PROD_HOST):$(APP_DIR)/backups/ && \
	$(SSH) -t "cd $(APP_DIR) && ./deploy.sh restore backups/$$N; rm -f backups/$$N"

migrate: check-config  ## Apply migrations (deploy already does this)
	@$(call ops,run backend python manage.py migrate --noinput)

migrate-check: check-config  ## Drift guard: models with no migration
	@$(call ops,run backend python manage.py makemigrations --check --dry-run) && printf "\033[32m✓ no drift\033[0m\n"

superuser: check-config  ## Create an admin login (asks for the password: it never lands in shell history)
	@$(SSH) -t "cd $(APP_DIR) && ./deploy.sh run backend python manage.py createsuperuser"

# ══════════════════════════════════════════════════════════════════════
#  CHECK
# ══════════════════════════════════════════════════════════════════════

health:  ## Probe /api/health/ready/ via the public URL (exempt from the UK block)
	@printf "→ $(PROD_API)/api/health/ready/\n"
	@B=$$(curl -sf $(PROD_API)/api/health/ready/); if [ -n "$$B" ]; then echo "$$B" | python3 -m json.tool; \
	else printf "\033[31m❌ health failed\033[0m\n"; curl -si $(PROD_API)/api/health/ready/ | head -5; exit 1; fi

smoke: check-config  ## Black-box smoke from the box against the public URL (so the UK block doesn't get in the way)
	@$(call remote,./post-deploy-smoke.sh $(PROD_API))

env-check: check-config  ## Required vars present in the box's .env (no values shown)
	@$(call ops,env-check)

container-env: check-config  ## Non-secret env the backend container sees
	@$(call remote,docker compose -f docker-compose.prod.yml exec -T backend env | grep -E '^(DJANGO_|ANTEMORTEM_|DOMAIN|APP_URL|ALLOWED_|CORS_|GEO_|ADMIN_|NUM_PROXIES|DB_NAME|DB_USER|OPS_|REPORTS_)' | sed -E 's/(SECRET|TOKEN|PASSWORD|KEY)([A-Z_]*)=.*/\1\2=<redacted>/' | sort)

test-email: check-config  ## Send a test email through Postmark (EMAIL=you@…)
	@[ -n "$(EMAIL)" ] || { echo "❌ EMAIL=you@example.com"; exit 1; }
	@$(call ops,test-email $(EMAIL))

tlock-test: check-config  ## Seal and open a drand time lock from the box (about 40 s)
	@$(call ops,tlock-test)

# ══════════════════════════════════════════════════════════════════════
#  MOBILE
# ══════════════════════════════════════════════════════════════════════

# A phone can't reach "localhost", so dev builds point at this machine's LAN address.
LAN_IP     := $(shell (hostname -I 2>/dev/null || ipconfig getifaddr en0 2>/dev/null) | awk '{print $$1}')
MOBILE_API ?= http://$(LAN_IP):8000
APK        := builds/antemortem-$(SHORT).apk
LOCAL_APK  := builds/antemortem-local.apk

setup-mobile:  ## Install/realign the Expo app (UPGRADE=1 moves to the newest SDK)
	./scripts/setup-mobile.sh $(if $(UPGRADE),--upgrade,)

mobile:  ## Metro for an installed dev build, API on this machine (MOBILE_API=, CLEAR=1)
	cd app && EXPO_PUBLIC_API_URL=$(MOBILE_API) npx expo start --dev-client $(if $(CLEAR),--clear,)

android: check-jdk  ## Build + install the dev build on a USB device or emulator
	cd app && EXPO_PUBLIC_API_URL=$(MOBILE_API) npx expo run:android

android-clean: check-jdk  ## Same, after regenerating app/android
	cd app && npx expo prebuild --clean --platform android && EXPO_PUBLIC_API_URL=$(MOBILE_API) npx expo run:android

apk: check-jdk  ## Installable APK against prod, built locally (no EAS minutes) → builds/
	mkdir -p builds && cd app && eas build --platform android --profile preview --local --output ../$(APK)
	@echo "→ $(APK)"

apk-local: check-jdk  ## Release APK against the local Docker backend; installs beside the real app
	cd app && APP_VARIANT=local npx expo prebuild --clean --platform android
	cd app/android && APP_VARIANT=local EXPO_PUBLIC_API_URL=$(MOBILE_API) ./gradlew assembleRelease
	mkdir -p builds && cp app/android/app/build/outputs/apk/release/app-release.apk $(LOCAL_APK)
	cd app && npx expo prebuild --clean --platform android
	@echo "→ $(LOCAL_APK), talking to $(MOBILE_API). Install: make apk-install"

apk-install:  ## Install the newest APK in builds/ over USB
	adb install -r "$$(ls -t builds/*.apk | head -1)"

deploy-mobile:  ## EAS cloud preview build (PLATFORM=ios for iOS; burns EAS minutes)
	@printf "\033[33m! EAS builds use monthly quota\033[0m\n"
	cd app && eas build --platform $(or $(PLATFORM),android) --profile preview

store-android:  ## Play bundle on EAS → closed-testing track (first upload is manual: deploy/store/STORE.md)
	cd app && eas build --platform android --profile production --auto-submit

store-ios:  ## App Store build on EAS → App Store Connect
	cd app && eas build --platform ios --profile production --auto-submit

# ══════════════════════════════════════════════════════════════════════
#  SERVER (Hetzner)
# ══════════════════════════════════════════════════════════════════════

server-up:  ## Create the server (or resume), bootstrap, first deploy. Reuses the reserved IP. FRESH=0 to use the build cache
	@./scripts/provision-hetzner.sh

server-info:  ## Server, reserved IP and firewall as Hetzner sees them
	@$(HCLOUD) server describe $(SERVER_NAME) -o format='{{.Name}}  {{.Status}}  {{.ServerType.Name}}  {{.PublicNet.IPv4.IP}}  created {{.Created}}' 2>/dev/null || echo "no server $(SERVER_NAME)"
	@$(HCLOUD) primary-ip describe $(IP_NAME) -o format='{{.Name}}  {{.IP}}  assigned to: {{.AssigneeID}}' 2>/dev/null || echo "no reserved IP $(IP_NAME)"

# ══════════════════════════════════════════════════════════════════════
#  DANGER ZONE  (destructive)
# ══════════════════════════════════════════════════════════════════════

db-reset: check-config  ## DESTRUCTIVE: back up, drop + recreate the DB, migrate (I_UNDERSTAND=destroy-production-data)
	@printf "\033[31mDESTRUCTIVE: drops the production database on %s.\033[0m deploy.sh takes a safety backup first.\n" "$(PROD_HOST)"
	$(call guard,destroy-production-data)
	@$(SSH) -t "cd $(APP_DIR) && ./deploy.sh reset-db"
	@$(MAKE) -s health

rebuild-all: check-config  ## DESTRUCTIVE: no-cache image → deploy → db-reset → superuser (I_UNDERSTAND=destroy-production-data)
	@printf "\033[31mDESTRUCTIVE: rebuilds the image and wipes the production database on %s.\033[0m\n" "$(PROD_HOST)"
	$(call guard,destroy-production-data)
	@printf "\n→ 1/4  No-cache image build + push\n" && $(MAKE) -s push-backend-fresh
	@printf "\n→ 2/4  Deploy\n" && $(call ops,deploy main-$(SHA))
	@printf "\n→ 3/4  Reset the database\n" && $(SSH) -t "cd $(APP_DIR) && ./deploy.sh reset-db"
	@printf "\n→ 4/4  Superuser\n" && $(MAKE) -s superuser
	@$(MAKE) -s health && printf "\n\033[32m✓ Rebuild complete.\033[0m\n"

server-destroy: check-config  ## DESTRUCTIVE: off-site backup, copy it here, delete the server; keeps the IP (I_UNDERSTAND=destroy-production-server, SKIP_BACKUP=1)
	@printf "\033[31mDESTRUCTIVE: deletes the Hetzner server %s (%s) and everything on its disk.\033[0m\n" "$(SERVER_NAME)" "$(PROD_HOST)"
	@printf "The reserved IP, firewall and SSH key stay, so make server-up comes back on the same address.\n"
	$(call guard,destroy-production-server)
	@if [ "$(SKIP_BACKUP)" != 1 ]; then \
		printf "\n→ Off-site backup first\n" && $(MAKE) -s backup-offsite && $(MAKE) -s backup-pull || \
		{ printf "\033[31m❌ Backup failed, nothing deleted.\033[0m SKIP_BACKUP=1 to delete anyway.\n"; exit 1; }; \
	fi
	@$(HCLOUD) server delete $(SERVER_NAME)
	@ssh-keygen -R $(PROD_HOST) >/dev/null 2>&1 || true
	@printf "\033[32m✓ %s deleted.\033[0m Bring it back: make server-up\n" "$(SERVER_NAME)"

server-rebuild: check-config  ## DESTRUCTIVE: server-destroy → server-up → superuser. Restore after with make restore FILE=…
	@$(MAKE) -s server-destroy
	@$(MAKE) -s server-up
	@$(MAKE) -s superuser
	@printf "\n\033[32m✓ New server up on %s.\033[0m Empty database: restore with make restore FILE=backups/<newest>.age\n" "$(PROD_HOST)"

# ══════════════════════════════════════════════════════════════════════
#  GUARDS
# ══════════════════════════════════════════════════════════════════════

check-config:  ## Verify PROD_HOST is set
	@[ -n "$(PROD_HOST)" ] && [ "$(PROD_HOST)" != REPLACE_WITH_IP ] || { printf "\033[31m❌ PROD_HOST not set.\033[0m Put it in .deploy.env\n"; exit 1; }

check-clean:  ## Refuse if the tree is dirty; push unpushed commits (FORCE=1 bypasses)
	@if [ "$(FORCE)" = 1 ]; then printf "\033[33m! FORCE=1: skipping the clean-tree check\033[0m\n"; \
	else \
		[ -z "$$(git status --porcelain)" ] || { printf "\033[31m❌ Uncommitted changes:\033[0m\n"; git status -s; printf "Commit or stash, or FORCE=1.\n"; exit 1; }; \
		[ -z "$$(git log @{u}..HEAD 2>/dev/null)" ] || { printf "→ Pushing unpushed commits\n"; git push; }; \
	fi

check-jdk:
	@J="$${JAVA_HOME:+$$JAVA_HOME/bin/}javac"; $$J -version 2>&1 | grep -q '^javac 17\.' || { \
	  echo "Android builds need JDK 17; found: $$($$J -version 2>&1 | grep "^javac" || echo none)"; \
	  echo "  sudo apt install openjdk-17-jdk && export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64"; exit 1; }
