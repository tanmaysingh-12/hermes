import csv
import io
import json
from datetime import date
from calendar import monthrange

from flask import Blueprint, request, jsonify, Response
from flask_jwt_extended import jwt_required, get_jwt_identity

from .extensions import db
from .models import Transaction
from .recurring_engine import run_due_rules_for_user
from . import config_limits
from .validation import (
    MAX_YEAR,
    MIN_YEAR,
    ValidationError,
    clean_category,
    csv_safe,
    csv_unescape,
    json_body,
    parse_amount,
    parse_bool,
    parse_choice,
    parse_date,
    parse_people,
    parse_text,
    query_int,
)

bp = Blueprint("transactions", __name__, url_prefix="/api/transactions")

VALID_TYPES = {"income", "expense"}
CSV_FIELDS = ["date", "type", "name", "category", "amount"]


def _current_user_id():
    return int(get_jwt_identity())


def _require_room(user_id, adding=1):
    """Refuse writes that would push an account past its transaction cap."""
    existing = Transaction.query.filter_by(user_id=user_id).count()
    if existing + adding > config_limits.MAX_TRANSACTIONS_PER_USER:
        raise ValidationError(
            f"Accounts are limited to {config_limits.MAX_TRANSACTIONS_PER_USER:,} transactions. "
            "Delete some old ones to add more."
        )


def _month_filter(query):
    """Apply ?year=&month= if both are given and valid."""
    year = query_int("year", MIN_YEAR, MAX_YEAR)
    month = query_int("month", 1, 12)
    if year and month:
        start = date(year, month, 1)
        end = date(year, month, monthrange(year, month)[1])
        query = query.filter(Transaction.date >= start, Transaction.date <= end)
    return query


@bp.before_request
@jwt_required()
def _run_due_recurring_first():
    # Materialize any recurring transactions that have come due before we
    # answer any transactions request, so the data the client sees is fresh.
    run_due_rules_for_user(_current_user_id())


@bp.get("")
def list_transactions():
    q = _month_filter(Transaction.query.filter_by(user_id=_current_user_id()))
    txs = q.order_by(Transaction.date.desc(), Transaction.id.desc()).all()
    return jsonify([t.to_dict() for t in txs])


@bp.post("")
def create_transaction():
    data = json_body()
    _require_room(_current_user_id())
    tx_type = parse_choice(data.get("type"), VALID_TYPES, "type")
    date_value = data.get("date")
    tx = Transaction(
        user_id=_current_user_id(),
        type=tx_type,
        name=parse_text(data.get("name"), "name"),
        category=clean_category(data.get("category"), tx_type),
        amount=parse_amount(data.get("amount")),
        date=parse_date(date_value) if date_value not in (None, "") else date.today(),
        is_split=parse_bool(data.get("is_split", False), "is_split"),
    )
    people = parse_people(data.get("split_people"))
    tx.split_people = json.dumps(people) if people else None
    db.session.add(tx)
    db.session.commit()
    return jsonify(tx.to_dict()), 201


@bp.put("/<int:tx_id>")
def update_transaction(tx_id):
    tx = Transaction.query.filter_by(id=tx_id, user_id=_current_user_id()).first_or_404()
    data = json_body()

    # Validate everything before changing anything.
    tx_type = parse_choice(data["type"], VALID_TYPES, "type") if "type" in data else tx.type
    changes = {}
    if "name" in data:
        changes["name"] = parse_text(data["name"], "name")
    if "category" in data or "type" in data:
        changes["category"] = clean_category(data.get("category", tx.category), tx_type)
    if "amount" in data:
        changes["amount"] = parse_amount(data["amount"])
    if "date" in data:
        changes["date"] = parse_date(data["date"])

    tx.type = tx_type
    for field, value in changes.items():
        setattr(tx, field, value)
    db.session.commit()
    return jsonify(tx.to_dict())


@bp.delete("/<int:tx_id>")
def delete_transaction(tx_id):
    tx = Transaction.query.filter_by(id=tx_id, user_id=_current_user_id()).first_or_404()
    db.session.delete(tx)
    db.session.commit()
    return "", 204


@bp.get("/summary")
def summary():
    txs = _month_filter(Transaction.query.filter_by(user_id=_current_user_id())).all()
    income = sum(float(t.amount) for t in txs if t.type == "income")
    expense = sum(float(t.amount) for t in txs if t.type == "expense")

    by_category = {}
    for t in txs:
        if t.type == "expense":
            cat = t.category or "other"
            by_category[cat] = by_category.get(cat, 0) + float(t.amount)

    return jsonify(
        {
            "income": round(income, 2),
            "expense": round(expense, 2),
            "balance": round(income - expense, 2),
            "by_category": {k: round(v, 2) for k, v in by_category.items()},
        }
    )


@bp.get("/trend")
def trend():
    """Income/expense/balance totals for the trailing N months (default 6)."""
    months_back = query_int("months", 1, 24, default=6)
    anchor_year = query_int("year", MIN_YEAR, MAX_YEAR) or date.today().year
    anchor_month = query_int("month", 1, 12) or date.today().month

    labels, income_series, expense_series, balance_series = [], [], [], []

    y, m = anchor_year, anchor_month
    window = []
    for _ in range(months_back):
        window.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    window.reverse()

    txs = Transaction.query.filter_by(user_id=_current_user_id()).all()

    for (yy, mm) in window:
        month_txs = [t for t in txs if t.date.year == yy and t.date.month == mm]
        inc = sum(float(t.amount) for t in month_txs if t.type == "income")
        exp = sum(float(t.amount) for t in month_txs if t.type == "expense")
        labels.append(f"{yy}-{mm:02d}")
        income_series.append(round(inc, 2))
        expense_series.append(round(exp, 2))
        balance_series.append(round(inc - exp, 2))

    return jsonify(
        {
            "labels": labels,
            "income": income_series,
            "expense": expense_series,
            "balance": balance_series,
        }
    )


@bp.get("/export")
def export_csv():
    txs = (
        Transaction.query.filter_by(user_id=_current_user_id())
        .order_by(Transaction.date.asc())
        .all()
    )

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS)
    writer.writeheader()
    for t in txs:
        writer.writerow(
            {
                "date": t.date.isoformat(),
                "type": t.type,
                # Neutralise spreadsheet formulas (audit finding #5).
                "name": csv_safe(t.name),
                "category": csv_safe(t.category or ""),
                "amount": float(t.amount),
            }
        )

    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=hermes_transactions.csv"},
    )


@bp.post("/import")
def import_csv():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded. Attach it under the 'file' field."}), 400

    file = request.files["file"]
    try:
        text = file.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        return jsonify({"error": "File must be UTF-8 encoded CSV."}), 400

    reader = csv.DictReader(io.StringIO(text))
    try:
        fieldnames = reader.fieldnames or []
        rows = list(reader)
    except csv.Error:
        return jsonify({"error": "Couldn't read that file as CSV."}), 400
    missing = [f for f in ("date", "type", "name", "amount") if f not in fieldnames]
    if missing:
        return jsonify({"error": f"CSV is missing required columns: {', '.join(missing)}"}), 400
    if len(rows) > config_limits.MAX_IMPORT_ROWS:
        return jsonify({"error": f"Import at most {config_limits.MAX_IMPORT_ROWS:,} rows per file."}), 400
    _require_room(_current_user_id(), adding=len(rows))

    created, errors = 0, []
    for i, row in enumerate(rows, start=2):  # row 1 is the header
        try:
            tx_type = parse_choice((row.get("type") or "").strip().lower(), VALID_TYPES, "type")
            name = parse_text(csv_unescape(row.get("name")), "name")
            amount = parse_amount(row.get("amount"))
            date_value = row.get("date")
            tx_date = parse_date(date_value) if date_value else date.today()
            category = clean_category(csv_unescape(row.get("category")), tx_type)

            db.session.add(
                Transaction(
                    user_id=_current_user_id(),
                    type=tx_type,
                    name=name,
                    category=category,
                    amount=amount,
                    date=tx_date,
                )
            )
            created += 1
        except ValidationError as e:
            errors.append(f"Row {i}: {e}")
            if len(errors) >= 25:
                errors.append("Too many errors — stopped listing further rows.")
                break

    db.session.commit()
    return jsonify({"created": created, "errors": errors}), 200
