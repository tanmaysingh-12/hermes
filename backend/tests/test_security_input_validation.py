"""
Audit finding #9 (plus everything found while checking it): malformed input
crashed the server.

The routes assumed each field had the right type: a number for a date, a
list for a name, "NaN" as an amount, month=13, or a JSON array instead of an
object all raised unhandled exceptions (HTTP 500). Some values SQLite
tolerates but PostgreSQL (production) rejects at commit time, like a
300-character name or an amount too large for NUMERIC(12,2). Every bad input
must now get a 400 with a readable message, never a 500.
"""
from datetime import date, timedelta

import io

import pytest

from app import create_app
from app.extensions import db
from tests.conftest import TestConfig, register

BAD_VALUES = [
    "not-a-date", "2026-13-45", 123, None, [], {"a": 1}, "abc", -5,
    "1e309", "NaN", "Infinity", True, "x" * 300, 1e12,
]


@pytest.fixture
def api():
    class NoPropagate(TestConfig):
        PROPAGATE_EXCEPTIONS = False  # report crashes as HTTP 500, like production

    app = create_app(NoPropagate)
    client = app.test_client()
    headers = register(client)
    tx = client.post("/api/transactions", json={"type": "expense", "name": "a", "amount": 1,
                                                "category": "food"}, headers=headers).get_json()["id"]
    rule = client.post("/api/recurring", json={"type": "expense", "name": "r", "amount": 1,
                                               "frequency": "monthly", "category": "food",
                                               "start_date": (date.today() + timedelta(days=30)).isoformat()}, headers=headers).get_json()["id"]
    yield client, headers, tx, rule
    with app.app_context():
        db.drop_all()


def _no_crash(res, what):
    assert res.status_code < 500, f"{what} -> {res.status_code} {res.get_data(as_text=True)[:120]}"


@pytest.mark.parametrize("field", ["date", "amount", "type", "name", "category", "split_people", "is_split"])
def test_transaction_fields_never_crash(api, field):
    client, h, tx, _ = api
    for value in BAD_VALUES:
        body = {"type": "expense", "name": "a", "amount": 1, "category": "food", field: value}
        _no_crash(client.post("/api/transactions", json=body, headers=h), f"POST {field}={value!r}")
        _no_crash(client.put(f"/api/transactions/{tx}", json={field: value}, headers=h), f"PUT {field}={value!r}")


@pytest.mark.parametrize("field", ["start_date", "end_date", "amount", "frequency", "type", "name", "active", "category"])
def test_recurring_fields_never_crash(api, field):
    client, h, _, rule = api
    for value in BAD_VALUES:
        body = {"type": "expense", "name": "r", "amount": 1, "frequency": "monthly",
                "category": "food", field: value}
        _no_crash(client.post("/api/recurring", json=body, headers=h), f"POST {field}={value!r}")
        _no_crash(client.put(f"/api/recurring/{rule}", json={field: value}, headers=h), f"PUT {field}={value!r}")


def test_invalid_end_date_is_a_400_not_a_crash(api):
    client, h, _, rule = api
    res = client.put(f"/api/recurring/{rule}", json={"end_date": "not-a-date"}, headers=h)
    assert res.status_code == 400
    assert "date" in res.get_json()["error"].lower()


@pytest.mark.parametrize("path", ["/api/auth/login", "/api/auth/register"])
def test_auth_fields_never_crash(api, path):
    client, _, _, _ = api
    for field in ("email", "password"):
        for value in BAD_VALUES:
            body = {"email": "x@y.co", "password": "password123", field: value}
            _no_crash(client.post(path, json=body), f"{path} {field}={value!r}")


def test_currency_never_crashes(api):
    client, h, _, _ = api
    for value in BAD_VALUES:
        _no_crash(client.put("/api/auth/me", json={"currency": value}, headers=h), f"currency={value!r}")


@pytest.mark.parametrize("body", [[1, 2], "str", 5])
def test_non_object_json_bodies_are_rejected(api, body):
    client, h, tx, rule = api
    for method, path in [("POST", "/api/auth/login"), ("POST", "/api/auth/register"),
                         ("POST", "/api/transactions"), ("PUT", f"/api/transactions/{tx}"),
                         ("POST", "/api/recurring"), ("PUT", f"/api/recurring/{rule}"),
                         ("PUT", "/api/auth/me")]:
        res = client.open(path, method=method, json=body, headers=h)
        _no_crash(res, f"{method} {path} body={body!r}")
        assert res.status_code == 400, f"{method} {path}"


@pytest.mark.parametrize("query", [
    "year=abc&month=1", "year=2026&month=13", "year=2026&month=0", "year=99999&month=1",
    "year=2026&month=1&months=abc", "year=2026&month=1&months=100000", "year=2026&month=1&months=-1",
])
def test_query_parameters_never_crash(api, query):
    client, h, _, _ = api
    for path in ("/api/transactions", "/api/transactions/summary", "/api/transactions/trend"):
        _no_crash(client.get(f"{path}?{query}", headers=h), f"{path}?{query}")


@pytest.mark.parametrize("row", [
    "2026-01-01,expense,a,food,NaN", "2026-01-01,expense,a,food,1e309",
    "2026-01-01,expense,a,food,1e12", f"2026-01-01,expense,{'x' * 300},food,5",
    "99999-01-01,expense,a,food,5",
])
def test_csv_import_rejects_bad_rows_without_crashing(api, row):
    client, h, _, _ = api
    data = {"file": (io.BytesIO(f"date,type,name,category,amount\n{row}\n".encode()), "f.csv")}
    res = client.post("/api/transactions/import", data=data, headers=h, content_type="multipart/form-data")
    _no_crash(res, row)
    assert res.get_json()["created"] == 0
    assert res.get_json()["errors"]


def test_valid_input_still_works(api):
    client, h, tx, rule = api
    ok = {"type": "expense", "name": "Groceries", "amount": "12.50", "category": "food", "date": "2026-11-03"}
    created = client.post("/api/transactions", json=ok, headers=h)
    assert created.status_code == 201 and created.get_json()["amount"] == 12.5
    assert client.put(f"/api/transactions/{tx}", json={"amount": 99.99, "date": "11/03/2026"}, headers=h).status_code == 200
    assert client.put(f"/api/recurring/{rule}", json={"end_date": (date.today() + timedelta(days=400)).isoformat(), "active": False}, headers=h).status_code == 200
    assert client.put(f"/api/recurring/{rule}", json={"end_date": None}, headers=h).status_code == 200
    assert client.get("/api/transactions/trend?year=2026&month=11&months=12", headers=h).status_code == 200
