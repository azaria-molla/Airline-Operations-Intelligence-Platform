"""Integration test for POST /scenarios/load + GET /runs/{id}/state.

Uses an in-memory SQLite engine wired through ``aoi.db.get_engine``'s
cache and the ``core.tables`` metadata; Postgres-specific features aren't
needed for this slice (no server-side defaults are exercised in the
test — ``created_at`` is DB-supplied and simply not asserted on).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from aoi import db as db_module
from aoi import main as main_module
from aoi.config import settings
from aoi.core.tables import metadata
from aoi.main import app


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    db_path = tmp_path / "test.db"
    eng = create_engine(f"sqlite+pysqlite:///{db_path}", future=True)
    metadata.create_all(eng)

    def _stub() -> Engine:
        return eng

    db_module.get_engine.cache_clear()
    db_original = db_module.get_engine
    main_original = main_module.get_engine
    db_module.get_engine = _stub  # type: ignore[assignment]
    main_module.get_engine = _stub  # type: ignore[assignment]
    try:
        yield eng
    finally:
        db_module.get_engine = db_original  # type: ignore[assignment]
        main_module.get_engine = main_original  # type: ignore[assignment]
        db_module.get_engine.cache_clear()


@pytest.fixture
def scenarios_dir() -> Iterator[Path]:
    original = settings.scenarios_dir
    settings.scenarios_dir = Path(__file__).resolve().parents[2] / "scenarios"
    try:
        yield settings.scenarios_dir
    finally:
        settings.scenarios_dir = original


def test_load_scenario_creates_run_and_state_is_readable(
    engine: Engine, scenarios_dir: Path
) -> None:
    assert (scenarios_dir / "00-flights-only.yaml").is_file()
    client = TestClient(app)

    load = client.post("/scenarios/load", json={"scenario_name": "00-flights-only"})
    assert load.status_code == 200, load.text
    body = load.json()
    assert body["loaded_flights"] == 3
    assert body["loaded_events"] == 0
    run_id = body["run_id"]
    assert run_id and len(run_id) == 32

    state = client.get(f"/runs/{run_id}/state")
    assert state.status_code == 200, state.text
    s = state.json()
    assert s["run_id"] == run_id
    assert s["scenario_name"] == "00-flights-only"
    # SQLite strips tz info on round-trip; compare the naive instant.
    got = datetime.fromisoformat(s["clock_start_utc"]).replace(tzinfo=None)
    assert got == datetime(2026, 12, 15, 5, 0, tzinfo=UTC).replace(tzinfo=None)
    assert s["alerts"] == []
    assert [f["flight_id"] for f in s["flights"]] == [
        "ET302:2026-12-15",
        "ET308:2026-12-15",
        "ET500:2026-12-15",
    ]
    first = s["flights"][0]
    assert first["origin"] == "ADD"
    assert first["destination"] == "NBO"
    assert first["tail"] == "ET-AUP"
    assert first["aircraft_type"] == "B788"


def test_unknown_scenario_returns_404(engine: Engine, scenarios_dir: Path) -> None:
    client = TestClient(app)
    res = client.post("/scenarios/load", json={"scenario_name": "99-does-not-exist"})
    assert res.status_code == 404


def test_invalid_scenario_name_is_rejected(engine: Engine, scenarios_dir: Path) -> None:
    client = TestClient(app)
    res = client.post("/scenarios/load", json={"scenario_name": "../etc/passwd"})
    assert res.status_code == 400


def test_invalid_yaml_returns_400_with_legible_body(
    engine: Engine, tmp_path: Path
) -> None:
    # Write the fixture into an isolated directory so a crashed run or a
    # parallel test cannot leave a stray file in the repo's scenarios/.
    iso_dir = tmp_path / "scenarios"
    iso_dir.mkdir()
    (iso_dir / "99-broken.yaml").write_text("name: broken\nflights: []\n")
    original = settings.scenarios_dir
    settings.scenarios_dir = iso_dir
    try:
        client = TestClient(app)
        res = client.post("/scenarios/load", json={"scenario_name": "99-broken"})
        assert res.status_code == 400
        detail = res.json()["detail"]
        # Legible = "<field path>: <message>" segments, not a repr of dicts.
        assert isinstance(detail, str)
        assert "'type':" not in detail and "'loc':" not in detail
        assert "clock" in detail
        assert "Field required" in detail or "flights" in detail
    finally:
        settings.scenarios_dir = original


def test_unknown_run_state_returns_404(engine: Engine, scenarios_dir: Path) -> None:
    client = TestClient(app)
    res = client.get("/runs/deadbeef/state")
    assert res.status_code == 404
