from datetime import date, datetime

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from .extensions import db
from .models import RecurringRule
from .recurring_engine import run_due_rules_for_user
from .validation import clean_category

bp = Blueprint("recurring", __name__, url_prefix="/api/recurring")

VALID_TYPES = {"income", "expense"}
VALID_FREQ = {"daily", "weekly", "monthly", "yearly"}


def _current_user_id():
    return int(get_jwt_identity())


def _parse_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date()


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
    data = request.get_json(silent=True) or {}
    tx_type = data.get("type")
    name = (data.get("name") or "").strip()
    amount = data.get("amount")
    frequency = data.get("frequency")

    if tx_type not in VALID_TYPES:
        return jsonify({"error": "type must be 'income' or 'expense'."}), 400
    if not name:
        return jsonify({"error": "name is required."}), 400
    if frequency not in VALID_FREQ:
        return jsonify({"error": f"frequency must be one of {sorted(VALID_FREQ)}."}), 400
    try:
        amount = float(amount)
        if amount <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"error": "amount must be a positive number."}), 400

    try:
        start = _parse_date(data.get("start_date")) if data.get("start_date") else date.today()
        end = _parse_date(data["end_date"]) if data.get("end_date") else None
    except ValueError:
        return jsonify({"error": "Dates must be in YYYY-MM-DD format."}), 400

    try:
        category = clean_category(data.get("category"), tx_type)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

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
    data = request.get_json(silent=True) or {}

    if "name" in data:
        name = (data["name"] or "").strip()
        if not name:
            return jsonify({"error": "name cannot be empty."}), 400
        rule.name = name
    if "category" in data:
        try:
            rule.category = clean_category(data["category"], rule.type)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
    if "amount" in data:
        try:
            amount = float(data["amount"])
            if amount <= 0:
                raise ValueError
            rule.amount = amount
        except (TypeError, ValueError):
            return jsonify({"error": "amount must be a positive number."}), 400
    if "frequency" in data:
        if data["frequency"] not in VALID_FREQ:
            return jsonify({"error": f"frequency must be one of {sorted(VALID_FREQ)}."}), 400
        rule.frequency = data["frequency"]
    if "end_date" in data:
        rule.end_date = _parse_date(data["end_date"]) if data["end_date"] else None
    if "active" in data:
        rule.active = bool(data["active"])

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
