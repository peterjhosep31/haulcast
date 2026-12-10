"""Django settings for the Haulcast API.

Every value that changes between environments is read from the environment
(or from server/.env in local development). See server/env.example.

The defaults are the safe ones: with nothing set the server runs as production
(debug off, no insecure secret key, nobody trusted as a proxy). Local development
opts in with DJANGO_DEBUG=true.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# DJANGO_ENV_FILE lets a test start the settings without the developer's own .env.
load_dotenv(os.getenv("DJANGO_ENV_FILE", BASE_DIR / ".env"))


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


DEBUG = env_bool("DJANGO_DEBUG")

# A key that anyone can read in the repository signs nothing safely: only development may use it.
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Set DJANGO_SECRET_KEY (or DJANGO_DEBUG=true for local development)."
        )
    SECRET_KEY = "dev-only-insecure-key-change-me"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
# Render tells each service its own host name: no need to type it in DJANGO_ALLOWED_HOSTS.
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

# The API keeps no data and has no accounts or sessions: no database, no admin, no cookies.
INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "trips",
]
DATABASES = {}

MIDDLEWARE = [
    # First, so every response body is compressed: a plan is ~100 KB of JSON, ~12 KB gzipped.
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
]
SILENCED_SYSTEM_CHECKS = [
    # CSRF protects a browser's cookie or session from being used by another site. This API
    # has neither (no authentication at all), so there is nothing for a forged request to ride on.
    "security.W003",
    # HSTS for subdomains and the preload list would bind domains this project does not own
    # (the host's shared domain): HSTS covers this API's own host only.
    "security.W005",
    "security.W021",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# In-process caches (nothing is stored on disk): they empty when the server restarts.
# Separate caches keep a burst of forecasts from pushing out the rate-limit counters,
# and the routes cache is small because one cross-country route weighs about 2 MB.
CACHES = {
    # Geocoded places and rate-limit counters.
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "default",
        "OPTIONS": {"MAX_ENTRIES": 2000},
    },
    # One entry per 0.1-degree cell: a cross-country trip needs about 700.
    "weather": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "weather",
        "OPTIONS": {"MAX_ENTRIES": 5000},
    },
    "routes": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "routes",
        "OPTIONS": {"MAX_ENTRIES": 30},
    },
}

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # A public, read-only planner: no accounts, so no authentication.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "trips.views.api_exception_handler",
    # Each plan spends TomTom and Open-Meteo quota: limit it per client IP, each
    # endpoint on its own (an endpoint sets `throttle_scope`).
    # One trip is 1 preview + 1 plan + up to ~7 heatmap chunks.
    "DEFAULT_THROTTLE_RATES": {
        "plan": os.getenv("PLAN_RATE_LIMIT", "20/min"),
        "preview": os.getenv("PREVIEW_RATE_LIMIT", "40/min"),
        "heatmap": os.getenv("HEATMAP_RATE_LIMIT", "60/min"),
        "suggest": os.getenv("SUGGEST_RATE_LIMIT", "120/min"),
        "reverse": os.getenv("REVERSE_RATE_LIMIT", "60/min"),
    },
    # How many proxies sit in front of the server (Render: 1). The client's address is
    # then the one that proxy saw, read from the end of X-Forwarded-For. With none (0),
    # that header is ignored: anyone could otherwise write a new address in it on every
    # request and never reach the limit.
    "NUM_PROXIES": int(os.getenv("TRUSTED_PROXY_COUNT", "0")),
}

# The browser app is the only site allowed to read answers. No cookies or credentials
# cross origins, and only what the app uses is allowed.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5180")
CORS_URLS_REGEX = r"^/api/"
CORS_ALLOW_METHODS = ["GET", "POST", "OPTIONS"]
CORS_ALLOW_HEADERS = ["content-type"]
CORS_ALLOW_CREDENTIALS = False
CORS_PREFLIGHT_MAX_AGE = 60 * 60

# The largest request is a heatmap chunk (a few KB); anything bigger is not from the app.
DATA_UPLOAD_MAX_MEMORY_SIZE = 32 * 1024

# Every answer is JSON data: it may not load, frame or run anything.
SECURE_CSP = {"default-src": [CSP.NONE], "frame-ancestors": [CSP.NONE]}
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "no-referrer"
X_FRAME_OPTIONS = "DENY"

# Behind the host's HTTPS proxy: require HTTPS and tell browsers to keep using it.
# (In development there is no proxy and no certificate.)
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_HSTS_SECONDS = 365 * 24 * 60 * 60
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

# TomTom takes its key as a query parameter, and httpx logs every request URL at INFO:
# keep those loggers quiet so the key can never reach a log.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "loggers": {
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}

# Third-party providers (see trips/providers/).
TOMTOM_API_KEY = os.getenv("TOMTOM_API_KEY", "")
TOMTOM_BASE_URL = os.getenv("TOMTOM_BASE_URL", "https://api.tomtom.com")
OPEN_METEO_BASE_URL = os.getenv("OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1")
