import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    # SECRET_KEY signs JWTs. Always override this with a real secret in production.
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", SECRET_KEY)
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=7)

    # DATABASE_URL is provided automatically by Render/Railway when you attach
    # a managed Postgres instance. Locally, it falls back to a SQLite file so
    # you can run the whole app with zero external setup.
    _db_url = os.environ.get("DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'hermes.db')}")
    # Render/Heroku-style URLs sometimes start with postgres:// but SQLAlchemy
    # 1.4+ / psycopg require postgresql://
    if _db_url.startswith("postgres://"):
        _db_url = _db_url.replace("postgres://", "postgresql://", 1)

    SQLALCHEMY_DATABASE_URI = _db_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Comma-separated list of allowed frontend origins, e.g.
    # "https://hermes.vercel.app,http://localhost:5173"
    CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*")
