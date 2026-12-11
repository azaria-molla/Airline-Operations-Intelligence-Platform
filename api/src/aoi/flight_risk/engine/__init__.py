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
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection, Engine

from aoi.core.mtt import MttTable
from aoi.core.runs import AlertView, Confidence, RiskCategory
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

# The engine's emitted-alert record IS the core Alert Version DTO. One
# shape crosses every seam — no engine-specific mirror.
EmittedAlert = AlertView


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
    prior_projections: dict[str, datetime] | None = None,
) -> EvaluationResult:
    """Re-evaluate alerts for ``run_id`` after an event application.

    Walks aircraft-rotation chains forward from inbound flights, computes
    projected departure per visited flight with MTT math, and writes a new
    Alert Version per flight whose ``projected_delay_min`` crossed or
    changed above the 15-minute threshold within the 6-hour Propagation
    Horizon.
    """
    with engine.begin() as conn:
        return evaluate_run_in_conn(
            conn,
            run_id=run_id,
            triggering_event_id=triggering_event_id,
            now_utc=now_utc,
            prior_projections=prior_projections,
        )


def compute_projections(conn: Connection, run_id: str) -> dict[str, datetime]:
    """Projected departure per flight using the committed state of ``run_id``.

    Call this before applying a step to capture a baseline: the returned
    mapping is the projection the engine would see if the next event were
    not applied. The step endpoint diffs this against the post-apply
    projection so an unrelated or no-op event cannot be stamped as the
    trigger of an alert whose projection it did not move.
    """
    run_row = conn.execute(
        select(runs_t).where(runs_t.c.run_id == run_id),
    ).one_or_none()
    if run_row is None:
        # Let the caller surface the unknown-run error via step_run_in_conn
        # which runs under the same transaction; baseline is irrelevant.
        return {}
    mtt = MttTable.from_overrides(
        default_min=run_row.mtt_default_min,
        overrides=run_row.mtt_overrides,
    )
    flights = _load_flights(conn, run_id)
    edges = _load_edges(conn, run_id)
    predecessor: dict[str, str] = {b: a for a, b in edges}
    projected = _walk_projected(flights, predecessor, mtt)
    return {fid: p.projected_departure for fid, p in projected.items()}


def evaluate_run_in_conn(
    conn: Connection,
    *,
    run_id: str,
    triggering_event_id: str,
    now_utc: datetime,
    prior_projections: dict[str, datetime] | None = None,
) -> EvaluationResult:
    """Variant of :func:`evaluate_run` that reuses an existing transaction.

    Lets callers apply the triggering event (via
    ``core.runs.step_run_in_conn``) and persist its alerts in one atomic
    commit, so a failed evaluation cannot leave the event consumed with
    no alerts written.
    """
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
    predecessor: dict[str, str] = {b: a for a, b in edges}
    projected = _walk_projected(flights, predecessor, mtt)
    confidence = _confidence_for(event_time=event_row.event_time, applied_at=now_utc)
    new, updated = _emit_alerts(
        conn,
        run_id=run_id,
        now_utc=now_utc,
        triggering_event_id=triggering_event_id,
        confidence=confidence,
        flights={f.flight_id: f for f in flights},
        predecessor=predecessor,
        projected=projected,
        prior_projections=prior_projections,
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
    predecessor: dict[str, str],
    mtt: MttTable,
) -> dict[str, _Projection]:
    """Compute projected departure/arrival per flight via topological walk.

    Aircraft rotations form chains (one inbound per outbound), so a
    straightforward in-order sweep over the chain starting from roots
    produces each flight's projection in one pass. Projections for
    flights without a known inbound default to the scheduled times (or
    the known ``estimated_arrival`` if any).
    """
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
    return projections


def _confidence_for(*, event_time: datetime, applied_at: datetime) -> Confidence:
    if applied_at - event_time > STALE_EVENT_THRESHOLD:
        return "tentative"
    return "firm"


def _risk_category(projected_delay_min: int) -> RiskCategory:
    if projected_delay_min >= 60:
        return "high"
    if projected_delay_min >= 30:
        return "medium"
    return "low"


def _dependency_summary(
    affected: _Flight,
    predecessor: dict[str, str],
) -> tuple[str, list[dict[str, str]]]:
    """Return a short human summary plus the structured dependency path."""
    path: list[dict[str, str]] = []
    cursor = affected.flight_id
    while cursor in predecessor:
        up = predecessor[cursor]
        path.append({"kind": "aircraft_rotation", "from": up, "to": cursor})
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
    confidence: Confidence,
    flights: dict[str, _Flight],
    predecessor: dict[str, str],
    projected: dict[str, _Projection],
    prior_projections: dict[str, datetime] | None,
) -> tuple[list[EmittedAlert], list[EmittedAlert]]:
    new: list[EmittedAlert] = []
    updated: list[EmittedAlert] = []
    horizon = now_utc + PROPAGATION_HORIZON
    # Load the current latest version per existing alert so we can
    # distinguish new Alerts from follow-up Alert Versions on the same
    # Alert. Glossary: "A new version is written whenever new Events
    # change the risk picture for the affected Flight" — so we only emit
    # a new Version when this event actually moved the flight's
    # projection. When the caller supplied ``prior_projections`` (the
    # pre-apply baseline captured by the step endpoint) we compare
    # step-over-step; else we fall back to the latest emitted version's
    # projected_departure so a bare ``evaluate_run`` still suppresses
    # repeat emissions from an unchanged risk picture.
    current = conn.execute(
        select(
            alerts_t.c.alert_id,
            alerts_t.c.affected_flight_id,
            alert_versions_t.c.version,
            alert_versions_t.c.projected_departure,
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
    latest_version: dict[str, int] = {}
    latest_projected: dict[str, datetime] = {}
    for r in current:
        prev_version = latest_version.get(r.affected_flight_id)
        if prev_version is None or r.version > prev_version:
            latest_version[r.affected_flight_id] = r.version
            latest_projected[r.affected_flight_id] = r.projected_departure

    # Flights in deterministic order so successive ties sort predictably.
    for fid in sorted(projected):
        f = flights[fid]
        p = projected[fid]
        # Propagation Horizon is a forward window from the replay clock:
        # skip flights already past their scheduled departure as well as
        # ones beyond the 6-hour upper bound, so a past-schedule flight
        # cannot receive a first alert with 0-minute lead time.
        if f.scheduled_departure < now_utc or f.scheduled_departure > horizon:
            continue
        delta = p.projected_departure - f.scheduled_departure
        projected_delay_min = int(delta.total_seconds() // 60)
        if projected_delay_min < ALERT_THRESHOLD_MIN:
            continue
        prev_version = latest_version.get(fid)
        # Suppress emission when this event did not change the risk
        # picture for this flight. The step endpoint passes a pre-apply
        # baseline so a first alert is only emitted when the event
        # itself moved the projection — otherwise an unrelated event
        # that happens to pull the flight into the forward horizon
        # would get stamped as the trigger with its own confidence.
        if prior_projections is not None:
            baseline = prior_projections.get(fid, f.scheduled_departure)
            if baseline == p.projected_departure:
                continue
        elif prev_version is not None and latest_projected.get(fid) == p.projected_departure:
            continue
        next_version = (prev_version + 1) if prev_version is not None else 1
        alert_id = f"alert-{fid}"
        lead_time_min = max(0, int((f.scheduled_departure - now_utc).total_seconds() // 60))
        summary, dep_path = _dependency_summary(f, predecessor)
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
        if prev_version is None:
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


__all__ = [
    "ALERT_THRESHOLD_MIN",
    "PROPAGATION_HORIZON",
    "STALE_EVENT_THRESHOLD",
    "EmittedAlert",
    "EvaluationResult",
    "compute_projections",
    "evaluate_run",
    "evaluate_run_in_conn",
]
