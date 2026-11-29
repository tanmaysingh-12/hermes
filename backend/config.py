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
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=7)

    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Hosted Postgres (e.g. Neon) closes idle connections. Check each pooled
    # connection before use and recycle old ones so requests don't fail after
    # the database has been idle.
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 300}

    # Only needed when the frontend runs on a different origin (local dev on
    # :5500). In production the frontend is served by this same app.
    CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500")
