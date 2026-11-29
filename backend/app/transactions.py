import csv
import io
import json
from datetime import date, datetime
from calendar import monthrange

from flask import Blueprint, request, jsonify, Response
from flask_jwt_extended import jwt_required, get_jwt_identity

from .extensions import db
from .models import Transaction
from .recurring_engine import run_due_rules_for_user
from .validation import clean_category

bp = Blueprint("transactions", __name__, url_prefix="/api/transactions")

VALID_TYPES = {"income", "expense"}
CSV_FIELDS = ["date", "type", "name", "category", "amount"]


def _current_user_id():
    return int(get_jwt_identity())


def _parse_date(value, fallback=None):
    if not value:
        return fallback or date.today()
    if isinstance(value, date):
        return value
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date format: {value}")


@bp.before_request
@jwt_required()
def _run_due_recurring_first():
    # Materialize any recurring transactions that have come due before we
    # answer any transactions request, so the data the client sees is fresh.
    run_due_rules_for_user(_current_user_id())


@bp.get("")
def list_transactions():
    q = Transaction.query.filter_by(user_id=_current_user_id())

    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)  # 1-12
    if year and month:
        start = date(year, month, 1)
        end = date(year, month, monthrange(year, month)[1])
        q = q.filter(Transaction.date >= start, Transaction.date <= end)

    txs = q.order_by(Transaction.date.desc(), Transaction.id.desc()).all()
    return jsonify([t.to_dict() for t in txs])


@bp.post("")
def create_transaction():
    data = request.get_json(silent=True) or {}
    tx_type = data.get("type")
    name = (data.get("name") or "").strip()
    amount = data.get("amount")

    if tx_type not in VALID_TYPES:
        return jsonify({"error": "type must be 'income' or 'expense'."}), 400
    if not name:
        return jsonify({"error": "name is required."}), 400
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return jsonify({"error": "amount must be a number."}), 400
    if amount <= 0:
        return jsonify({"error": "amount must be greater than zero."}), 400

    try:
        tx_date = _parse_date(data.get("date"))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    try:
        category = clean_category(data.get("category"), tx_type)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    split_people = data.get("split_people") or []

    tx = Transaction(
        user_id=_current_user_id(),
        type=tx_type,
        name=name,
        category=category,
        amount=amount,
        date=tx_date,
        is_split=bool(data.get("is_split", False)),
        split_people=json.dumps(split_people) if split_people else None,
    )
    db.session.add(tx)
    db.session.commit()
    return jsonify(tx.to_dict()), 201


@bp.put("/<int:tx_id>")
def update_transaction(tx_id):
    tx = Transaction.query.filter_by(id=tx_id, user_id=_current_user_id()).first_or_404()
    data = request.get_json(silent=True) or {}

    if "type" in data:
        if data["type"] not in VALID_TYPES:
            return jsonify({"error": "type must be 'income' or 'expense'."}), 400
        tx.type = data["type"]
    if "name" in data:
        name = (data["name"] or "").strip()
        if not name:
            return jsonify({"error": "name cannot be empty."}), 400
        tx.name = name
    if "category" in data or "type" in data:
        try:
            tx.category = clean_category(data.get("category", tx.category), tx.type)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
    if "amount" in data:
        try:
            amount = float(data["amount"])
        except (TypeError, ValueError):
            return jsonify({"error": "amount must be a number."}), 400
        if amount <= 0:
            return jsonify({"error": "amount must be greater than zero."}), 400
        tx.amount = amount
    if "date" in data:
        try:
            tx.date = _parse_date(data["date"])
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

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
    year = request.args.get("year", type=int)
    month = request.args.get("month", type=int)
    q = Transaction.query.filter_by(user_id=_current_user_id())
    if year and month:
        start = date(year, month, 1)
        end = date(year, month, monthrange(year, month)[1])
        q = q.filter(Transaction.date >= start, Transaction.date <= end)

    txs = q.all()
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
    months_back = request.args.get("months", default=6, type=int)
    anchor_year = request.args.get("year", type=int) or date.today().year
    anchor_month = request.args.get("month", type=int) or date.today().month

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
                "name": t.name,
                "category": t.category or "",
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
    missing = [f for f in ("date", "type", "name", "amount") if f not in (reader.fieldnames or [])]
    if missing:
        return jsonify({"error": f"CSV is missing required columns: {', '.join(missing)}"}), 400

    created, errors = 0, []
    for i, row in enumerate(reader, start=2):  # row 1 is the header
        try:
            tx_type = (row.get("type") or "").strip().lower()
            if tx_type not in VALID_TYPES:
                raise ValueError(f"type must be 'income' or 'expense', got '{tx_type}'")
            name = (row.get("name") or "").strip()
            if not name:
                raise ValueError("name is required")
            amount = float(row.get("amount"))
            if amount <= 0:
                raise ValueError("amount must be greater than zero")
            tx_date = _parse_date(row.get("date"))
            category = clean_category(row.get("category"), tx_type)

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
        except Exception as e:
            errors.append(f"Row {i}: {e}")
            if len(errors) >= 25:
                errors.append("Too many errors — stopped listing further rows.")
                break

    db.session.commit()
    return jsonify({"created": created, "errors": errors}), 200
