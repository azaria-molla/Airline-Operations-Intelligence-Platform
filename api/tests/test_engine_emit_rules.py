"""Engine emission rules — horizon lower bound and unrelated-event suppression.

Covers two Codex spec findings on top of the harness smoke:
- A flight whose scheduled_departure is in the past receives no alert.
- An event that does not change a flight's projected_departure does not
  replace an existing Alert Version on that flight.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import insert as sa_insert
from sqlalchemy import select
from sqlalchemy.engine import Engine

from aoi.core.runs import step_run
from aoi.core.tables import alert_versions as alert_versions_t
from aoi.core.tables import events as events_t
from aoi.core.tables import flights as flights_t
from aoi.core.tables import runs as runs_t
from aoi.flight_risk.engine import evaluate_run


def _seed_run(engine: Engine, run_id: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            sa_insert(runs_t).values(
                run_id=run_id,
                scenario_name="test",
                clock_start_utc=datetime(2026, 12, 15, 5, 0, tzinfo=UTC),
                created_at=datetime(2026, 12, 15, 5, 0, tzinfo=UTC),
                mtt_default_min=45,
                mtt_overrides=[],
            ),
        )


def test_past_schedule_flight_is_outside_forward_horizon(engine: Engine) -> None:
    run_id = "run_past_sched_000000000000000000000000000"
    _seed_run(engine, run_id)
    # Flight scheduled 20 minutes before the applied event's received_at;
    # even a projected delay of 30+ minutes must not emit a first alert.
    with engine.begin() as conn:
        conn.execute(
            sa_insert(flights_t).values(
                run_id=run_id,
                flight_id="ET302:2026-12-15",
                iata_flight_number="ET302",
                origin="ADD",
                destination="NBO",
                scheduled_departure=datetime(2026, 12, 15, 7, 30, tzinfo=UTC),
                scheduled_arrival=datetime(2026, 12, 15, 9, 35, tzinfo=UTC),
                tail="ET-AUP",
                aircraft_type="B788",
            ),
        )
        conn.execute(
            sa_insert(events_t).values(
                run_id=run_id,
                event_id="t:evt-001",
                kind="EstimatedArrivalRevised",
                event_time=datetime(2026, 12, 15, 7, 50, tzinfo=UTC),
                received_at=datetime(2026, 12, 15, 7, 50, tzinfo=UTC),
                source="test",
                flight_id="ET302:2026-12-15",
                payload={"estimated_arrival": "2026-12-15T10:00:00+00:00"},
            ),
        )

    step = step_run(engine, run_id)
    assert step.event_consumed == "t:evt-001"
    assert step.now_utc is not None
    result = evaluate_run(
        engine,
        run_id=run_id,
        triggering_event_id=step.event_consumed,
        now_utc=step.now_utc,
    )
    assert result.new_alerts == []
    assert result.updated_alerts == []


def test_unrelated_event_does_not_replace_existing_alert(engine: Engine) -> None:
    # Two rotations on different tails. Event 1 revises tail A's inbound
    # arrival and creates an alert on A's outbound. Event 2 revises tail
    # B's inbound arrival; A's projected_departure does not change, so the
    # existing alert on A's outbound must not be re-stamped.
    run_id = "run_unrelated_0000000000000000000000000000"
    _seed_run(engine, run_id)
    with engine.begin() as conn:
        conn.execute(
            sa_insert(flights_t),
            [
                # Tail A rotation
                {
                    "run_id": run_id,
                    "flight_id": "A1:2026-12-15",
                    "iata_flight_number": "A1",
                    "origin": "ADD",
                    "destination": "NBO",
                    "scheduled_departure": datetime(2026, 12, 15, 6, 30, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 8, 35, tzinfo=UTC),
                    "tail": "TAIL-A",
                    "aircraft_type": "B788",
                },
                {
                    "run_id": run_id,
                    "flight_id": "A2:2026-12-15",
                    "iata_flight_number": "A2",
                    "origin": "NBO",
                    "destination": "ADD",
                    "scheduled_departure": datetime(2026, 12, 15, 9, 40, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 11, 40, tzinfo=UTC),
                    "tail": "TAIL-A",
                    "aircraft_type": "B788",
                },
                # Tail B rotation (unrelated)
                {
                    "run_id": run_id,
                    "flight_id": "B1:2026-12-15",
                    "iata_flight_number": "B1",
                    "origin": "ADD",
                    "destination": "LOS",
                    "scheduled_departure": datetime(2026, 12, 15, 6, 0, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 10, 0, tzinfo=UTC),
                    "tail": "TAIL-B",
                    "aircraft_type": "B788",
                },
                {
                    "run_id": run_id,
                    "flight_id": "B2:2026-12-15",
                    "iata_flight_number": "B2",
                    "origin": "LOS",
                    "destination": "ADD",
                    "scheduled_departure": datetime(2026, 12, 15, 11, 30, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 15, 30, tzinfo=UTC),
                    "tail": "TAIL-B",
                    "aircraft_type": "B788",
                },
            ],
        )
        from aoi.core.tables import dependencies as dependencies_t

        conn.execute(
            sa_insert(dependencies_t),
            [
                {
                    "run_id": run_id,
                    "kind": "aircraft_rotation",
                    "from_flight_id": "A1:2026-12-15",
                    "to_flight_id": "A2:2026-12-15",
                },
                {
                    "run_id": run_id,
                    "kind": "aircraft_rotation",
                    "from_flight_id": "B1:2026-12-15",
                    "to_flight_id": "B2:2026-12-15",
                },
            ],
        )
        conn.execute(
            sa_insert(events_t),
            [
                {
                    "run_id": run_id,
                    "event_id": "u:evt-001",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": datetime(2026, 12, 15, 7, 55, tzinfo=UTC),
                    "received_at": datetime(2026, 12, 15, 7, 55, tzinfo=UTC),
                    "source": "test",
                    "flight_id": "A1:2026-12-15",
                    # Delays A2 by 30 minutes
                    "payload": {"estimated_arrival": "2026-12-15T09:20:00+00:00"},
                },
                {
                    "run_id": run_id,
                    "event_id": "u:evt-002",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": datetime(2026, 12, 15, 8, 5, tzinfo=UTC),
                    # Stale relative to event_time by >30min so would be "tentative"
                    "received_at": datetime(2026, 12, 15, 9, 0, tzinfo=UTC),
                    "source": "test",
                    "flight_id": "B1:2026-12-15",
                    "payload": {"estimated_arrival": "2026-12-15T10:30:00+00:00"},
                },
            ],
        )

    for _ in range(3):
        step_result = step_run(engine, run_id)
        if step_result.event_consumed is None:
            break
        evaluate_run(
            engine,
            run_id=run_id,
            triggering_event_id=step_result.event_consumed,
            now_utc=step_result.now_utc,  # type: ignore[arg-type]
        )

    with engine.connect() as conn:
        a2_versions = conn.execute(
            select(alert_versions_t)
            .where(
                alert_versions_t.c.run_id == run_id,
                alert_versions_t.c.alert_id == "alert-A2:2026-12-15",
            )
            .order_by(alert_versions_t.c.version),
        ).all()

    # One version only — the second, unrelated event did not re-stamp the
    # existing alert on A2 because its projected_departure was unchanged.
    assert [v.version for v in a2_versions] == [1]
    assert a2_versions[0].triggering_event_id == "u:evt-001"
    assert a2_versions[0].confidence == "firm"
