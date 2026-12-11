"""Dependency derivation for scenario runs.

Dependencies are the edges that let a disruption to one Flight propagate
to another. The MVP derives **Aircraft Rotation** edges from flights
sharing a ``tail``: within one tail, each flight's successor is the next
scheduled departure. The derived edges are persisted into the
``dependencies`` table at scenario load time so the engine can read them
without recomputing on every ``/step``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from typing import Protocol


@dataclass(frozen=True)
class RotationEdge:
    """One Aircraft Rotation edge: ``from_flight_id`` → ``to_flight_id``."""

    from_flight_id: str
    to_flight_id: str


class _FlightLike(Protocol):
    """Structural shape this module reads off a flight.

    Both ``aoi.core.scenario.Flight`` and a DB row from ``flights``
    satisfy this without inheriting anything from here.
    """

    @property
    def flight_id(self) -> str: ...
    @property
    def tail(self) -> str: ...
    @property
    def scheduled_departure(self) -> datetime: ...


@dataclass(frozen=True)
class _FlightRef:
    flight_id: str
    tail: str
    scheduled_departure: datetime


def derive_rotation_edges(flights: Iterable[_FlightLike]) -> Sequence[RotationEdge]:
    """Compute Aircraft Rotation edges from flights sharing a ``tail``.

    Within one tail, flights are sorted by ``scheduled_departure``
    ascending (``flight_id`` as the deterministic tie-breaker) and each
    consecutive pair becomes one edge.
    """
    by_tail: dict[str, list[_FlightRef]] = {}
    for f in flights:
        ref = _FlightRef(
            flight_id=f.flight_id,
            tail=f.tail,
            scheduled_departure=f.scheduled_departure,
        )
        by_tail.setdefault(ref.tail, []).append(ref)
    edges: list[RotationEdge] = []
    for legs in by_tail.values():
        legs.sort(key=lambda x: (x.scheduled_departure, x.flight_id))
        for a, b in pairwise(legs):
            edges.append(RotationEdge(from_flight_id=a.flight_id, to_flight_id=b.flight_id))
    edges.sort(key=lambda e: (e.from_flight_id, e.to_flight_id))
    return edges


__all__ = ["RotationEdge", "derive_rotation_edges"]
