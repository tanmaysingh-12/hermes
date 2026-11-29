"""
Audit finding #2: hardcoded fallback secret.

config.py used to fall back to SECRET_KEY = "dev-secret-change-me" when the
environment variable was missing. That string is public on GitHub, so anyone
could sign their own JWT for any user id and log in as them. Production must
now refuse to start without real secrets, and local development uses a
random secret instead of a known one.
"""
import importlib

import pytest

import config as config_module

REQUIRED = ("SECRET_KEY", "JWT_SECRET_KEY", "DATABASE_URL")


@pytest.fixture
def clean_env(monkeypatch):
    # Ignore any local backend/.env so these tests behave the same everywhere.
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    for name in REQUIRED + ("APP_ENV",):
        monkeypatch.delenv(name, raising=False)
    yield monkeypatch
    monkeypatch.undo()
    importlib.reload(config_module)


def _production_env(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("JWT_SECRET_KEY", "b" * 64)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db.example.com/hermes")


@pytest.mark.parametrize("missing", REQUIRED)
def test_production_refuses_to_start_without_required_setting(clean_env, missing):
    _production_env(clean_env)
    clean_env.delenv(missing)
    with pytest.raises(RuntimeError, match=missing):
        importlib.reload(config_module)


def test_production_uses_provided_settings(clean_env):
    _production_env(clean_env)
    cfg = importlib.reload(config_module).Config
    assert cfg.SECRET_KEY == "a" * 64
    assert cfg.JWT_SECRET_KEY == "b" * 64
    assert cfg.SQLALCHEMY_DATABASE_URI.startswith("postgresql+psycopg2://")


def test_development_never_uses_a_known_secret(clean_env):
    cfg = importlib.reload(config_module).Config
    assert cfg.SECRET_KEY != "dev-secret-change-me"
    assert len(cfg.SECRET_KEY) >= 64
    assert cfg.JWT_SECRET_KEY != cfg.SECRET_KEY


@pytest.mark.parametrize("url", [
    "postgres://u:p@db.example.com/hermes",
    "postgresql://u:p@db.example.com/hermes?sslmode=require",
])
def test_postgres_url_uses_installed_driver(clean_env, url):
    _production_env(clean_env)
    clean_env.setenv("DATABASE_URL", url)
    cfg = importlib.reload(config_module).Config
    assert cfg.SQLALCHEMY_DATABASE_URI.startswith("postgresql+psycopg2://u:p@db.example.com/hermes")
