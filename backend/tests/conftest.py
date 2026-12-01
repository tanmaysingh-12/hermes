import pytest

from app import create_app
from app.extensions import db
from config import Config


class TestConfig(Config):
    """The real app settings, with a throwaway database and fixed secrets."""

    TESTING = True
    SECRET_KEY = "test-secret-key-that-is-at-least-32-bytes-long"
    JWT_SECRET_KEY = SECRET_KEY
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    RATELIMIT_ENABLED = False  # turned on only in the rate-limit tests


@pytest.fixture
def app():
    app = create_app(TestConfig)
    yield app
    with app.app_context():
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def csrf_headers(client):
    """Headers a browser would send: the session itself rides in an HttpOnly
    cookie the test client keeps; JS copies the CSRF cookie into a header."""
    cookie = client.get_cookie("csrf_access_token", path="/")
    return {"X-CSRF-TOKEN": cookie.value} if cookie else {}


def register(client, email="user@example.com", password="password123"):
    res = client.post("/api/auth/register", json={"email": email, "password": password})
    assert res.status_code == 201, res.get_json()
    token = res.get_json().get("token")
    if token:  # pre-hardening API returned the token in the body
        return {"Authorization": f"Bearer {token}"}
    return csrf_headers(client)


@pytest.fixture
def auth(client):
    return register(client)
