import os
from pathlib import Path

from django.contrib.messages import constants as messages
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# Read .env if present; real environment variables win. utf-8-sig accepts Windows Notepad files.
load_dotenv(BASE_DIR / ".env", encoding="utf-8-sig", interpolate=False)
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY") or ("dev-only-key" if DEBUG else None)
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
CSRF_TRUSTED_ORIGINS = [o for o in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "import_export",
    "core", "refdata", "cutting", "estimation",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.current_user_middleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"} for name in (
        "UserAttributeSimilarityValidator", "MinimumLengthValidator",
        "CommonPasswordValidator", "NumericPasswordValidator")]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "core.context_processors.navigation",
    ]},
}]
# Dev mode (DJANGO_DEBUG=1) uses a SQLite file; DB_ENGINE=postgresql overrides it. Production is
# always PostgreSQL.
if DEBUG and os.getenv("DB_ENGINE") != "postgresql":
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("SQLITE_PATH") or BASE_DIR / "db.sqlite3",
    }}
    # SQLite cannot create the two "nulls not distinct" constraints; model validation still checks.
    SILENCED_SYSTEM_CHECKS = ["models.W047"]
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "cutting"), "USER": os.getenv("DB_USER", "cutting"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""), "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "5432"),
    }}
LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français")]  # add a language here once its catalogue exists
TIME_ZONE = "Africa/Algiers"
USE_I18N = USE_TZ = True
LOGIN_URL = "core:login"
LOGIN_REDIRECT_URL = "cutting:dashboard"
MESSAGE_TAGS = {messages.ERROR: "danger"}  # Bootstrap 5
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
SESSION_COOKIE_AGE = 3600  # idle timeout: renewed on every request
SESSION_SAVE_EVERY_REQUEST = True

# HTTPS is assumed outside DEBUG. DJANGO_HTTPS=0 allows a plain-HTTP trial on a closed network.
HTTPS = not DEBUG and os.getenv("DJANGO_HTTPS", "1") == "1"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = HTTPS
SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "3600")) if HTTPS else 0
if os.getenv("DJANGO_BEHIND_PROXY", "0") == "1":  # the proxy terminates TLS
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"django": {"handlers": ["console"],
                           "level": os.getenv("DJANGO_LOG_LEVEL", "ERROR")}},
}
