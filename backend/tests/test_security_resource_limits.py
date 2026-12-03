"""
"Run up my bill": unbounded data growth.

Hermes has no AI API to abuse, but its database is a metered resource
(Neon's free plan: 0.5 GB storage and limited compute hours; a paid plan
bills by usage). Before this fix one account could:
- create a daily recurring rule backdated to 1900, which generated up to 60
  rows on every page load until it had produced ~46,000;
- import 40,000 rows in a single 1.2 MB CSV upload;
- create unlimited transactions and recurring rules.
Each account now has hard caps, and backdating is bounded.
"""
import io
from datetime import date, timedelta

import pytest

from app import config_limits
from app.models import Transaction


def _rule(client, auth, **overrides):
    body = {"type": "expense", "name": "Gym", "category": "health", "amount": 30,
            "frequency": "monthly", "start_date": date.today().isoformat()}
    body.update(overrides)
    return client.post("/api/recurring", json=body, headers=auth)


def test_recurring_start_date_cannot_be_backdated_far(client, auth):
    res = _rule(client, auth, frequency="daily", start_date="1900-01-01")
    assert res.status_code == 400
    assert "start_date" in res.get_json()["error"]


def test_recent_backdating_still_allowed(client, auth):
    month_ago = (date.today() - timedelta(days=30)).isoformat()
    assert _rule(client, auth, start_date=month_ago).status_code == 201


def test_end_date_cannot_be_before_start_date(client, auth):
    res = _rule(client, auth, end_date=(date.today() - timedelta(days=1)).isoformat())
    assert res.status_code == 400


def test_recurring_rules_are_capped_per_user(client, auth, monkeypatch):
    monkeypatch.setattr(config_limits, "MAX_RULES_PER_USER", 3)
    assert [_rule(client, auth).status_code for _ in range(4)] == [201, 201, 201, 400]


def test_transactions_are_capped_per_user(client, auth, monkeypatch):
    monkeypatch.setattr(config_limits, "MAX_TRANSACTIONS_PER_USER", 3)
    body = {"type": "income", "name": "Pay", "amount": 10}
    codes = [client.post("/api/transactions", json=body, headers=auth).status_code for _ in range(4)]
    assert codes == [201, 201, 201, 400]


def test_csv_import_row_limit(client, auth):
    rows = config_limits.MAX_IMPORT_ROWS + 1
    text = "date,type,name,category,amount\n" + "".join(
        f"2026-01-01,expense,r{i},food,1\n" for i in range(rows))
    res = client.post("/api/transactions/import", data={"file": (io.BytesIO(text.encode()), "f.csv")},
                      headers=auth, content_type="multipart/form-data")
    assert res.status_code == 400
    assert client.get("/api/transactions", headers=auth).get_json() == []


def test_csv_import_respects_transaction_cap(client, auth, monkeypatch):
    monkeypatch.setattr(config_limits, "MAX_TRANSACTIONS_PER_USER", 5)
    text = "date,type,name,category,amount\n" + "".join(
        f"2026-01-01,expense,r{i},food,1\n" for i in range(8))
    res = client.post("/api/transactions/import", data={"file": (io.BytesIO(text.encode()), "f.csv")},
                      headers=auth, content_type="multipart/form-data")
    assert res.status_code == 400
    assert len(client.get("/api/transactions", headers=auth).get_json()) == 0


def test_recurring_generation_stops_at_transaction_cap(app, client, auth, monkeypatch):
    monkeypatch.setattr(config_limits, "MAX_TRANSACTIONS_PER_USER", 10)
    start = (date.today() - timedelta(days=200)).isoformat()
    assert _rule(client, auth, frequency="daily", start_date=start).status_code == 201
    for _ in range(5):
        client.get("/api/transactions", headers=auth)
    with app.app_context():
        assert Transaction.query.count() <= 10
