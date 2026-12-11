"""Scenario → database run creation, read-back, and single-step apply."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast

from pydantic_core import to_jsonable_python
from sqlalchemy import BigInteger, func, insert, select, update
from sqlalchemy import cast as sql_cast
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection, Engine

from aoi.core.dependencies import derive_rotation_edges
from aoi.core.events import UnknownEventKind, parse_payload
from aoi.core.events.estimated_arrival_revised import EstimatedArrivalRevisedPayload
from aoi.core.scenario import Scenario
from aoi.core.tables import alert_versions as alert_versions_t
from aoi.core.tables import alerts as alerts_t
from aoi.core.tables import dependencies as dependencies_t
from aoi.core.tables import events as events_t
from aoi.core.tables import flight_states as flight_states_t
from aoi.core.tables import flights as flights_t
from aoi.core.tables import runs as runs_t
from aoi.core.tables import state_snapshots as state_snapshots_t

RiskCategory = Literal["low", "medium", "high"]
Confidence = Literal["firm", "tentative"]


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
class AlertView:
    """A current Alert Version, flattened for API and UI consumption.

    Shared by the engine (``flight_risk.engine.EmittedAlert`` is an alias
    for this type) and the ``/runs/{id}/state`` and ``/runs/{id}/alerts``
    readers so one shape crosses every seam.
    """

    alert_id: str
    affected_flight_id: str
    version: int
    issued_at: datetime
    triggering_event_id: str
    projected_delay_min: int
    projected_departure: datetime
    risk_category: RiskCategory
    confidence: Confidence
    lead_time_min: int
    dependency_summary: str
    narrative: str


@dataclass(frozen=True)
class RunState:
    run_id: str
    scenario_name: str
    clock_start_utc: datetime
    flights: list[FlightRow]
    alerts: list[AlertView]


@dataclass(frozen=True)
class StepResult:
    """Outcome of applying the next unapplied event, if any.

    ``event_consumed`` is ``None`` when the queue is empty. ``now_utc``
    is the engine clock advanced to the applied event's ``received_at``
    (meaningful only when an event was consumed) so downstream alert
    evaluation does not have to re-read the event row.
    """

    event_consumed: str | None
    now_utc: datetime | None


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
                mtt_default_min=scenario.mtt_defaults.minutes,
                mtt_overrides=[o.model_dump(mode="json") for o in scenario.mtt_overrides],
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
        edges = derive_rotation_edges(scenario.flights)
        if edges:
            conn.execute(
                insert(dependencies_t),
                [
                    {
                        "run_id": run_id,
                        "kind": "aircraft_rotation",
                        "from_flight_id": e.from_flight_id,
                        "to_flight_id": e.to_flight_id,
                    }
                    for e in edges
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
                        "payload": _payload_for_persist(e.kind, e.payload),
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
        flights_view = _load_flights_view(conn, run_id)
        alerts_view = _load_current_alerts(conn, run_id)
    return RunState(
        run_id=run_row.run_id,
        scenario_name=run_row.scenario_name,
        clock_start_utc=run_row.clock_start_utc,
        flights=flights_view,
        alerts=alerts_view,
    )


def read_run_alerts(engine: Engine, run_id: str) -> list[AlertView] | None:
    """Return the current Alert Version per Alert for ``run_id``, sorted by Lead Time."""
    with engine.connect() as conn:
        exists = conn.execute(
            select(runs_t.c.run_id).where(runs_t.c.run_id == run_id)
        ).one_or_none()
        if exists is None:
            return None
        return _load_current_alerts(conn, run_id)


def step_run(engine: Engine, run_id: str) -> StepResult:
    """Apply the next unapplied event for ``run_id``.

    Events are consumed in ``received_at`` ascending order with
    ``event_id`` as a deterministic tie-breaker on equal timestamps.
    Writes the updated flight state and a full JSON snapshot of the run
    atomically; returns ``event_consumed=None`` if the queue is empty.
    """
    with engine.begin() as conn:
        return step_run_in_conn(conn, run_id)


def step_run_in_conn(conn: Connection, run_id: str) -> StepResult:
    """Variant of :func:`step_run` that reuses an existing transaction.

    Lets an outer caller apply the event and run alert evaluation in one
    atomic commit so a failed evaluation does not leave the event
    consumed with no alerts written for it.

    Serializes concurrent steps on the same run by taking a row-level
    lock on the run; two simultaneous POSTs would otherwise select the
    same pending event and the second commit would hit the snapshot
    primary key on ``(run_id, after_event_id)``.
    """
    run_row = conn.execute(
        select(runs_t).where(runs_t.c.run_id == run_id).with_for_update(),
    ).one_or_none()
    if run_row is None:
        raise UnknownRunError(f"unknown run_id {run_id}")

    # Tie-break on numeric event sequence, not text, so evt-1000 sorts
    # after evt-999 at the same received_at. Split on ":evt-" (the
    # scenario-name separator is excluded from scenario names, so the
    # suffix is unambiguous) and cast to BigInteger so sequences past
    # the 32-bit range still fit.
    event_seq = sql_cast(func.split_part(events_t.c.event_id, ":evt-", 2), BigInteger)
    event_row = conn.execute(
        select(events_t)
        .where(events_t.c.run_id == run_id, events_t.c.applied_at.is_(None))
        .order_by(events_t.c.received_at.asc(), event_seq.asc())
        .limit(1),
    ).one_or_none()
    if event_row is None:
        return StepResult(event_consumed=None, now_utc=None)

    # Engine clock advances to the applied event's received_at so the
    # resulting flight_state and snapshot reflect the event's own
    # time, not the wall clock of this process.
    now_utc = event_row.received_at
    applied_at = datetime.now(UTC)
    _apply_event(
        conn,
        run_id=run_id,
        event_id=event_row.event_id,
        kind=event_row.kind,
        flight_id=event_row.flight_id,
        payload=event_row.payload,
        now=now_utc,
    )

    conn.execute(
        update(events_t)
        .where(
            events_t.c.run_id == run_id,
            events_t.c.event_id == event_row.event_id,
        )
        .values(applied_at=applied_at),
    )

    flights_view = _load_flights_view(conn, run_id)
    conn.execute(
        insert(state_snapshots_t).values(
            run_id=run_id,
            after_event_id=event_row.event_id,
            state=_snapshot_from_flights(flights_view, now_utc=now_utc),
            created_at=applied_at,
        ),
    )

    return StepResult(event_consumed=event_row.event_id, now_utc=now_utc)


def _apply_event(
    conn: Connection,
    *,
    run_id: str,
    event_id: str,
    kind: str,
    flight_id: str | None,
    payload: dict[str, object],
    now: datetime,
) -> None:
    """Dispatch on ``kind`` and write to ``flight_states``.

    Raises :class:`UnknownEventKind` if the engine does not yet implement
    the kind so the HTTP layer can surface it uniformly.
    """
    if kind == "EstimatedArrivalRevised":
        if flight_id is None:
            raise ValueError(
                f"event {event_id}: EstimatedArrivalRevised requires flight_id",
            )
        typed = cast(
            EstimatedArrivalRevisedPayload,
            parse_payload(kind, payload),
        )
        _upsert_flight_state(
            conn,
            run_id=run_id,
            flight_id=flight_id,
            estimated_arrival=typed.estimated_arrival,
            updated_at=now,
        )
        return
    # Other kinds are declared in the scenario schema but not yet
    # implemented by the engine; T03 only applies EstimatedArrivalRevised.
    raise UnknownEventKind(f"engine does not yet apply event kind {kind!r}")


def _upsert_flight_state(
    conn: Connection,
    *,
    run_id: str,
    flight_id: str,
    estimated_arrival: datetime,
    updated_at: datetime,
) -> None:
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


def _load_flights_view(conn: Connection, run_id: str) -> list[FlightRow]:
    """Join ``flights`` with ``flight_states`` for one run, ordered."""
    flight_rows = conn.execute(
        select(flights_t)
        .where(flights_t.c.run_id == run_id)
        .order_by(flights_t.c.scheduled_departure, flights_t.c.flight_id),
    ).all()
    state_rows = conn.execute(
        select(flight_states_t).where(flight_states_t.c.run_id == run_id),
    ).all()
    est_by_flight = {r.flight_id: r.estimated_arrival for r in state_rows}
    return [
        FlightRow(
            flight_id=r.flight_id,
            iata_flight_number=r.iata_flight_number,
            origin=r.origin,
            destination=r.destination,
            scheduled_departure=r.scheduled_departure,
            scheduled_arrival=r.scheduled_arrival,
            tail=r.tail,
            aircraft_type=r.aircraft_type,
            estimated_arrival=est_by_flight.get(r.flight_id),
        )
        for r in flight_rows
    ]


def _load_current_alerts(conn: Connection, run_id: str) -> list[AlertView]:
    """Return the latest Alert Version per Alert, sorted by Lead Time ascending.

    "Current" is the version with the highest ``version`` number; T04 does
    not yet model clearing. Lead-time ascending puts the most urgent
    alerts first — least minutes between issue and the affected flight's
    scheduled departure.
    """
    rows = conn.execute(
        select(
            alerts_t.c.alert_id,
            alerts_t.c.affected_flight_id,
            alert_versions_t.c.version,
            alert_versions_t.c.issued_at,
            alert_versions_t.c.triggering_event_id,
            alert_versions_t.c.projected_delay_min,
            alert_versions_t.c.projected_departure,
            alert_versions_t.c.risk_category,
            alert_versions_t.c.confidence,
            alert_versions_t.c.lead_time_min,
            alert_versions_t.c.dependency_summary,
            alert_versions_t.c.narrative,
        )
        .select_from(
            alerts_t.join(
                alert_versions_t,
                (alerts_t.c.alert_id == alert_versions_t.c.alert_id)
                & (alerts_t.c.run_id == alert_versions_t.c.run_id),
            )
        )
        .where(alerts_t.c.run_id == run_id)
        .order_by(alerts_t.c.alert_id, alert_versions_t.c.version.desc()),
    ).all()
    latest_by_alert: dict[str, AlertView] = {}
    for r in rows:
        if r.alert_id in latest_by_alert:
            continue
        latest_by_alert[r.alert_id] = AlertView(
            alert_id=r.alert_id,
            affected_flight_id=r.affected_flight_id,
            version=r.version,
            issued_at=r.issued_at,
            triggering_event_id=r.triggering_event_id,
            projected_delay_min=r.projected_delay_min,
            projected_departure=r.projected_departure,
            risk_category=cast(RiskCategory, r.risk_category),
            confidence=cast(Confidence, r.confidence),
            lead_time_min=r.lead_time_min,
            dependency_summary=r.dependency_summary,
            narrative=r.narrative,
        )
    return sorted(
        latest_by_alert.values(),
        key=lambda a: (a.lead_time_min, a.affected_flight_id),
    )


def _payload_for_persist(kind: str, raw: dict[str, object]) -> dict[str, object]:
    """Normalize to the validated, JSON-safe payload before writing.

    Round-tripping through the kind's Pydantic model enforces the Core's
    UTC contract on persisted JSON (e.g. an offset-aware ISO string is
    stored with a zero offset, a datetime instance becomes an ISO string)
    so later readers never see a shape the schema would reject.
    """
    try:
        validated = parse_payload(kind, raw)
    except UnknownEventKind:
        # Future event kinds have no engine schema yet, but YAML can still
        # parse values like ``2026-12-15T09:10:00Z`` into Python datetime
        # objects that JSONB cannot serialize. Coerce to JSON-safe types.
        return cast(dict[str, object], to_jsonable_python(raw))
    return validated.model_dump(mode="json")


def _snapshot_from_flights(flights: list[FlightRow], *, now_utc: datetime) -> dict[str, object]:
    """Serialize a flights-view list as the JSON state snapshot."""
    return {
        "now_utc": now_utc.isoformat(),
        "flights": [
            {
                "flight_id": f.flight_id,
                "iata_flight_number": f.iata_flight_number,
                "origin": f.origin,
                "destination": f.destination,
                "scheduled_departure": f.scheduled_departure.isoformat(),
                "scheduled_arrival": f.scheduled_arrival.isoformat(),
                "tail": f.tail,
                "aircraft_type": f.aircraft_type,
                "estimated_arrival": (
                    f.estimated_arrival.isoformat() if f.estimated_arrival is not None else None
                ),
            }
            for f in flights
        ],
    }
