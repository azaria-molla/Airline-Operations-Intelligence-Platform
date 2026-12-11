"""Engine emission rules — horizon, change detection, and causal attribution.

Covers four Codex spec findings on top of the harness smoke:
- A flight whose scheduled_departure is in the past receives no alert.
- An event that does not change a flight's projected_departure does not
  replace an existing Alert Version on that flight.
- An unrelated event that happens to pull a flight into the forward
  horizon does not emit its first alert with that event as the trigger.
- A renewed delay after a brief recovery emits a fresh Alert Version
  even though the latest Version's projected_departure happens to match.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import insert as sa_insert
from sqlalchemy import select
from sqlalchemy.engine import Engine

from aoi.core.runs import step_run, step_run_in_conn
from aoi.core.tables import alert_versions as alert_versions_t
from aoi.core.tables import events as events_t
from aoi.core.tables import flights as flights_t
from aoi.core.tables import runs as runs_t
from aoi.flight_risk.engine import (
    compute_projections,
    evaluate_run,
    evaluate_run_in_conn,
)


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


def _step_and_evaluate(engine: Engine, run_id: str) -> None:
    """Drain one event through the step+evaluate flow with a baseline.

    Mirrors ``main.run_step``: capture pre-apply projections, apply the
    event, then evaluate under the same transaction so an Alert Version
    is only written when the event itself moved the flight's projection.
    """
    with engine.begin() as conn:
        prior = compute_projections(conn, run_id)
        step = step_run_in_conn(conn, run_id)
        if step.event_consumed is None or step.now_utc is None:
            return
        evaluate_run_in_conn(
            conn,
            run_id=run_id,
            triggering_event_id=step.event_consumed,
            now_utc=step.now_utc,
            prior_projections=prior,
        )


def test_unrelated_event_cannot_trigger_first_alert_from_horizon_entry(
    engine: Engine,
) -> None:
    # A1→A2 rotation whose first revision (E1) pushes A2's projection by
    # +35min but A2 is just outside the 6h forward horizon. A second,
    # unrelated event on tail B then advances the replay clock enough to
    # pull A2 into the horizon without changing A2's projection. The
    # engine must not emit a first alert attributed to E2.
    run_id = "run_first_attribution_00000000000000000000000"
    _seed_run(engine, run_id)
    with engine.begin() as conn:
        from aoi.core.tables import dependencies as dependencies_t

        conn.execute(
            sa_insert(flights_t),
            [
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
                    # 15:00Z is outside 6h from E1 (received 08:00Z → horizon 14:00Z)
                    # and inside 6h from E2 (received 09:30Z → horizon 15:30Z).
                    "scheduled_departure": datetime(2026, 12, 15, 15, 0, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 17, 0, tzinfo=UTC),
                    "tail": "TAIL-A",
                    "aircraft_type": "B788",
                },
                {
                    "run_id": run_id,
                    "flight_id": "B1:2026-12-15",
                    "iata_flight_number": "B1",
                    "origin": "ADD",
                    "destination": "LOS",
                    "scheduled_departure": datetime(2026, 12, 15, 10, 0, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 12, 0, tzinfo=UTC),
                    "tail": "TAIL-B",
                    "aircraft_type": "B788",
                },
            ],
        )
        conn.execute(
            sa_insert(dependencies_t).values(
                run_id=run_id,
                kind="aircraft_rotation",
                from_flight_id="A1:2026-12-15",
                to_flight_id="A2:2026-12-15",
            ),
        )
        conn.execute(
            sa_insert(events_t),
            [
                {
                    "run_id": run_id,
                    "event_id": "fa:evt-001",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": datetime(2026, 12, 15, 7, 55, tzinfo=UTC),
                    "received_at": datetime(2026, 12, 15, 8, 0, tzinfo=UTC),
                    "source": "test",
                    "flight_id": "A1:2026-12-15",
                    # A1 arrives 14:50Z → ready 15:35Z → A2 projected +35min.
                    "payload": {"estimated_arrival": "2026-12-15T14:50:00+00:00"},
                },
                {
                    "run_id": run_id,
                    "event_id": "fa:evt-002",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": datetime(2026, 12, 15, 8, 30, tzinfo=UTC),
                    # Stale by >30min — would stamp "tentative" if emitted.
                    "received_at": datetime(2026, 12, 15, 9, 30, tzinfo=UTC),
                    "source": "test",
                    "flight_id": "B1:2026-12-15",
                    "payload": {"estimated_arrival": "2026-12-15T12:30:00+00:00"},
                },
            ],
        )

    _step_and_evaluate(engine, run_id)  # E1
    _step_and_evaluate(engine, run_id)  # E2

    with engine.connect() as conn:
        a2_versions = conn.execute(
            select(alert_versions_t).where(
                alert_versions_t.c.run_id == run_id,
                alert_versions_t.c.alert_id == "alert-A2:2026-12-15",
            ),
        ).all()
    # No alert must be attributed to the unrelated, stale event.
    assert a2_versions == []


def test_renewed_delay_after_recovery_emits_fresh_version(engine: Engine) -> None:
    # +30, 0, +30 sequence on a single rotation. Without a pre-apply
    # baseline the third event's projection matches the first alert's
    # projection and would be swallowed; with the baseline, the recovery
    # step flips the projection back to on-time so the third event is
    # correctly seen as a new change and emits version 2.
    run_id = "run_renewed_delay_00000000000000000000000000"
    _seed_run(engine, run_id)
    with engine.begin() as conn:
        from aoi.core.tables import dependencies as dependencies_t

        conn.execute(
            sa_insert(flights_t),
            [
                {
                    "run_id": run_id,
                    "flight_id": "C1:2026-12-15",
                    "iata_flight_number": "C1",
                    "origin": "ADD",
                    "destination": "NBO",
                    "scheduled_departure": datetime(2026, 12, 15, 6, 30, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 8, 35, tzinfo=UTC),
                    "tail": "TAIL-C",
                    "aircraft_type": "B788",
                },
                {
                    "run_id": run_id,
                    "flight_id": "C2:2026-12-15",
                    "iata_flight_number": "C2",
                    "origin": "NBO",
                    "destination": "ADD",
                    "scheduled_departure": datetime(2026, 12, 15, 9, 40, tzinfo=UTC),
                    "scheduled_arrival": datetime(2026, 12, 15, 11, 40, tzinfo=UTC),
                    "tail": "TAIL-C",
                    "aircraft_type": "B788",
                },
            ],
        )
        conn.execute(
            sa_insert(dependencies_t).values(
                run_id=run_id,
                kind="aircraft_rotation",
                from_flight_id="C1:2026-12-15",
                to_flight_id="C2:2026-12-15",
            ),
        )
        conn.execute(
            sa_insert(events_t),
            [
                {
                    "run_id": run_id,
                    "event_id": "rd:evt-001",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": datetime(2026, 12, 15, 7, 50, tzinfo=UTC),
                    "received_at": datetime(2026, 12, 15, 7, 52, tzinfo=UTC),
                    "source": "test",
                    "flight_id": "C1:2026-12-15",
                    # +60min arrival → +60min ready (09:55) → C2 projected +15min
                    # on default 45m MTT (09:20 + delay). Use 9:35 arrival (+60)
                    # → ready 10:20 → C2 projected 10:20 → +40min.
                    "payload": {"estimated_arrival": "2026-12-15T09:35:00+00:00"},
                },
                {
                    "run_id": run_id,
                    "event_id": "rd:evt-002",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": datetime(2026, 12, 15, 8, 0, tzinfo=UTC),
                    "received_at": datetime(2026, 12, 15, 8, 2, tzinfo=UTC),
                    "source": "test",
                    # Recovery: C1 back on time → C2 projected on time, no alert.
                    "flight_id": "C1:2026-12-15",
                    "payload": {"estimated_arrival": "2026-12-15T08:35:00+00:00"},
                },
                {
                    "run_id": run_id,
                    "event_id": "rd:evt-003",
                    "kind": "EstimatedArrivalRevised",
                    "event_time": datetime(2026, 12, 15, 8, 10, tzinfo=UTC),
                    "received_at": datetime(2026, 12, 15, 8, 12, tzinfo=UTC),
                    "source": "test",
                    "flight_id": "C1:2026-12-15",
                    # Delay returns to the same arrival as E1.
                    "payload": {"estimated_arrival": "2026-12-15T09:35:00+00:00"},
                },
            ],
        )

    for _ in range(3):
        _step_and_evaluate(engine, run_id)

    with engine.connect() as conn:
        c2_versions = conn.execute(
            select(alert_versions_t)
            .where(
                alert_versions_t.c.run_id == run_id,
                alert_versions_t.c.alert_id == "alert-C2:2026-12-15",
            )
            .order_by(alert_versions_t.c.version),
        ).all()

    assert [v.version for v in c2_versions] == [1, 2]
    assert c2_versions[0].triggering_event_id == "rd:evt-001"
    assert c2_versions[1].triggering_event_id == "rd:evt-003"
