"""
Audit finding #1: stored XSS via the `category` field.

The frontend renders `category` into the page with innerHTML without
escaping it (app.js renderTxList / renderRecurringList), and the API
accepted any string as a category. A crafted category (for example from
a malicious CSV import) therefore ran JavaScript in the victim's browser,
where it could read the JWT from localStorage and take over the account.

These tests prove the API now rejects anything that isn't a known
category or currency, on every path that writes one.
"""
from datetime import date, timedelta

import io

import pytest

XSS = "<img src=x onerror=alert(document.cookie)>"
VALID_CATEGORIES = ["bills", "food", "eating out", "transport", "entertainment", "health", "other"]


def _create_tx(client, auth, **overrides):
    body = {"type": "expense", "name": "Lunch", "amount": 12.5, "category": "food"}
    body.update(overrides)
    return client.post("/api/transactions", json=body, headers=auth)


def test_create_transaction_rejects_html_category(client, auth):
    res = _create_tx(client, auth, category=XSS)
    assert res.status_code == 400


def test_update_transaction_rejects_html_category(client, auth):
    tx_id = _create_tx(client, auth).get_json()["id"]
    res = client.put(f"/api/transactions/{tx_id}", json={"category": XSS}, headers=auth)
    assert res.status_code == 400
    listed = client.get("/api/transactions", headers=auth).get_json()
    assert listed[0]["category"] == "food"


def test_csv_import_rejects_html_category(client, auth):
    csv_text = (
        "date,type,name,category,amount\n"
        f"2026-11-01,expense,Evil,\"{XSS}\",10\n"
        "2026-11-02,expense,Groceries,food,20\n"
    )
    data = {"file": (io.BytesIO(csv_text.encode()), "import.csv")}
    res = client.post("/api/transactions/import", data=data, headers=auth,
                      content_type="multipart/form-data")
    body = res.get_json()
    assert body["created"] == 1
    assert any("Row 2" in e for e in body["errors"])
    stored = client.get("/api/transactions", headers=auth).get_json()
    assert all(t["category"] in VALID_CATEGORIES + [None] for t in stored)


def test_recurring_create_rejects_html_category(client, auth):
    res = client.post("/api/recurring", json={
        "type": "expense", "name": "Rent", "amount": 900,
        "frequency": "monthly", "category": XSS,
    }, headers=auth)
    assert res.status_code == 400


def test_recurring_update_rejects_html_category(client, auth):
    rule = client.post("/api/recurring", json={
        "type": "expense", "name": "Rent", "amount": 900,
        "frequency": "monthly", "category": "bills", "start_date": (date.today() + timedelta(days=30)).isoformat(),
    }, headers=auth).get_json()
    res = client.put(f"/api/recurring/{rule['id']}", json={"category": XSS}, headers=auth)
    assert res.status_code == 400


def test_currency_rejects_html(client, auth):
    res = client.put("/api/auth/me", json={"currency": "<b>x</b>"}, headers=auth)
    assert res.status_code == 400


@pytest.mark.parametrize("category", VALID_CATEGORIES)
def test_valid_categories_still_accepted(client, auth, category):
    assert _create_tx(client, auth, category=category).status_code == 201


def test_valid_currency_still_accepted(client, auth):
    res = client.put("/api/auth/me", json={"currency": "$"}, headers=auth)
    assert res.status_code == 200
    assert res.get_json()["currency"] == "$"
