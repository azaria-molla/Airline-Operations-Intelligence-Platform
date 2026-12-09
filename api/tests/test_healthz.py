from fastapi.testclient import TestClient

from aoi import __version__
from aoi.main import app

client = TestClient(app)


def test_healthz_returns_ok() -> None:
    res = client.get("/healthz")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__


def test_greeting_returns_message() -> None:
    res = client.get("/greeting")
    assert res.status_code == 200
    assert "Airline Operations Intelligence" in res.json()["message"]
