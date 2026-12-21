"""Settings for the hologram card platform (me.alaahady.com).

Every secret and per-server value comes from the environment (Coolify > Environment Variables).
Local development works with no environment at all: SQLite, DEBUG on, console email.
"""
from pathlib import Path
import os

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=""):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return env(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = env("DJANGO_SECRET_KEY") or ("dev-only-not-secret" if DEBUG or env_bool("TESTING") else "")
if not SECRET_KEY:
    raise RuntimeError("Set DJANGO_SECRET_KEY (Coolify > Environment Variables).")

SITE_URL = env("SITE_URL", "https://me.alaahady.com").rstrip("/")
ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "me.alaahady.com,localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [SITE_URL] + [o for o in env("CSRF_TRUSTED_ORIGINS").split(",") if o]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
    "django.contrib.humanize",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.microsoft",
    "allauth.socialaccount.providers.openid_connect",   # LinkedIn ("Sign In with LinkedIn using OpenID Connect")
    "allauth.socialaccount.providers.facebook",
    "allauth.mfa",
    "allauth.headless",
    "accounts",
    "cards",
    "billing",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "accounts.middleware.AltchaMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.PermissionsPolicyMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "accounts.middleware.SuspendedUserMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.template.context_processors.csp",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "core.context_processors.site",
    ]},
}]

# PostgreSQL in production (DATABASE_URL from docker-compose); SQLite for local development and tests.
DATABASES = {"default": dj_database_url.config(
    default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}", conn_max_age=60, conn_health_checks=True)}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

# Language is chosen in the browser (header/footer switcher, kept in localStorage); the server
# renders English and the page translates itself. No /fr/ prefixes, no ?lang= parameters.
LANGUAGE_CODE = "en"
TIME_ZONE = "America/Toronto"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
                    if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
MAX_VIDEO_UPLOAD_MB = int(env("MAX_VIDEO_UPLOAD_MB", "80"))
FFMPEG = env("FFMPEG", "ffmpeg")
FFPROBE = env("FFPROBE", "ffprobe")

# ---------- Security (https is required anyway: the AR camera only works on secure pages) ----------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = not DEBUG and env_bool("SECURE_SSL_REDIRECT", True)
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_HSTS_SECONDS = 0 if DEBUG else 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin-allow-popups"
X_FRAME_OPTIONS = "DENY"

from django.utils.csp import CSP  # noqa: E402

SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, CSP.NONCE, "https://js.stripe.com"],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
    "img-src": [CSP.SELF, "data:", "blob:", "https://*.stripe.com"],
    "media-src": [CSP.SELF, "blob:"],
    "connect-src": [CSP.SELF, "https://api.stripe.com", "https://*.stripe.com"],
    "frame-src": [CSP.SELF, "https://js.stripe.com", "https://*.stripe.com"],
    "worker-src": [CSP.SELF, "blob:"],          # the ALTCHA check solves in a web worker
    "font-src": [CSP.SELF, "data:"],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF, "https://*.stripe.com", "https://accounts.google.com",
                    "https://login.microsoftonline.com", "https://www.linkedin.com", "https://www.facebook.com"],
    "frame-ancestors": [CSP.NONE],
}
PERMISSIONS_POLICY = "camera=(self), microphone=(), geolocation=(), payment=(self \"https://js.stripe.com\")"

# ---------- Accounts (django-allauth) ----------
SITE_ID = 1
LOGIN_URL = "/?login=1"
LOGIN_REDIRECT_URL = "/dashboard/"
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_EMAIL_VERIFICATION = env("ACCOUNT_EMAIL_VERIFICATION", "optional")   # "mandatory" once SMTP works
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = False
ACCOUNT_RATE_LIMITS = {"login_failed": "10/m/ip,5/5m/key", "signup": "20/h/ip", "reset_password": "20/h/ip,5/h/key"}
ACCOUNT_ADAPTER = "accounts.adapter.AccountAdapter"
SOCIALACCOUNT_ADAPTER = "accounts.adapter.SocialAdapter"
SOCIALACCOUNT_LOGIN_ON_GET = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_STORE_TOKENS = False

def _app(client_id, secret, **extra):
    return [{"client_id": env(client_id), "secret": env(secret), **extra}] if env(client_id) else []

SOCIALACCOUNT_PROVIDERS = {
    "google": {"APPS": _app("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"),
               "SCOPE": ["openid", "email", "profile"], "AUTH_PARAMS": {"prompt": "select_account"}},
    "microsoft": {"APPS": _app("MICROSOFT_CLIENT_ID", "MICROSOFT_CLIENT_SECRET",
                               settings={"tenant": env("MICROSOFT_TENANT", "common")})},
    "openid_connect": {"APPS": _app("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET", provider_id="linkedin",
                                    name="LinkedIn",
                                    settings={"server_url": "https://www.linkedin.com/oauth",
                                              "token_auth_method": "client_secret_post"})},
    "facebook": {"APPS": _app("FACEBOOK_CLIENT_ID", "FACEBOOK_CLIENT_SECRET"),
                 "METHOD": "oauth2", "SCOPE": ["email", "public_profile"]},
}

# Passkeys (WebAuthn) and authenticator-app codes (TOTP), with recovery codes.
MFA_SUPPORTED_TYPES = ["totp", "webauthn", "recovery_codes"]
MFA_PASSKEY_LOGIN_ENABLED = True
MFA_TOTP_ISSUER = "me.alaahady.com"
MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN = DEBUG

# The login window talks to allauth's JSON API ("headless"); social logins and the
# passkey/TOTP settings pages use allauth's normal pages.
HEADLESS_ONLY = False
HEADLESS_SERVE_SPECIFICATION = False
HEADLESS_FRONTEND_URLS = {
    "account_confirm_email": "/?verify={key}",
    "account_reset_password_from_key": "/?reset={key}",
    "account_signup": "/?login=signup",
}

# The super admin is a Google account; it becomes admin only on a verified Google sign-in.
SUPER_ADMIN_EMAIL = env("SUPER_ADMIN_EMAIL", "alaahady.hostinger@gmail.com").strip().lower()

# ---------- ALTCHA (self-hosted proof-of-work check on login/sign-up/reset forms) ----------
ALTCHA_HMAC_KEY = env("ALTCHA_HMAC_SECRET") or SECRET_KEY
ALTCHA_MAX_NUMBER = int(env("ALTCHA_MAX_NUMBER", "50000"))
ALTCHA_ENABLED = env_bool("ALTCHA_ENABLED", True)

# ---------- Email (AMS mail server) ----------
MAILERS = {"default": {
    "BACKEND": ("django.core.mail.backends.smtp.EmailBackend" if env("SMTP_PASSWORD")
                else "django.core.mail.backends.console.EmailBackend"),
    "OPTIONS": {
        "host": env("SMTP_HOST", "mail.amsol.ca"),
        "port": int(env("SMTP_PORT", "465")),
        "use_ssl": env_bool("SMTP_SECURE", True),
        "username": env("SMTP_USER", "noreply@amsol.ca"),
        "password": env("SMTP_PASSWORD"),
        "timeout": 15,
    } if env("SMTP_PASSWORD") else {},
}}
DEFAULT_FROM_EMAIL = env("SMTP_FROM", "AMS <noreply@amsol.ca>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# ---------- Stripe ----------
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY")
STRIPE_PUBLISHABLE_KEY = env("STRIPE_PUBLISHABLE_KEY")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET")
STRIPE_PRICE_PRO = env("STRIPE_PRICE_PRO")
STRIPE_PRICE_TEAM = env("STRIPE_PRICE_TEAM")

# ---------- AI video generation (optional, pluggable) ----------
AI_VIDEO_PROVIDER = env("AI_VIDEO_PROVIDER", "")          # e.g. "higgsfield"; empty = off
HIGGSFIELD_API_KEY = env("HIGGSFIELD_API_KEY")

# ---------- Cache (rate limits) ----------
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "cache"}}

# ---------- Logging: never write emails or phone numbers to logs ----------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact": {"()": "core.logging.RedactPII"}},
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "filters": ["redact"], "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {"django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}
