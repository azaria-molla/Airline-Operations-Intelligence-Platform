"""Aircraft Rotation derivation from flights sharing a tail."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from aoi.core.dependencies import derive_rotation_edges


@dataclass(frozen=True)
class _F:
    flight_id: str
    tail: str
    scheduled_departure: datetime


def _f(flight_id: str, tail: str, h: int, m: int = 0) -> _F:
    return _F(
        flight_id=flight_id,
        tail=tail,
        scheduled_departure=datetime(2026, 12, 15, h, m, tzinfo=UTC),
    )


def test_single_tail_three_legs_chains_in_departure_order() -> None:
    # Authored out of order on purpose; the derivation must sort by departure.
    flights = [
        _f("A3:2026-12-15", "N1", 12, 0),
        _f("A1:2026-12-15", "N1", 6, 30),
        _f("A2:2026-12-15", "N1", 9, 40),
    ]
    edges = derive_rotation_edges(flights)
    assert [(e.from_flight_id, e.to_flight_id) for e in edges] == [
        ("A1:2026-12-15", "A2:2026-12-15"),
        ("A2:2026-12-15", "A3:2026-12-15"),
    ]


def test_separate_tails_do_not_cross() -> None:
    flights = [
        _f("A1:2026-12-15", "N1", 6),
        _f("B1:2026-12-15", "N2", 7),
        _f("A2:2026-12-15", "N1", 10),
        _f("B2:2026-12-15", "N2", 11),
    ]
    edges = {(e.from_flight_id, e.to_flight_id) for e in derive_rotation_edges(flights)}
    assert edges == {
        ("A1:2026-12-15", "A2:2026-12-15"),
        ("B1:2026-12-15", "B2:2026-12-15"),
    }


def test_single_leg_has_no_edge() -> None:
    assert derive_rotation_edges([_f("A1:2026-12-15", "N1", 6)]) == []
