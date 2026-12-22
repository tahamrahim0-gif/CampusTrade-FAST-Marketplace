"""Django settings for CampusTrade (ADR-001, ADR-002, ADR-007).

Notes:
- PostgreSQL is mandatory (ADR-002); SQLite is intentionally not used.
- django.contrib.admin is intentionally NOT installed (G-04 / BR-18).
- All Stage 2 open-question defaults live here marked ASSUMPTION(OQ-xx).
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    """Load .env if present (uses python-dotenv when available, fallback parser otherwise)."""
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path)
        return
    except ImportError:
        pass
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(BASE_DIR / ".env")

# ---------------------------------------------------------------------------
# Core Django settings
# ---------------------------------------------------------------------------
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "dev-only-insecure-secret-key-change-in-env",
)
DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if h.strip()
]

# G-04: Do NOT install django.contrib.admin. Keep auth stack minimal.
INSTALLED_APPS = [
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Composition root (wires & verifies ports on startup)
    "config.apps.CampusTradeConfig",
    # CampusTrade modular monolith apps (ADR-007)
    "accounts.apps.AccountsConfig",
    "listings.apps.ListingsConfig",
    "messaging.apps.MessagingConfig",
    "escrow.apps.EscrowConfig",
    "moderation.apps.ModerationConfig",
    "notifications.apps.NotificationsConfig",
    "scheduler.apps.SchedulerConfig",
    "web.apps.WebConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "web.middleware.CampusTradeAuthMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
                "web.context_processors.current_actor",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database — PostgreSQL only (ADR-002)
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("DB_NAME", "campus_db"),
        "USER": os.environ.get("DB_USER", "campus_user"),
        "PASSWORD": os.environ.get("DB_PASSWORD", "campus_pass"),
        "HOST": os.environ.get("DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("DB_PORT", "5432"),
    }
}

# ---------------------------------------------------------------------------
# Internationalization & Timezone
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static & Media files (G-12: media served via authenticated Listings view)
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Email settings (G-13: console default; SMTP via .env)
# ---------------------------------------------------------------------------
EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend",
)
EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "True").lower() in ("1", "true", "yes")
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "noreply@campustrade.local")

# ---------------------------------------------------------------------------
# Email Outbox & Scheduler settings (S0b — ADR-006, G-11, N-1)
# ---------------------------------------------------------------------------
EMAIL_OUTBOX_MAX_ATTEMPTS = int(os.environ.get("EMAIL_OUTBOX_MAX_ATTEMPTS", "3"))
EMAIL_OUTBOX_BATCH_SIZE = int(os.environ.get("EMAIL_OUTBOX_BATCH_SIZE", "50"))
EMAIL_OUTBOX_RETRY_BASE_SECONDS = int(
    os.environ.get("EMAIL_OUTBOX_RETRY_BASE_SECONDS", "60")
)
SCHEDULER_POLL_SECONDS = int(os.environ.get("SCHEDULER_POLL_SECONDS", "60"))

# ---------------------------------------------------------------------------
# CampusTrade Domain Settings — Stage 2 Confirmed Defaults (AGENTS.md §8)
# ---------------------------------------------------------------------------
_extra_domains = [
    d.strip().lower()
    for d in os.environ.get("EXTRA_ACCEPTED_EMAIL_DOMAINS", "").split(",")
    if d.strip()
]

ACCEPTED_EMAIL_DOMAINS = ["nu.edu.pk", *_extra_domains]  # ASSUMPTION(OQ-01)
REPORT_MAX_OPEN_PER_USER_PER_LISTING = 1  # ASSUMPTION(OQ-06)
REMINDER_DAYS_BEFORE_EXPIRY = 2  # ASSUMPTION(OQ-07)
RENEW_LIMIT = None  # ASSUMPTION(OQ-07) — unlimited by default; count still stored
RELIST_LIMIT = None  # ASSUMPTION(OQ-07) — unlimited by default; count still stored
MESSAGING_BLOCKED_LISTING_STATUSES = {"sold", "removed"}  # ASSUMPTION(OQ-12)
SUSPENSION_DAYS = 7  # ASSUMPTION(OQ-15)
DISPUTE_HIGHLIGHT_DAYS = 3  # ASSUMPTION(OQ-17)

# Gap-review defaults (G-07, G-09, FR-15)
VERIFICATION_TOKEN_HOURS = 24  # G-07
RESET_TOKEN_HOURS = 1  # G-07
MIN_PASSWORD_LENGTH = 8  # G-07
INITIAL_WALLET_PKR = 100_000  # FR-15 / BR-20
LISTING_PRICE_MIN_PKR = 1  # G-09
LISTING_PRICE_MAX_PKR = 10_000_000  # G-09
LISTING_TITLE_MAX_LEN = 100  # G-09
LISTING_DESCRIPTION_MAX_LEN = 2_000  # G-09
REASON_MAX_LEN = 500  # G-09
TOPUP_MIN_PKR = 1  # G-09
TOPUP_MAX_PKR = 10_000_000  # G-09

# ---------------------------------------------------------------------------
# Session cookie hardening (S1b)
# ---------------------------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
