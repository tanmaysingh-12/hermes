"""
Logic for advancing recurring transaction rules and materializing them into
real Transaction rows.

Design: a RecurringRule stores its own `next_due_date`. Whenever we "run" the
engine (on login, on dashboard load, or via a scheduled job), we generate one
Transaction for every due date that has passed, then advance next_due_date
past today. This makes the system correct even if nobody visits the app for
weeks — nothing is lost, and nothing double-fires.
"""
from datetime import date, timedelta
import calendar

from . import config_limits
from .extensions import db
from .models import Transaction, RecurringRule

MAX_CATCHUP_OCCURRENCES = 60  # safety cap so a stale rule can't loop forever


def _add_months(d: date, months: int) -> date:
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def next_occurrence(d: date, frequency: str) -> date:
    if frequency == "daily":
        return d + timedelta(days=1)
    if frequency == "weekly":
        return d + timedelta(weeks=1)
    if frequency == "monthly":
        return _add_months(d, 1)
    if frequency == "yearly":
        return _add_months(d, 12)
    raise ValueError(f"Unknown frequency: {frequency}")


def run_rule(rule: RecurringRule, as_of: date = None, commit: bool = False, room: int = None):
    """
    Generate any Transactions that are now due for a single rule, and advance
    next_due_date. Returns the list of newly created Transaction objects.
    Does not commit the session unless commit=True (caller usually batches).
    `room` caps how many rows may be created (the account's remaining
    transaction allowance); the rule resumes from where it stopped once
    there is room again.
    """
    as_of = as_of or date.today()
    created = []

    if not rule.active:
        return created

    limit = MAX_CATCHUP_OCCURRENCES if room is None else min(MAX_CATCHUP_OCCURRENCES, room)
    occurrences = 0
    while rule.next_due_date <= as_of and occurrences < limit:
        if rule.end_date and rule.next_due_date > rule.end_date:
            rule.active = False
            break

        tx = Transaction(
            user_id=rule.user_id,
            type=rule.type,
            name=rule.name,
            category=rule.category,
            amount=rule.amount,
            date=rule.next_due_date,
            recurring_rule_id=rule.id,
        )
        db.session.add(tx)
        created.append(tx)

        rule.next_due_date = next_occurrence(rule.next_due_date, rule.frequency)
        occurrences += 1

    if commit:
        db.session.commit()

    return created


def run_due_rules_for_user(user_id: int, as_of: date = None):
    """Process every active recurring rule for a user. Commits once at the end."""
    as_of = as_of or date.today()
    rules = RecurringRule.query.filter_by(user_id=user_id, active=True).all()
    if not rules:
        return []

    # Never grow an account past its transaction cap ("run up my bill").
    room = config_limits.MAX_TRANSACTIONS_PER_USER - Transaction.query.filter_by(user_id=user_id).count()

    all_created = []
    for rule in rules:
        if room <= 0:
            break
        created = run_rule(rule, as_of=as_of, commit=False, room=room)
        room -= len(created)
        all_created.extend(created)

    if all_created:
        db.session.commit()

    return all_created
