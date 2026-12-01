"""
Checklist #4 (weak session handling), #11 (insecure client-side storage)
and #15 (CSRF).

Before: login returned the JWT in the response body, the frontend kept it in
localStorage (readable by any script on the page, so one XSS bug would leak
every session), tokens lived for 7 days, and "log out" only deleted the
browser's copy: a stolen token kept working until it expired.

After: the token lives in an HttpOnly cookie JavaScript can't read, expires
within a day, logout revokes it on the server, and because browsers attach
cookies automatically, every state-changing request must also carry a CSRF
token (double-submit pattern) plus SameSite=Strict.
"""
from datetime import timedelta

from tests.conftest import csrf_headers

CREDS = {"email": "user@example.com", "password": "password123"}


def _set_cookie_headers(res):
    return [v for k, v in res.headers if k.lower() == "set-cookie"]


def test_login_does_not_expose_token_to_javascript(client):
    client.post("/api/auth/register", json=CREDS)
    res = client.post("/api/auth/login", json=CREDS)
    assert res.status_code == 200
    assert "token" not in res.get_json()
    session_cookie = [c for c in _set_cookie_headers(res) if c.startswith("access_token_cookie=")]
    assert session_cookie, "session must be set as a cookie"
    assert "HttpOnly" in session_cookie[0]
    assert "SameSite=Strict" in session_cookie[0]


def test_register_does_not_expose_token_to_javascript(client):
    res = client.post("/api/auth/register", json=CREDS)
    assert res.status_code == 201
    assert "token" not in res.get_json()


def test_sessions_expire_within_a_day():
    import config
    assert config.Config.JWT_ACCESS_TOKEN_EXPIRES <= timedelta(days=1)


def test_logout_revokes_the_session_on_the_server(client):
    client.post("/api/auth/register", json=CREDS)
    stolen = client.get_cookie("access_token_cookie", path="/api/").value
    headers = csrf_headers(client)

    res = client.post("/api/auth/logout", headers=headers)
    assert res.status_code == 200

    # An attacker replaying the copied cookie after logout must be rejected.
    client.set_cookie("access_token_cookie", stolen, path="/api/")
    assert client.get("/api/auth/me").status_code == 401


def test_state_changing_request_without_csrf_token_is_rejected(client):
    client.post("/api/auth/register", json=CREDS)
    body = {"type": "expense", "name": "Lunch", "amount": 5, "category": "food"}
    # The cookie alone (what a malicious site could make the browser send)
    # must not be enough.
    assert client.post("/api/transactions", json=body).status_code == 401
    assert client.post("/api/transactions", json=body, headers=csrf_headers(client)).status_code == 201


def test_bearer_header_is_not_accepted(client):
    # Tokens are only valid from the HttpOnly cookie, never from JS-set headers.
    client.post("/api/auth/register", json=CREDS)
    raw = client.get_cookie("access_token_cookie", path="/api/").value
    client.delete_cookie("access_token_cookie", path="/api/")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {raw}"}).status_code == 401
