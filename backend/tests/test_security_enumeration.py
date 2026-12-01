"""
Audit finding #9b: account enumeration.

An attacker shouldn't be able to learn which emails have Hermes accounts.
- Login: unknown emails skipped the (deliberately slow) password hash check,
  so they answered measurably faster than real accounts with a wrong
  password. Both paths now do the same work.
- Signup: answered 409 "An account with that email already exists." It now
  gives a neutral 400. (Signup can't hide this completely without email
  verification, so it also stays rate-limited to 10 attempts/hour per IP.)
"""
import time

CREDS = {"email": "real@example.com", "password": "password123"}


def _avg_login_seconds(client, email, password, runs=5):
    start = time.perf_counter()
    for _ in range(runs):
        res = client.post("/api/auth/login", json={"email": email, "password": password})
        assert res.status_code == 401
    return (time.perf_counter() - start) / runs


def test_login_takes_as_long_for_unknown_emails(client):
    client.post("/api/auth/register", json=CREDS)
    client.post("/api/auth/logout")
    known = _avg_login_seconds(client, CREDS["email"], "wrong-password")
    unknown = _avg_login_seconds(client, "nobody@example.com", "wrong-password")
    assert unknown > known * 0.5, f"unknown email answered in {unknown:.4f}s vs {known:.4f}s"


def test_login_errors_are_identical(client):
    client.post("/api/auth/register", json=CREDS)
    a = client.post("/api/auth/login", json={"email": CREDS["email"], "password": "nope-nope"})
    b = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "nope-nope"})
    assert (a.status_code, a.get_json()) == (b.status_code, b.get_json())


def test_signup_does_not_confirm_existing_accounts(client):
    client.post("/api/auth/register", json=CREDS)
    res = client.post("/api/auth/register", json=CREDS)
    assert res.status_code == 400
    assert "exist" not in res.get_json()["error"].lower()
