"""Focused tests for the MTT lookup rule.

MTT precedence: a ``(airport, aircraft_type)`` override wins over the
global default. These tests pin both tiers so future refactors cannot
silently invert the order or drop the fallback.
"""

from __future__ import annotations

from aoi.core.mtt import MttTable


def test_override_wins_over_default() -> None:
    table = MttTable.from_overrides(
        default_min=45,
        overrides=[
            {"airport": "NBO", "aircraft_type": "B788", "minutes": 60},
        ],
    )
    assert table.minutes_for(airport="NBO", aircraft_type="B788") == 60


def test_default_applies_when_no_override_matches() -> None:
    table = MttTable.from_overrides(
        default_min=45,
        overrides=[
            {"airport": "NBO", "aircraft_type": "B788", "minutes": 60},
        ],
    )
    # Different aircraft at the same airport → default.
    assert table.minutes_for(airport="NBO", aircraft_type="A320") == 45
    # Same aircraft at a different airport → default.
    assert table.minutes_for(airport="ADD", aircraft_type="B788") == 45


def test_empty_overrides_is_default_everywhere() -> None:
    table = MttTable.from_overrides(default_min=40, overrides=[])
    assert table.minutes_for(airport="NBO", aircraft_type="B788") == 40
    assert table.minutes_for(airport="LHR", aircraft_type="A350") == 40


def test_duplicate_override_pair_last_wins() -> None:
    # Pydantic does not reject duplicate pairs at the scenario boundary,
    # so the lookup must choose a single value deterministically.
    table = MttTable.from_overrides(
        default_min=45,
        overrides=[
            {"airport": "NBO", "aircraft_type": "B788", "minutes": 55},
            {"airport": "NBO", "aircraft_type": "B788", "minutes": 70},
        ],
    )
    assert table.minutes_for(airport="NBO", aircraft_type="B788") == 70
