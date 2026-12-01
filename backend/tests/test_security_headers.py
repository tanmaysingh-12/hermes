"""
Checklist #14 (missing security headers).

Every response should tell the browser to: only run scripts from this site
(CSP), refuse to be framed (clickjacking), not guess content types, and keep
URLs out of Referer headers. On the HTTPS production site, HSTS also forces
HTTPS on future visits.
"""
from app import create_app
from tests.conftest import TestConfig


def _csp(res):
    policy = res.headers.get("Content-Security-Policy", "")
    return {d.split()[0]: d.split()[1:] for d in policy.split(";") if d.strip()}


def test_csp_only_allows_own_scripts(client):
    csp = _csp(client.get("/"))
    assert csp.get("script-src") == ["'self'"]
    assert csp.get("object-src") == ["'none'"]
    assert csp.get("frame-ancestors") == ["'none'"]
    assert csp.get("connect-src") == ["'self'"]


def test_basic_security_headers_on_pages_and_api(client, auth):
    for path in ("/", "/api/transactions"):
        res = client.get(path, headers=auth)
        assert res.headers.get("X-Frame-Options") == "DENY", path
        assert res.headers.get("X-Content-Type-Options") == "nosniff", path
        assert res.headers.get("Referrer-Policy") == "no-referrer", path


def test_hsts_in_production():
    class ProdLike(TestConfig):
        HSTS_ENABLED = True
    res = create_app(ProdLike).test_client().get("/")
    assert "max-age=" in res.headers.get("Strict-Transport-Security", "")


def test_api_responses_are_not_cached(client, auth):
    assert "no-store" in client.get("/api/transactions", headers=auth).headers.get("Cache-Control", "")


def test_no_inline_event_handlers_in_frontend():
    # A strict CSP blocks inline handlers like onclick="...", so none may remain.
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parents[2] / "frontend"
    for f in [root / "index.html", *root.glob("js/*.js")]:
        found = re.findall(r"\son[a-z]+=\"", f.read_text())
        assert not found, f"{f.name} still has inline handlers: {found}"
