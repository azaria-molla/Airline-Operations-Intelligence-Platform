from aoi import __version__
from aoi.main import healthz, greeting


def test_healthz_returns_ok() -> None:
    payload = healthz()
    assert payload.status == "ok"
    assert payload.version == __version__


def test_greeting_returns_message() -> None:
    payload = greeting()
    assert "Airline Operations Intelligence" in payload.message
