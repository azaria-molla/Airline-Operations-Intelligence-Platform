"""Engine single-step apply: EstimatedArrivalRevised end-to-end.

Loads the ``00b-one-event`` scenario, consumes its one event via
``/runs/{run_id}/step``, then verifies both the flight state and the
persisted JSON snapshot. The test deliberately speaks through the HTTP
surface so ``main.run_step`` and ``core.runs.step_run`` are exercised as
one unit.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine

from aoi.config import settings
from aoi.core.tables import events as events_t
from aoi.core.tables import flight_states as flight_states_t
from aoi.core.tables import state_snapshots as state_snapshots_t
from aoi.main import app


@pytest.fixture
def scenarios_dir() -> Iterator[Path]:
    original = settings.scenarios_dir
    settings.scenarios_dir = Path(__file__).resolve().parents[2] / "scenarios"
    try:
        yield settings.scenarios_dir
    finally:
        settings.scenarios_dir = original


def _load_one_event_run(client: TestClient) -> str:
    res = client.post("/scenarios/load", json={"scenario_name": "00b-one-event"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["loaded_flights"] == 2
    assert body["loaded_events"] == 1
    return str(body["run_id"])


def test_step_applies_estimated_arrival_and_writes_snapshot(
    engine: Engine, scenarios_dir: Path
) -> None:
    client = TestClient(app)
    run_id = _load_one_event_run(client)

    step = client.post(f"/runs/{run_id}/step")
    assert step.status_code == 200, step.text
    payload = step.json()
    assert payload["event_consumed"] == "00b-one-event:evt-001"
    assert payload["new_alerts"] == []
    assert payload["updated_alerts"] == []

    # flight_states row reflects the revised arrival.
    with engine.connect() as conn:
        state_row = conn.execute(
            select(flight_states_t).where(
                flight_states_t.c.run_id == run_id,
                flight_states_t.c.flight_id == "ET302:2026-12-15",
            ),
        ).one()
        snap_row = conn.execute(
            select(state_snapshots_t).where(state_snapshots_t.c.run_id == run_id),
        ).one()
        event_row = conn.execute(
            select(events_t).where(events_t.c.run_id == run_id),
        ).one()

    assert state_row.estimated_arrival == datetime(2026, 12, 15, 9, 10, tzinfo=UTC)
    # Engine clock advances to the event's received_at, not wall clock.
    assert state_row.updated_at == datetime(2026, 12, 15, 7, 52, tzinfo=UTC)
    assert event_row.applied_at is not None
    assert snap_row.after_event_id == "00b-one-event:evt-001"
    snap = snap_row.state
    # Snapshot records the engine clock (== event received_at).
    assert datetime.fromisoformat(snap["now_utc"]) == datetime(2026, 12, 15, 7, 52, tzinfo=UTC)
    et302 = next(f for f in snap["flights"] if f["flight_id"] == "ET302:2026-12-15")
    assert et302["estimated_arrival"] == "2026-12-15T09:10:00+00:00"
    et308 = next(f for f in snap["flights"] if f["flight_id"] == "ET308:2026-12-15")
    assert et308["estimated_arrival"] is None

    # Second /step consumes nothing; shape is stable.
    again = client.post(f"/runs/{run_id}/step")
    assert again.status_code == 200
    assert again.json() == {"event_consumed": None, "new_alerts": [], "updated_alerts": []}


def test_run_state_includes_estimated_arrival_after_step(
    engine: Engine, scenarios_dir: Path
) -> None:
    client = TestClient(app)
    run_id = _load_one_event_run(client)

    before = client.get(f"/runs/{run_id}/state").json()
    et302_before = next(f for f in before["flights"] if f["flight_id"] == "ET302:2026-12-15")
    assert et302_before["estimated_arrival"] is None

    assert client.post(f"/runs/{run_id}/step").status_code == 200

    after = client.get(f"/runs/{run_id}/state").json()
    et302_after = next(f for f in after["flights"] if f["flight_id"] == "ET302:2026-12-15")
    assert datetime.fromisoformat(et302_after["estimated_arrival"]) == datetime(
        2026, 12, 15, 9, 10, tzinfo=UTC
    )


def test_step_unknown_run_returns_404(engine: Engine, scenarios_dir: Path) -> None:
    client = TestClient(app)
    res = client.post("/runs/deadbeef/step")
    assert res.status_code == 404


def test_step_breaks_ties_by_numeric_event_sequence(engine: Engine) -> None:
    # Two events at the same received_at: evt-999 and evt-1000. Lexical
    # ordering places evt-1000 first; the numeric tie-break must apply
    # evt-999 first and evt-1000 second.
    from sqlalchemy import insert as sa_insert

    from aoi.core.runs import step_run
    from aoi.core.tables import events as events_t
    from aoi.core.tables import flights as flights_t
    from aoi.core.tables import runs as runs_t

    run_id = "run_tiebreak_0000000000000000000000000000"
    tie_at = datetime(2026, 12, 15, 7, 52, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            sa_insert(runs_t).values(
                run_id=run_id,
                scenario_name="00c-tiebreak",
                clock_start_utc=datetime(2026, 12, 15, 5, 0, tzinfo=UTC),
                created_at=datetime(2026, 12, 15, 5, 0, tzinfo=UTC),
            ),
        )
        conn.execute(
            sa_insert(flights_t),
            [
                {
                    "run_id": run_id,
                    "flight_id": "ET302:2026-12-15",
                    "iata_flight_number": "ET302",
                    "origin": "ADD",
                    "destination": "NBO",
                    "scheduled_departure": datetime(2026, 12, 15, 6, 30, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 8, 35, tzinfo=UTC),
                    "tail": "ET-AUP",
                    "aircraft_type": "B788",
                },
                {
                    "run_id": run_id,
                    "flight_id": "ET308:2026-12-15",
                    "iata_flight_number": "ET308",
                    "origin": "NBO",
                    "destination": "ADD",
                    "scheduled_departure": datetime(2026, 12, 15, 9, 40, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 11, 40, tzinfo=UTC),
                    "tail": "ET-AUP",
                    "aircraft_type": "B788",
                },
            ],
        )
        conn.execute(
            sa_insert(events_t),
            [
                {
                    "run_id": run_id,
                    "event_id": "00c-tiebreak:evt-1000",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": tie_at,
                    "received_at": tie_at,
                    "source": "test",
                    "flight_id": "ET308:2026-12-15",
                    "payload": {"estimated_arrival": "2026-12-15T12:00:00+00:00"},
                },
                {
                    "run_id": run_id,
                    "event_id": "00c-tiebreak:evt-999",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": tie_at,
                    "received_at": tie_at,
                    "source": "test",
                    "flight_id": "ET302:2026-12-15",
                    "payload": {"estimated_arrival": "2026-12-15T09:10:00+00:00"},
                },
            ],
        )

    first = step_run(engine, run_id)
    second = step_run(engine, run_id)
    assert first.event_consumed == "00c-tiebreak:evt-999"
    assert second.event_consumed == "00c-tiebreak:evt-1000"


def test_step_handles_scenario_name_containing_evt_and_large_sequence(
    engine: Engine,
) -> None:
    # Two regressions guarded here: splitting the suffix must be anchored
    # on ":evt-" (not "evt-"), so a scenario name like "00b-evt-demo" does
    # not confuse the tie-break; and the numeric cast must be BigInteger
    # so sequences beyond the 32-bit range still step.
    from sqlalchemy import insert as sa_insert

    from aoi.core.runs import step_run
    from aoi.core.tables import events as events_t
    from aoi.core.tables import flights as flights_t
    from aoi.core.tables import runs as runs_t

    run_id = "run_evtname_00000000000000000000000000000"
    tie_at = datetime(2026, 12, 15, 7, 52, tzinfo=UTC)
    with engine.begin() as conn:
        conn.execute(
            sa_insert(runs_t).values(
                run_id=run_id,
                scenario_name="00b-evt-demo",
                clock_start_utc=datetime(2026, 12, 15, 5, 0, tzinfo=UTC),
                created_at=datetime(2026, 12, 15, 5, 0, tzinfo=UTC),
            ),
        )
        conn.execute(
            sa_insert(flights_t).values(
                run_id=run_id,
                flight_id="ET302:2026-12-15",
                iata_flight_number="ET302",
                origin="ADD",
                destination="NBO",
                scheduled_departure=datetime(2026, 12, 15, 6, 30, tzinfo=UTC),
                scheduled_arrival=datetime(2026, 12, 15, 8, 35, tzinfo=UTC),
                tail="ET-AUP",
                aircraft_type="B788",
            ),
        )
        conn.execute(
            sa_insert(events_t),
            [
                {
                    "run_id": run_id,
                    "event_id": "00b-evt-demo:evt-2147483648",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": tie_at,
                    "received_at": tie_at,
                    "source": "test",
                    "flight_id": "ET302:2026-12-15",
                    "payload": {"estimated_arrival": "2026-12-15T10:00:00+00:00"},
                },
                {
                    "run_id": run_id,
                    "event_id": "00b-evt-demo:evt-001",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": tie_at,
                    "received_at": tie_at,
                    "source": "test",
                    "flight_id": "ET302:2026-12-15",
                    "payload": {"estimated_arrival": "2026-12-15T09:10:00+00:00"},
                },
            ],
        )

    first = step_run(engine, run_id)
    second = step_run(engine, run_id)
    assert first.event_consumed == "00b-evt-demo:evt-001"
    assert second.event_consumed == "00b-evt-demo:evt-2147483648"


def test_load_normalizes_datetime_payload_for_unknown_event_kind(
    engine: Engine,
) -> None:
    # Future event kinds pass scenario validation but have no engine
    # schema yet. YAML may parse a value like "2026-12-15T09:10:00Z" into
    # a Python datetime; the load path must JSON-normalize it before the
    # JSONB insert, otherwise persistence raises TypeError.
    from aoi.core.runs import create_run_from_scenario
    from aoi.core.scenario import Scenario
    from aoi.core.tables import events as events_t

    scenario = Scenario.model_validate(
        {
            "name": "00d-future-kind",
            "clock": {"start_utc": "2026-12-15T05:00:00Z"},
            "mtt_defaults": {"minutes": 40},
            "mtt_overrides": [],
            "flights": [
                {
                    "flight_id": "ET302:2026-12-15",
                    "iata_flight_number": "ET302",
                    "origin": "ADD",
                    "destination": "NBO",
                    "scheduled_departure": "2026-12-15T06:30:00Z",
                    "scheduled_arrival": "2026-12-15T08:35:00Z",
                    "tail": "ET-AUP",
                    "aircraft_type": "B788",
                }
            ],
            "events": [
                {
                    "event_id": "00d-future-kind:evt-001",
                    "kind": "AircraftUnavailable",
                    "event_time": "2026-12-15T07:50:00Z",
                    "received_at": "2026-12-15T07:52:00Z",
                    "source": "ops-sim",
                    "flight_id": "ET302:2026-12-15",
                    "payload": {"ready_at": datetime(2026, 12, 15, 9, 10, tzinfo=UTC)},
                }
            ],
            "bags": [],
            "expected_alerts": [],
        }
    )
    result = create_run_from_scenario(engine, scenario)
    assert result.loaded_events == 1

    with engine.connect() as conn:
        row = conn.execute(
            select(events_t).where(events_t.c.run_id == result.run_id),
        ).one()
    assert row.payload == {"ready_at": "2026-12-15T09:10:00Z"}
