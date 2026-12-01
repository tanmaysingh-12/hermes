import os
import secrets
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Load backend/.env for local development (does nothing if the file is missing).
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Set APP_ENV=production on the server (render.yaml does this).
IS_PRODUCTION = os.environ.get("APP_ENV", "development").lower() == "production"


def _required_in_production(name):
    value = os.environ.get(name)
    if IS_PRODUCTION and not value:
        # Security (audit finding #2): never fall back to a default in
        # production. A missing secret must stop the app from starting.
        raise RuntimeError(f"{name} must be set when APP_ENV=production.")
    return value


def _secret(name):
    # Locally, an unset secret gets a random value for this run only, instead
    # of a hardcoded string anyone could read on GitHub and use to forge tokens.
    # (Side effect: restarting the dev server logs everyone out.)
    return _required_in_production(name) or secrets.token_hex(32)


def _database_url():
    url = _required_in_production("DATABASE_URL")
    if not url:
        return f"sqlite:///{os.path.join(BASE_DIR, 'hermes.db')}"
    # Hosts hand out postgres:// or postgresql:// URLs. Name the driver
    # explicitly: newer SQLAlchemy versions default postgresql:// to the
    # psycopg (v3) driver, but this app installs psycopg2.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


class Config:
    SECRET_KEY = _secret("SECRET_KEY")
    JWT_SECRET_KEY = _secret("JWT_SECRET_KEY")

    # Sessions (checklist #4, #11, #15). The JWT travels in an HttpOnly cookie
    # that JavaScript can't read, so an XSS bug can't steal it. Because
    # browsers attach cookies automatically, state-changing requests must also
    # echo the csrf_access_token cookie in an X-CSRF-TOKEN header (double
    # submit), and SameSite=Strict keeps other sites' requests cookie-less.
    JWT_TOKEN_LOCATION = ["cookies"]
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=1)
    JWT_COOKIE_SECURE = IS_PRODUCTION  # HTTPS-only cookies on the live site
    JWT_COOKIE_SAMESITE = "Strict"
    JWT_COOKIE_CSRF_PROTECT = True
    JWT_ACCESS_COOKIE_PATH = "/api/"
    JWT_ACCESS_CSRF_COOKIE_PATH = "/"
    JWT_SESSION_COOKIE = False  # survive a browser restart, until expiry

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Hosted Postgres (e.g. Neon) closes idle connections. Check each pooled
    # connection before use and recycle old ones so requests don't fail after
    # the database has been idle.
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 300}

    # Rate limiting (checklist #16). In-memory counters suit the single
    # gunicorn worker in render.yaml; they reset when the service restarts.
    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_HEADERS_ENABLED = True  # sends Retry-After on 429 responses
    # Behind Render's proxy, read the client IP from proxy headers.
    TRUST_PROXY_HEADERS = IS_PRODUCTION

    # Security headers (checklist #14). HSTS only makes sense over HTTPS.
    HSTS_ENABLED = IS_PRODUCTION

    # Reject request bodies (e.g. CSV uploads) over 2 MB.
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
