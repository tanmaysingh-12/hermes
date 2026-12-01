import re

from datetime import datetime, timezone

from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
    set_access_cookies,
    unset_jwt_cookies,
)

from .extensions import db, limiter
from .models import RevokedToken, User
from .validation import clean_currency

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _login_email_key():
    data = request.get_json(silent=True) or {}
    return "login-account:" + str(data.get("email") or "").strip().lower()


def _failed_login(response):
    return response.status_code == 401


def _session_response(user, status):
    """Start a session: the token goes in an HttpOnly cookie, never in the
    JSON body, so page JavaScript (and any injected script) can't read it."""
    response = jsonify({"user": user.to_dict()})
    set_access_cookies(response, create_access_token(identity=str(user.id)))
    return response, status


@bp.post("/register")
@limiter.limit("10 per hour")
def register():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not EMAIL_RE.match(email):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters."}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "An account with that email already exists."}), 409

    user = User(email=email)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    return _session_response(user, 201)


@bp.post("/login")
# Brute-force protection: failed attempts are capped per client IP and, so
# rotating IPs doesn't help, per account.
@limiter.limit("5 per 15 minutes", deduct_when=_failed_login)
@limiter.limit("10 per 15 minutes", key_func=_login_email_key, deduct_when=_failed_login)
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "Invalid email or password."}), 401

    return _session_response(user, 200)


@bp.post("/logout")
@jwt_required()
def logout():
    """Revoke this session on the server, then clear the browser cookies.

    Deleting the cookie alone isn't enough: a copied token would keep
    working until it expired (checklist #4).
    """
    claims = get_jwt()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    RevokedToken.query.filter(RevokedToken.expires_at < now).delete()  # tidy up
    db.session.add(RevokedToken(
        jti=claims["jti"],
        expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc).replace(tzinfo=None),
    ))
    db.session.commit()
    response = jsonify({"ok": True})
    unset_jwt_cookies(response)
    return response


@bp.get("/me")
@jwt_required()
def me():
    user = User.query.get_or_404(int(get_jwt_identity()))
    return jsonify(user.to_dict())


@bp.put("/me")
@jwt_required()
def update_me():
    user = User.query.get_or_404(int(get_jwt_identity()))
    data = request.get_json(silent=True) or {}
    if "currency" in data:
        try:
            user.currency = clean_currency(data["currency"])
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
    db.session.commit()
    return jsonify(user.to_dict())
