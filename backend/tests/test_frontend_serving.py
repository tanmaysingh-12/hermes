"""The backend serves the static frontend, so the app runs at a single URL."""


def test_index_is_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"<html" in res.data.lower()


def test_static_assets_are_served(client):
    for path in ("/js/app.js", "/js/api.js", "/css/styles.css", "/config.js"):
        assert client.get(path).status_code == 200, path


def test_cannot_read_files_outside_frontend(client):
    for path in ("/../backend/config.py", "/..%2Fbackend%2Fconfig.py", "/%2e%2e/backend/config.py"):
        res = client.get(path)
        assert res.status_code == 404, path
        assert b"SECRET_KEY" not in res.data


def test_api_and_health_still_work(client, auth):
    assert client.get("/health").get_json() == {"status": "ok"}
    assert client.get("/api/transactions", headers=auth).status_code == 200


def test_unknown_api_route_returns_json_404(client):
    res = client.get("/api/does-not-exist")
    assert res.status_code == 404
