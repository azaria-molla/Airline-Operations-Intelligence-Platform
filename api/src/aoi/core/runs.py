"""Scenario → database run creation and read-back."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import insert, select
from sqlalchemy.engine import Engine

from aoi.core.scenario import Scenario
from aoi.core.tables import flights as flights_t
from aoi.core.tables import runs as runs_t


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


@dataclass(frozen=True)
class RunState:
    run_id: str
    scenario_name: str
    clock_start_utc: datetime
    flights: list[FlightRow]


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
    # Events land in T03; report 0 to keep the response shape stable.
    return LoadResult(run_id=run_id, loaded_flights=len(scenario.flights), loaded_events=0)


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
            )
            for r in flight_rows
        ],
    )
