"""Flight-Risk Engine: computes projected delays and emits Alert Versions.

The engine runs after every ``/step``: it reads the current flight state,
walks aircraft-rotation edges forward applying the ``max(Aircraft Ready
Time, scheduled_departure)`` rule, and when a flight's projected delay
meets the 15-minute threshold it writes a fresh Alert Version. All data
access goes through ``aoi.core`` tables; the module must not import from
``aoi.main``, ``aoi.db``, ``aoi.log`` or ``aoi.config`` (ADR 0002).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection, Engine

from aoi.core.mtt import MttTable
from aoi.core.tables import alert_versions as alert_versions_t
from aoi.core.tables import alerts as alerts_t
from aoi.core.tables import dependencies as dependencies_t
from aoi.core.tables import events as events_t
from aoi.core.tables import flight_states as flight_states_t
from aoi.core.tables import flights as flights_t
from aoi.core.tables import runs as runs_t

ALERT_THRESHOLD_MIN = 15
PROPAGATION_HORIZON = timedelta(hours=6)
STALE_EVENT_THRESHOLD = timedelta(minutes=30)


@dataclass(frozen=True)
class EmittedAlert:
    """The Alert Version a step produced, projected as plain JSON."""

    alert_id: str
    affected_flight_id: str
    version: int
    issued_at: datetime
    triggering_event_id: str
    projected_delay_min: int
    projected_departure: datetime
    risk_category: str
    confidence: str
    lead_time_min: int
    dependency_summary: str
    narrative: str

    def to_json(self) -> dict[str, object]:
        return {
            "alert_id": self.alert_id,
            "affected_flight_id": self.affected_flight_id,
            "version": self.version,
            "issued_at": self.issued_at.isoformat(),
            "triggering_event_id": self.triggering_event_id,
            "projected_delay_min": self.projected_delay_min,
            "projected_departure": self.projected_departure.isoformat(),
            "risk_category": self.risk_category,
            "confidence": self.confidence,
            "lead_time_min": self.lead_time_min,
            "dependency_summary": self.dependency_summary,
            "narrative": self.narrative,
        }


@dataclass(frozen=True)
class EvaluationResult:
    new_alerts: list[EmittedAlert]
    updated_alerts: list[EmittedAlert]


@dataclass(frozen=True)
class _Flight:
    flight_id: str
    iata_flight_number: str
    origin: str
    destination: str
    scheduled_departure: datetime
    scheduled_arrival: datetime
    tail: str
    aircraft_type: str
    estimated_arrival: datetime | None


def evaluate_run(
    engine: Engine,
    *,
    run_id: str,
    triggering_event_id: str,
    now_utc: datetime,
) -> EvaluationResult:
    """Re-evaluate alerts for ``run_id`` after an event application.

    Walks aircraft-rotation chains forward from inbound flights, computes
    projected departure per visited flight with MTT math, and writes a new
    Alert Version per flight whose ``projected_delay_min`` crossed or
    changed above the 15-minute threshold within the 6-hour Propagation
    Horizon.
    """
    with engine.begin() as conn:
        run_row = conn.execute(select(runs_t).where(runs_t.c.run_id == run_id)).one()
        mtt = MttTable.from_overrides(
            default_min=run_row.mtt_default_min,
            overrides=run_row.mtt_overrides,
        )
        flights = _load_flights(conn, run_id)
        edges = _load_edges(conn, run_id)
        event_row = conn.execute(
            select(events_t.c.event_time, events_t.c.received_at).where(
                events_t.c.run_id == run_id,
                events_t.c.event_id == triggering_event_id,
            ),
        ).one()
        projected = _walk_projected(flights, edges, mtt)
        confidence = _confidence_for(event_time=event_row.event_time, applied_at=now_utc)
        new, updated = _emit_alerts(
            conn,
            run_id=run_id,
            now_utc=now_utc,
            triggering_event_id=triggering_event_id,
            confidence=confidence,
            flights={f.flight_id: f for f in flights},
            edges=edges,
            projected=projected,
        )
    return EvaluationResult(new_alerts=new, updated_alerts=updated)


def _load_flights(conn: Connection, run_id: str) -> list[_Flight]:
    rows = conn.execute(
        select(flights_t).where(flights_t.c.run_id == run_id),
    ).all()
    state_rows = conn.execute(
        select(flight_states_t).where(flight_states_t.c.run_id == run_id),
    ).all()
    est = {r.flight_id: r.estimated_arrival for r in state_rows}
    return [
        _Flight(
            flight_id=r.flight_id,
            iata_flight_number=r.iata_flight_number,
            origin=r.origin,
            destination=r.destination,
            scheduled_departure=r.scheduled_departure,
            scheduled_arrival=r.scheduled_arrival,
            tail=r.tail,
            aircraft_type=r.aircraft_type,
            estimated_arrival=est.get(r.flight_id),
        )
        for r in rows
    ]


def _load_edges(conn: Connection, run_id: str) -> list[tuple[str, str]]:
    rows = conn.execute(
        select(dependencies_t.c.from_flight_id, dependencies_t.c.to_flight_id).where(
            dependencies_t.c.run_id == run_id,
            dependencies_t.c.kind == "aircraft_rotation",
        ),
    ).all()
    return [(r.from_flight_id, r.to_flight_id) for r in rows]


@dataclass(frozen=True)
class _Projection:
    projected_departure: datetime
    projected_arrival: datetime
    inbound: str | None  # the upstream rotation leg, if any


def _walk_projected(
    flights: list[_Flight],
    edges: list[tuple[str, str]],
    mtt: MttTable,
) -> dict[str, _Projection]:
    """Compute projected departure/arrival per flight via topological walk.

    Aircraft rotations form chains (one inbound per outbound), so a
    straightforward in-order sweep over the chain starting from roots
    produces each flight's projection in one pass. Projections for
    flights without a known inbound default to the scheduled times (or
    the known ``estimated_arrival`` if any).
    """
    successor: dict[str, str] = dict(edges)
    predecessor: dict[str, str] = {b: a for a, b in edges}
    by_id = {f.flight_id: f for f in flights}
    projections: dict[str, _Projection] = {}

    def project(flight_id: str) -> _Projection:
        if flight_id in projections:
            return projections[flight_id]
        f = by_id[flight_id]
        inbound = predecessor.get(flight_id)
        if inbound is None:
            projections[flight_id] = _Projection(
                projected_departure=f.scheduled_departure,
                projected_arrival=f.estimated_arrival or f.scheduled_arrival,
                inbound=None,
            )
            return projections[flight_id]
        up = project(inbound)
        ready = up.projected_arrival + timedelta(
            minutes=mtt.minutes_for(airport=f.origin, aircraft_type=f.aircraft_type),
        )
        projected_departure = max(ready, f.scheduled_departure)
        block = f.scheduled_arrival - f.scheduled_departure
        # If the flight has its own estimated_arrival event, honour it
        # instead of the derived projection — a direct observation always
        # wins over propagation math.
        projected_arrival = f.estimated_arrival or (projected_departure + block)
        projections[flight_id] = _Projection(
            projected_departure=projected_departure,
            projected_arrival=projected_arrival,
            inbound=inbound,
        )
        return projections[flight_id]

    for fid in by_id:
        project(fid)
    # Reference `successor` so the type-checker sees it used; order was
    # computed implicitly via recursion over predecessors.
    _ = successor
    return projections


def _confidence_for(*, event_time: datetime, applied_at: datetime) -> str:
    if applied_at - event_time > STALE_EVENT_THRESHOLD:
        return "tentative"
    return "firm"


def _risk_category(projected_delay_min: int) -> str:
    if projected_delay_min >= 60:
        return "high"
    if projected_delay_min >= 30:
        return "medium"
    return "low"


def _dependency_summary(
    affected: _Flight,
    flights: dict[str, _Flight],
    edges: list[tuple[str, str]],
) -> tuple[str, list[dict[str, str]]]:
    """Return a short human summary plus the structured dependency path."""
    predecessor = {b: a for a, b in edges}
    path: list[dict[str, str]] = []
    cursor = affected.flight_id
    while cursor in predecessor:
        up = predecessor[cursor]
        path.append(
            {
                "kind": "aircraft_rotation",
                "from": up,
                "to": cursor,
            },
        )
        cursor = up
    if not path:
        return ("direct observation", [])
    root = path[-1]["from"]
    summary = f"rotation {root} → {affected.flight_id} (tail {affected.tail})"
    return (summary, list(reversed(path)))


def _emit_alerts(
    conn: Connection,
    *,
    run_id: str,
    now_utc: datetime,
    triggering_event_id: str,
    confidence: str,
    flights: dict[str, _Flight],
    edges: list[tuple[str, str]],
    projected: dict[str, _Projection],
) -> tuple[list[EmittedAlert], list[EmittedAlert]]:
    new: list[EmittedAlert] = []
    updated: list[EmittedAlert] = []
    horizon = now_utc + PROPAGATION_HORIZON
    # Load the current latest version per existing alert for this run so
    # we can decide "new" vs "updated" and skip writes when nothing
    # material changed.
    current = conn.execute(
        select(
            alerts_t.c.alert_id,
            alerts_t.c.affected_flight_id,
            alert_versions_t.c.version,
            alert_versions_t.c.projected_delay_min,
        )
        .select_from(
            alerts_t.join(
                alert_versions_t,
                (alerts_t.c.alert_id == alert_versions_t.c.alert_id)
                & (alerts_t.c.run_id == alert_versions_t.c.run_id),
            )
        )
        .where(alerts_t.c.run_id == run_id),
    ).all()
    latest: dict[str, tuple[int, int]] = {}
    for r in current:
        prev = latest.get(r.affected_flight_id)
        if prev is None or r.version > prev[0]:
            latest[r.affected_flight_id] = (r.version, r.projected_delay_min)

    # Flights in deterministic order so successive ties sort predictably.
    for fid in sorted(projected):
        f = flights[fid]
        p = projected[fid]
        if f.scheduled_departure > horizon:
            continue
        delta = p.projected_departure - f.scheduled_departure
        projected_delay_min = int(delta.total_seconds() // 60)
        if projected_delay_min < ALERT_THRESHOLD_MIN:
            continue
        prev = latest.get(fid)
        if prev is not None and prev[1] == projected_delay_min:
            continue
        next_version = (prev[0] + 1) if prev is not None else 1
        alert_id = f"alert-{fid}"
        lead_time_min = max(0, int((f.scheduled_departure - now_utc).total_seconds() // 60))
        summary, dep_path = _dependency_summary(f, flights, edges)
        narrative = (
            f"{f.iata_flight_number} {f.origin}→{f.destination} projected to depart "
            f"{projected_delay_min}m late ({summary})."
        )
        emitted = EmittedAlert(
            alert_id=alert_id,
            affected_flight_id=fid,
            version=next_version,
            issued_at=now_utc,
            triggering_event_id=triggering_event_id,
            projected_delay_min=projected_delay_min,
            projected_departure=p.projected_departure,
            risk_category=_risk_category(projected_delay_min),
            confidence=confidence,
            lead_time_min=lead_time_min,
            dependency_summary=summary,
            narrative=narrative,
        )
        _persist_alert(
            conn,
            run_id=run_id,
            emitted=emitted,
            dependency_path=dep_path,
        )
        if prev is None:
            new.append(emitted)
        else:
            updated.append(emitted)
    return new, updated


def _persist_alert(
    conn: Connection,
    *,
    run_id: str,
    emitted: EmittedAlert,
    dependency_path: list[dict[str, str]],
) -> None:
    """Upsert the parent Alert and insert a fresh Alert Version row."""
    stmt = pg_insert(alerts_t).values(
        run_id=run_id,
        alert_id=emitted.alert_id,
        affected_flight_id=emitted.affected_flight_id,
    )
    stmt = stmt.on_conflict_do_nothing(constraint="pk_alerts")
    conn.execute(stmt)
    conn.execute(
        alert_versions_t.insert().values(
            run_id=run_id,
            alert_id=emitted.alert_id,
            version=emitted.version,
            issued_at=emitted.issued_at,
            triggering_event_id=emitted.triggering_event_id,
            projected_delay_min=emitted.projected_delay_min,
            projected_departure=emitted.projected_departure,
            risk_category=emitted.risk_category,
            confidence=emitted.confidence,
            lead_time_min=emitted.lead_time_min,
            dependency_summary=emitted.dependency_summary,
            narrative=emitted.narrative,
            dependency_path=dependency_path,
        ),
    )


# `UTC` is re-exported intentionally so callers that only import the
# engine for its clock constants don't need a second `datetime` import.
__all__ = [
    "ALERT_THRESHOLD_MIN",
    "PROPAGATION_HORIZON",
    "STALE_EVENT_THRESHOLD",
    "UTC",
    "EmittedAlert",
    "EvaluationResult",
    "evaluate_run",
]
