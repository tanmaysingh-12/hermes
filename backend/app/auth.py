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

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, limiter
from .models import RevokedToken, User
from .validation import ValidationError, clean_currency, json_body

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Only characters real addresses use: no <, >, quotes or spaces, so an email
# can never carry markup or script ("put a script in my username").
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")


# Checked against when the email has no account, so a login for an unknown
# email takes as long as a wrong password for a real one. Otherwise response
# times would reveal which emails are registered (audit finding #9b).
_DUMMY_PASSWORD_HASH = generate_password_hash("not-a-real-password")

SIGNUP_REJECTED = (
    "Couldn't create an account with those details. "
    "If you've signed up before, try logging in instead."
)


def _credentials():
    data = json_body()
    email, password = data.get("email"), data.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        raise ValidationError("Email and password are required.")
    if len(email) > 254 or len(password) > 200:
        raise ValidationError("Email or password is too long.")
    return email.strip().lower(), password


def _login_email_key():
    data = request.get_json(silent=True)
    email = data.get("email") if isinstance(data, dict) else None
    return "login-account:" + (email.strip().lower() if isinstance(email, str) else "")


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
    email, password = _credentials()

    if not EMAIL_RE.match(email):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters."}), 400
    if User.query.filter_by(email=email).first():
        # Don't confirm that this email has an account (audit finding #9b).
        # Without email verification signup can't hide it completely, so the
        # route is also rate limited.
        return jsonify({"error": SIGNUP_REJECTED}), 400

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
    email, password = _credentials()

    user = User.query.filter_by(email=email).first()
    if user is None:
        check_password_hash(_DUMMY_PASSWORD_HASH, password)  # same work, same timing
        return jsonify({"error": "Invalid email or password."}), 401
    if not user.check_password(password):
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
    data = json_body()
    if "currency" in data:
        user.currency = clean_currency(data["currency"])
    db.session.commit()
    return jsonify(user.to_dict())
