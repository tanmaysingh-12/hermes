"""
Checklist #16 (missing rate limiting).

Before: /api/auth/login accepted unlimited guesses, so a password could be
brute-forced. After: 5 attempts per client IP per 15 minutes, plus a
per-account cap that still applies if the attacker rotates IPs. Excess
requests get 429 with a Retry-After header.
"""
import pytest

from app import create_app
from app.extensions import db
from tests.conftest import TestConfig


class RateLimitedConfig(TestConfig):
    RATELIMIT_ENABLED = True


@pytest.fixture
def rl_client():
    from app.extensions import limiter

    app = create_app(RateLimitedConfig)
    limiter.reset()
    yield app.test_client()
    limiter.reset()
    with app.app_context():
        db.drop_all()


def _login(client, email="victim@example.com", ip="203.0.113.7"):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": "wrong-password"},
        environ_base={"REMOTE_ADDR": ip},
    )


def test_login_is_limited_per_ip(rl_client):
    for i in range(5):
        assert _login(rl_client, email=f"user{i}@example.com").status_code == 401
    res = _login(rl_client, email="another@example.com")
    assert res.status_code == 429
    assert int(res.headers["Retry-After"]) > 0


def test_login_is_limited_per_account_across_ips(rl_client):
    statuses = [_login(rl_client, ip=f"198.51.100.{i}").status_code for i in range(11)]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


def test_other_ips_are_not_blocked(rl_client):
    for _ in range(6):
        _login(rl_client, ip="203.0.113.7")
    assert _login(rl_client, email="someone@example.com", ip="203.0.113.8").status_code == 401


def test_register_is_limited(rl_client):
    codes = [
        rl_client.post("/api/auth/register", json={"email": "bad"},
                       environ_base={"REMOTE_ADDR": "203.0.113.9"}).status_code
        for _ in range(11)
    ]
    assert codes[-1] == 429
