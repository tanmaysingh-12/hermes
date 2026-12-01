"""Request-level protections: client IP detection and security headers."""
from flask import current_app, request


def client_ip():
    """The visitor's IP, used to key rate limits (checklist #16).

    On Render, requests arrive through Cloudflare and Render's proxy, so
    request.remote_addr is a proxy. X-Forwarded-For can't be trusted as-is:
    Render appends to whatever the client sent, so its first entry is
    attacker-controlled. Prefer CF-Connecting-IP (set by Cloudflare), then
    the last X-Forwarded-For entry (added by Render's proxy). Login also has
    a per-account limit that doesn't depend on IPs at all.
    """
    if current_app.config.get("TRUST_PROXY_HEADERS"):
        cf_ip = request.headers.get("CF-Connecting-IP", "").strip()
        if cf_ip:
            return cf_ip
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.remote_addr or "unknown"


# Only this site's own scripts may run; inline <script> and onclick="" are
# blocked, so injected markup can't execute. Inline style attributes are
# still allowed (lower risk; the UI sets styles from JS). Google Fonts is the
# only third-party origin the page loads from.
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


def register_security_headers(app):
    """Checklist #14: send standard security headers on every response."""

    @app.after_request
    def _set_headers(response):
        h = response.headers
        h.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if app.config.get("HSTS_ENABLED"):
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if request.path.startswith("/api/"):
            # Financial data shouldn't sit in browser or proxy caches.
            h["Cache-Control"] = "no-store"
        return response
