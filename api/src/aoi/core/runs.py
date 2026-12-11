"""Scenario → database run creation, read-back, and single-step apply."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import insert, select, update
from sqlalchemy.engine import Connection, Engine

from aoi.core.events import parse_payload
from aoi.core.events.estimated_arrival_revised import EstimatedArrivalRevisedPayload
from aoi.core.scenario import Scenario
from aoi.core.tables import events as events_t
from aoi.core.tables import flight_states as flight_states_t
from aoi.core.tables import flights as flights_t
from aoi.core.tables import runs as runs_t
from aoi.core.tables import state_snapshots as state_snapshots_t


@dataclass(frozen=True)
class LoadResult:
    run_id: str
    loaded_flights: int
    loaded_events: int


@dataclass(frozen=True)
class FlightRow:
    flight_id: str
    iata_flight_number: str
    origin: str
    destination: str
    scheduled_departure: datetime
    scheduled_arrival: datetime
    tail: str
    aircraft_type: str
    estimated_arrival: datetime | None


@dataclass(frozen=True)
class RunState:
    run_id: str
    scenario_name: str
    clock_start_utc: datetime
    flights: list[FlightRow]


@dataclass(frozen=True)
class StepResult:
    """Outcome of applying the next unapplied event, if any."""

    event_consumed: str | None
    new_alerts: list[dict[str, object]]
    updated_alerts: list[dict[str, object]]


class UnknownRunError(LookupError):
    """Raised when a caller references a run_id that does not exist."""


def create_run_from_scenario(engine: Engine, scenario: Scenario) -> LoadResult:
    run_id = uuid.uuid4().hex
    with engine.begin() as conn:
        conn.execute(
            insert(runs_t).values(
                run_id=run_id,
                scenario_name=scenario.name,
                clock_start_utc=scenario.clock.start_utc,
                created_at=datetime.now(UTC),
            ),
        )
        if scenario.flights:
            conn.execute(
                insert(flights_t),
                [
                    {
                        "run_id": run_id,
                        "flight_id": f.flight_id,
                        "iata_flight_number": f.iata_flight_number,
                        "origin": f.origin,
                        "destination": f.destination,
                        "scheduled_departure": f.scheduled_departure,
                        "scheduled_arrival": f.scheduled_arrival,
                        "tail": f.tail,
                        "aircraft_type": f.aircraft_type,
                    }
                    for f in scenario.flights
                ],
            )
        if scenario.events:
            conn.execute(
                insert(events_t),
                [
                    {
                        "run_id": run_id,
                        "event_id": e.event_id,
                        "kind": e.kind,
                        "event_time": e.event_time,
                        "received_at": e.received_at,
                        "source": e.source,
                        "flight_id": e.flight_id,
                        "payload": e.payload,
                    }
                    for e in scenario.events
                ],
            )
    return LoadResult(
        run_id=run_id,
        loaded_flights=len(scenario.flights),
        loaded_events=len(scenario.events),
    )


def read_run_state(engine: Engine, run_id: str) -> RunState | None:
    with engine.connect() as conn:
        run_row = conn.execute(select(runs_t).where(runs_t.c.run_id == run_id)).one_or_none()
        if run_row is None:
            return None
        flight_rows = conn.execute(
            select(flights_t)
            .where(flights_t.c.run_id == run_id)
            .order_by(flights_t.c.scheduled_departure, flights_t.c.flight_id),
        ).all()
        state_rows = conn.execute(
            select(flight_states_t).where(flight_states_t.c.run_id == run_id),
        ).all()
    estimated_by_flight: dict[str, datetime | None] = {
        r.flight_id: r.estimated_arrival for r in state_rows
    }
    return RunState(
        run_id=run_row.run_id,
        scenario_name=run_row.scenario_name,
        clock_start_utc=run_row.clock_start_utc,
        flights=[
            FlightRow(
                flight_id=r.flight_id,
                iata_flight_number=r.iata_flight_number,
                origin=r.origin,
                destination=r.destination,
                scheduled_departure=r.scheduled_departure,
                scheduled_arrival=r.scheduled_arrival,
                tail=r.tail,
                aircraft_type=r.aircraft_type,
                estimated_arrival=estimated_by_flight.get(r.flight_id),
            )
            for r in flight_rows
        ],
    )


def step_run(engine: Engine, run_id: str) -> StepResult:
    """Apply the next unapplied event for ``run_id``.

    Events are consumed in strict ``received_at`` ascending order, with
    ``event_id`` as a deterministic tie-breaker. Writes the updated
    flight state and a full JSON snapshot of the run atomically; returns
    ``event_consumed=None`` if the queue is empty.
    """
    with engine.begin() as conn:
        run_row = conn.execute(select(runs_t).where(runs_t.c.run_id == run_id)).one_or_none()
        if run_row is None:
            raise UnknownRunError(f"unknown run_id {run_id}")

        # SELECT ... FOR UPDATE SKIP LOCKED is not needed at demo scale;
        # a plain SELECT under the enclosing transaction is enough and
        # keeps the code portable for future replay tools.
        event_row = conn.execute(
            select(events_t)
            .where(events_t.c.run_id == run_id, events_t.c.applied_at.is_(None))
            .order_by(events_t.c.received_at.asc(), events_t.c.event_id.asc())
            .limit(1),
        ).one_or_none()
        if event_row is None:
            return StepResult(event_consumed=None, new_alerts=[], updated_alerts=[])

        now = datetime.now(UTC)
        _apply_event(conn, run_id, event_row, now)

        conn.execute(
            update(events_t)
            .where(
                events_t.c.run_id == run_id,
                events_t.c.event_id == event_row.event_id,
            )
            .values(applied_at=now),
        )

        snapshot = _build_snapshot(conn, run_id)
        conn.execute(
            insert(state_snapshots_t).values(
                run_id=run_id,
                after_event_id=event_row.event_id,
                state=snapshot,
                created_at=now,
            ),
        )

    # Alerts arrive in a later ticket; the response shape is fixed now.
    return StepResult(
        event_consumed=event_row.event_id,
        new_alerts=[],
        updated_alerts=[],
    )


def _apply_event(
    conn: Connection,
    run_id: str,
    event_row: Any,
    now: datetime,
) -> None:
    """Dispatch on ``kind`` and write to ``flight_states``."""
    if event_row.kind == "EstimatedArrivalRevised":
        if event_row.flight_id is None:
            raise ValueError(
                f"event {event_row.event_id}: EstimatedArrivalRevised requires flight_id",
            )
        payload = cast(
            EstimatedArrivalRevisedPayload,
            parse_payload(event_row.kind, event_row.payload),
        )
        _upsert_flight_state(
            conn,
            run_id=run_id,
            flight_id=event_row.flight_id,
            estimated_arrival=payload.estimated_arrival,
            updated_at=now,
        )
        return
    # Other kinds are declared in the scenario schema but not yet
    # implemented by the engine; T03 only applies EstimatedArrivalRevised.
    raise NotImplementedError(f"engine does not yet apply event kind {event_row.kind!r}")


def _upsert_flight_state(
    conn: Connection,
    *,
    run_id: str,
    flight_id: str,
    estimated_arrival: datetime,
    updated_at: datetime,
) -> None:
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    stmt = pg_insert(flight_states_t).values(
        run_id=run_id,
        flight_id=flight_id,
        estimated_arrival=estimated_arrival,
        updated_at=updated_at,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="pk_flight_states",
        set_={
            "estimated_arrival": stmt.excluded.estimated_arrival,
            "updated_at": stmt.excluded.updated_at,
        },
    )
    conn.execute(stmt)


def _build_snapshot(conn: Connection, run_id: str) -> dict[str, object]:
    """Serialize the run's current flight list + estimated state as JSON."""
    flight_rows = conn.execute(
        select(flights_t)
        .where(flights_t.c.run_id == run_id)
        .order_by(flights_t.c.scheduled_departure, flights_t.c.flight_id),
    ).all()
    state_rows = conn.execute(
        select(flight_states_t).where(flight_states_t.c.run_id == run_id),
    ).all()
    est_by_flight = {r.flight_id: r.estimated_arrival for r in state_rows}
    return {
        "flights": [
            {
                "flight_id": r.flight_id,
                "iata_flight_number": r.iata_flight_number,
                "origin": r.origin,
                "destination": r.destination,
                "scheduled_departure": r.scheduled_departure.isoformat(),
                "scheduled_arrival": r.scheduled_arrival.isoformat(),
                "tail": r.tail,
                "aircraft_type": r.aircraft_type,
                "estimated_arrival": (
                    est_by_flight[r.flight_id].isoformat()
                    if est_by_flight.get(r.flight_id) is not None
                    else None
                ),
            }
            for r in flight_rows
        ],
    }
