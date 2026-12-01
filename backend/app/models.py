import json
from datetime import datetime, date

from werkzeug.security import generate_password_hash, check_password_hash

from .extensions import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    currency = db.Column(db.String(8), nullable=False, default="$")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    transactions = db.relationship(
        "Transaction", backref="user", lazy=True, cascade="all, delete-orphan"
    )
    recurring_rules = db.relationship(
        "RecurringRule", backref="user", lazy=True, cascade="all, delete-orphan"
    )

    def set_password(self, raw_password):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        return check_password_hash(self.password_hash, raw_password)

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "currency": self.currency,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Transaction(db.Model):
    __tablename__ = "transactions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    type = db.Column(db.String(10), nullable=False)  # 'income' | 'expense'
    name = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(50), nullable=True)  # null for income
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    date = db.Column(db.Date, nullable=False, default=date.today)

    is_split = db.Column(db.Boolean, default=False)
    split_people = db.Column(db.Text, nullable=True)  # JSON-encoded list of names

    recurring_rule_id = db.Column(
        db.Integer, db.ForeignKey("recurring_rules.id"), nullable=True
    )

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "type": self.type,
            "name": self.name,
            "category": self.category,
            "amount": float(self.amount),
            "date": self.date.isoformat() if self.date else None,
            "is_split": self.is_split,
            "split_people": json.loads(self.split_people) if self.split_people else [],
            "recurring_rule_id": self.recurring_rule_id,
        }


class RecurringRule(db.Model):
    __tablename__ = "recurring_rules"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    type = db.Column(db.String(10), nullable=False)  # 'income' | 'expense'
    name = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(50), nullable=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False)

    frequency = db.Column(db.String(10), nullable=False)  # daily|weekly|monthly|yearly
    start_date = db.Column(db.Date, nullable=False)
    next_due_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=True)
    active = db.Column(db.Boolean, default=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    transactions = db.relationship("Transaction", backref="recurring_rule", lazy=True)

    def to_dict(self):
        return {
            "id": self.id,
            "type": self.type,
            "name": self.name,
            "category": self.category,
            "amount": float(self.amount),
            "frequency": self.frequency,
            "start_date": self.start_date.isoformat(),
            "next_due_date": self.next_due_date.isoformat(),
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "active": self.active,
        }


class RevokedToken(db.Model):
    """Session tokens that were logged out before they expired.

    JWTs are valid until they expire, so logging out has to be recorded on
    the server: every authenticated request checks this table (checklist #4).
    """

    __tablename__ = "revoked_tokens"

    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(64), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime, nullable=False)
