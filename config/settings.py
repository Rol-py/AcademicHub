"""
Django settings for the Academic Hub project.

Configuration is read from environment variables (optionally seeded from a
local ``.env`` file). Secrets and machine-specific values never live in
source control — see ``.env.example`` for the supported keys.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .env import load_env_file

BASE_DIR = Path(__file__).resolve().parent.parent

load_env_file(BASE_DIR / ".env")


def env(name: str, default: str | None = None) -> str | None:
    """Return a stripped environment variable or *default*."""
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip()


def env_bool(name: str, default: bool = False) -> bool:
    """Return an environment variable interpreted as a boolean."""
    value = env(name)
    if value is None or value == "":
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    """Return a comma-separated environment variable as a list."""
    value = env(name, default) or ""
    return [item.strip() for item in value.split(",") if item.strip()]


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

SITE_NAME = "Academic Hub"
APP_VERSION = "1.0.0"

DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY is not set. Copy .env.example to .env and add a "
        "long random value, or export DJANGO_SECRET_KEY in your environment."
    )

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "hub",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.csrf",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LOGIN_URL = "/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------

LANGUAGE_CODE = "en-us"
# Phase 5 defaults to East Africa Time, matching the target student, and stays
# configurable per deployment through DJANGO_TIME_ZONE.
TIME_ZONE = env("DJANGO_TIME_ZONE", "Africa/Dar_es_Salaam")
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------------

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------------------
# REST API
# ---------------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_PAGINATION_CLASS": None,
    "UNAUTHENTICATED_USER": None,
}

# Allow creating an account from the sign-in screen. A personal deployment can
# disable this once its owner account exists.
ALLOW_REGISTRATION = env_bool("DJANGO_ALLOW_REGISTRATION", True)

# ---------------------------------------------------------------------------
# Web Push
# ---------------------------------------------------------------------------

# VAPID keys identify this server to push services. Generate a pair with:
#   python -c "from py_vapid import Vapid; v=Vapid(); v.generate_keys(); \
#              print(v.public_key); print(v.private_key)"
# Keep the private key in .env only. When either key is missing, the app still
# records reminders but reports that push is not configured instead of sending.
PUSH_VAPID_PUBLIC_KEY = env("VAPID_PUBLIC_KEY", "")
PUSH_VAPID_PRIVATE_KEY = env("VAPID_PRIVATE_KEY", "")
PUSH_VAPID_ADMIN_EMAIL = env("VAPID_ADMIN_EMAIL", "admin@example.com")
PUSH_VAPID_SUBJECT = env("VAPID_SUBJECT", f"mailto:{PUSH_VAPID_ADMIN_EMAIL}")
PUSH_SUBSCRIBER_HINT = env("VAPID_SUBSCRIBER_HINT", "mailto:admin@example.com")

NOTIFICATION_PUSH_TTL = int(env("NOTIFICATION_PUSH_TTL", "3600") or 3600)
NOTIFICATION_PUSH_TIMEOUT = float(env("NOTIFICATION_PUSH_TIMEOUT", "10") or 10)
NOTIFICATION_LOOKAHEAD_HOURS = float(env("NOTIFICATION_LOOKAHEAD_HOURS", "26") or 26)
NOTIFICATION_GRACE_HOURS = float(env("NOTIFICATION_GRACE_HOURS", "2") or 2)
NOTIFICATION_MAX_ATTEMPTS = int(env("NOTIFICATION_MAX_ATTEMPTS", "3") or 3)
NOTIFICATION_DEFAULT_TIMEZONE = env("ACADEMIC_HUB_TIMEZONE", TIME_ZONE)

# ---------------------------------------------------------------------------
# Production hardening (opt-in; safe defaults for local development)
# ---------------------------------------------------------------------------

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", False)
    SECURE_HSTS_SECONDS = int(env("DJANGO_SECURE_HSTS_SECONDS", "0") or 0)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
    SECURE_HSTS_PRELOAD = SECURE_HSTS_SECONDS > 0

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{levelname} {asctime} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "notifications": {
            "handlers": ["console"],
            "level": env("NOTIFICATION_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
        "notifications.push": {
            "handlers": ["console"],
            "level": env("NOTIFICATION_LOG_LEVEL", "INFO"),
            "propagate": False,
        },
    },
}
