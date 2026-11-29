from fastapi.testclient import TestClient

from app.main import app


def test_health():
    assert TestClient(app).get("/health").json() == {"status": "ok"}


def test_database_url_survives_awkward_passwords(monkeypatch):
    from app.db_url import database_url

    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:w/rd%!x")
    monkeypatch.setenv("POSTGRES_USER", "lemeau")
    monkeypatch.setenv("POSTGRES_DB", "lemeau")
    monkeypatch.setenv("POSTGRES_HOST", "postgres")
    url = database_url()
    assert url.host == "postgres" and url.password == "p@ss:w/rd%!x" and url.username == "lemeau"
