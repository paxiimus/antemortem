from pathlib import Path
import environ

BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env(DEBUG=(bool, False))

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["*"])
APP_URL = env("APP_URL", default="http://localhost:8000")   # the web Necropolis and links in emails
APP_VERSION = env("APP_VERSION", default="dev")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
NUM_PROXIES = env.int("NUM_PROXIES", default=1)   # Caddy

# Country block (core/geo.py). Comma-separated ISO codes; empty turns it off. Allow your own IP to run the service.
_PROD = env("ANTEMORTEM_ENV", default="") == "production"
GEO_BLOCK = [c.strip().upper() for c in env.list("GEO_BLOCK", default=["GB"] if _PROD else []) if c.strip()]
GEO_ALLOW_IPS = set(env.list("GEO_ALLOW_IPS", default=[]))
GEO_RANGES_FILE = env("GEO_RANGES_FILE", default=str(BASE_DIR / "geo-ranges.csv"))
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
if env("ANTEMORTEM_ENV", default="") == "production":
    if not CORS_ALLOWED_ORIGINS:
        raise RuntimeError("CORS_ALLOWED_ORIGINS must be set in production")
    if SECRET_KEY in ("dev", "build", "") or DEBUG:
        raise RuntimeError("Set DJANGO_SECRET_KEY and DEBUG=0 in production")

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "rest_framework.authtoken", "corsheaders", "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.geo.GeoBlockMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

ROOT_URLCONF = "antemortem.urls"
WSGI_APPLICATION = "antemortem.wsgi.application"
AUTH_USER_MODEL = "core.User"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

if env("DB_NAME", default=""):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME"), "USER": env("DB_USER"), "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST", default="db"), "PORT": env("DB_PORT", default="5432"),
        "CONN_MAX_AGE": env.int("DB_CONN_MAX_AGE", default=60), "CONN_HEALTH_CHECKS": True,
    }}
else:
    DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR}/db.sqlite3")}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": "60/min"},
    # Caddy sits in front and overwrites X-Forwarded-For, so the last hop is the client. Without this every
    # request looks like it comes from Caddy and all visitors share one rate-limit bucket.
    "NUM_PROXIES": NUM_PROXIES,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
                                + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_TIMEZONE = "UTC"

POSTMARK_TOKEN = env("POSTMARK_TOKEN", default="")
POSTMARK_STREAM = env("POSTMARK_STREAM", default="antemortem")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="noreply@localhost")
REPORTS_EMAIL = env("REPORTS_EMAIL", default="contact@paxiimus.com")   # where Necropolis reports go
OPS_EMAIL = env("OPS_EMAIL", default=REPORTS_EMAIL)                    # disk-space warnings

# Storage caps, in ciphertext bytes. Worst case per user is about 33 MB, all of it in the vault.
MAX_VAULT_ENTRIES = env.int("MAX_VAULT_ENTRIES", default=500)
MAX_VAULT_FIELD_BYTES = 64 * 1024        # an entry's title or body
MAX_VAULT_BLOB_BYTES = env.int("MAX_VAULT_BLOB_BYTES", default=0)   # attachments: off until the app makes them
MAX_NOTE_BYTES = 128 * 1024              # the sealed Final Word, and the owner's copy (about 20,000 characters of text)
MAX_CONTACTS = 10                        # every contact must confirm a death; more than this is impractical
DISK_CHECK_PATH = env("DISK_CHECK_PATH", default="/")              # the container's root is on the server's disk
DISK_MIN_FREE_BYTES = env.int("DISK_MIN_FREE_BYTES", default=3 * 1024**3)
# JSON request bodies: 1 MiB covers a note and both its copies; more only when attachments are on (base64 is 4/3 the size).
DATA_UPLOAD_MAX_MEMORY_SIZE = max(1024**2, MAX_VAULT_BLOB_BYTES * 4 // 3 + 512 * 1024)

# Release policy
ATTESTATION_COOLING_OFF_DAYS = 14
MIN_TLOCK_MULTIPLIER = 2  # tlock horizon >= this x check-in interval
IOS_URL = env("IOS_URL", default="https://apps.apple.com/")
IOS_APP_ID = env("IOS_APP_ID", default="TEAMID.com.paxiimus.antemortem")          # <TeamID>.<bundle id>
ANDROID_CERT_FINGERPRINTS = env.list("ANDROID_CERT_FINGERPRINTS", default=[])  # from EAS credentials
ANDROID_URL = env("ANDROID_URL", default="https://play.google.com/")
TLOCK_CLI = env("TLOCK_CLI", default="/app/crypto/dist/cli.js")

if not DEBUG:
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=False)  # Caddy redirects 80→443 itself
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TIME_ZONE = "UTC"
USE_TZ = True
