from datetime import date, timedelta

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from .extensions import db
from .models import RecurringRule
from .recurring_engine import run_due_rules_for_user
from . import config_limits
from .validation import (
    ValidationError,
    clean_category,
    json_body,
    parse_amount,
    parse_bool,
    parse_choice,
    parse_date,
    parse_text,
)

bp = Blueprint("recurring", __name__, url_prefix="/api/recurring")

VALID_TYPES = {"income", "expense"}
VALID_FREQ = {"daily", "weekly", "monthly", "yearly"}


def _current_user_id():
    return int(get_jwt_identity())


def _check_start_window(start):
    """A rule backdated by decades would generate thousands of rows."""
    today = date.today()
    earliest = today - timedelta(days=config_limits.MAX_BACKDATE_DAYS)
    latest = today + timedelta(days=config_limits.MAX_FUTURE_DAYS)
    if not earliest <= start <= latest:
        raise ValidationError(f"start_date must be between {earliest.isoformat()} and {latest.isoformat()}.")


def _check_end_after_start(start, end):
    if end is not None and end < start:
        raise ValidationError("end_date can't be before start_date.")


def _optional_date(value, field):
    return parse_date(value, field, formats=("%Y-%m-%d",)) if value not in (None, "") else None


@bp.before_request
@jwt_required()
def _auth_only():
    pass


@bp.get("")
def list_rules():
    rules = RecurringRule.query.filter_by(user_id=_current_user_id()).order_by(
        RecurringRule.next_due_date.asc()
    ).all()
    return jsonify([r.to_dict() for r in rules])


@bp.post("")
def create_rule():
    data = json_body()
    tx_type = parse_choice(data.get("type"), VALID_TYPES, "type")
    name = parse_text(data.get("name"), "name")
    frequency = parse_choice(data.get("frequency"), VALID_FREQ, "frequency")
    amount = parse_amount(data.get("amount"))
    start = _optional_date(data.get("start_date"), "start_date") or date.today()
    end = _optional_date(data.get("end_date"), "end_date")
    category = clean_category(data.get("category"), tx_type)
    _check_start_window(start)
    _check_end_after_start(start, end)
    if RecurringRule.query.filter_by(user_id=_current_user_id()).count() >= config_limits.MAX_RULES_PER_USER:
        raise ValidationError(f"Accounts are limited to {config_limits.MAX_RULES_PER_USER} recurring rules.")

    rule = RecurringRule(
        user_id=_current_user_id(),
        type=tx_type,
        name=name,
        category=category,
        amount=amount,
        frequency=frequency,
        start_date=start,
        next_due_date=start,
        end_date=end,
        active=True,
    )
    db.session.add(rule)
    db.session.commit()

    # Immediately materialize anything that's already due (e.g. start_date in the past).
    run_due_rules_for_user(_current_user_id())

    return jsonify(rule.to_dict()), 201


@bp.put("/<int:rule_id>")
def update_rule(rule_id):
    rule = RecurringRule.query.filter_by(id=rule_id, user_id=_current_user_id()).first_or_404()
    data = json_body()

    # Validate everything before changing anything.
    changes = {}
    if "name" in data:
        changes["name"] = parse_text(data["name"], "name")
    if "category" in data:
        changes["category"] = clean_category(data["category"], rule.type)
    if "amount" in data:
        changes["amount"] = parse_amount(data["amount"])
    if "frequency" in data:
        changes["frequency"] = parse_choice(data["frequency"], VALID_FREQ, "frequency")
    if "end_date" in data:
        changes["end_date"] = _optional_date(data["end_date"], "end_date")
        _check_end_after_start(rule.start_date, changes["end_date"])
    if "active" in data:
        changes["active"] = parse_bool(data["active"], "active")

    for field, value in changes.items():
        setattr(rule, field, value)
    db.session.commit()
    return jsonify(rule.to_dict())


@bp.delete("/<int:rule_id>")
def delete_rule(rule_id):
    rule = RecurringRule.query.filter_by(id=rule_id, user_id=_current_user_id()).first_or_404()
    db.session.delete(rule)
    db.session.commit()
    return "", 204


@bp.post("/run")
def run_now():
    """Manually trigger recurring-rule processing (also runs automatically
    whenever /api/transactions is hit)."""
    created = run_due_rules_for_user(_current_user_id())
    return jsonify({"created": len(created)})
