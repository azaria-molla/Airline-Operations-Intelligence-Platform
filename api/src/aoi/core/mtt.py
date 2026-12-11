"""Minimum Turnaround Time (MTT) lookup.

MTT is declared per-scenario as a global default plus optional
``(airport, aircraft_type)`` overrides. This module encapsulates the
lookup rule — override first, then default — so callers never reimplement
the precedence inline and a future third tier (per-tail, per-carrier)
slots in here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class MttTable:
    """A scenario's full MTT configuration.

    ``default_min`` is the global minimum turnaround time in minutes;
    ``overrides`` maps ``(airport, aircraft_type)`` to a specific minute
    value that supersedes the default for that pair.
    """

    default_min: int
    overrides: Mapping[tuple[str, str], int]

    @classmethod
    def from_overrides(
        cls,
        default_min: int,
        overrides: Iterable[Mapping[str, object]],
    ) -> MttTable:
        """Build an :class:`MttTable` from the scenario's override list.

        Each override item carries ``airport``, ``aircraft_type`` and
        ``minutes``; later entries win on duplicate pairs so a scenario
        file is not rejected for restating a pair.
        """
        table: dict[tuple[str, str], int] = {}
        for o in overrides:
            airport = str(o["airport"])
            aircraft_type = str(o["aircraft_type"])
            minutes_raw = o["minutes"]
            if not isinstance(minutes_raw, int):
                raise TypeError(
                    f"mtt override minutes must be int, got {type(minutes_raw).__name__}"
                )
            table[(airport, aircraft_type)] = minutes_raw
        return cls(default_min=default_min, overrides=table)

    def minutes_for(self, *, airport: str, aircraft_type: str) -> int:
        """Return the MTT minutes for ``(airport, aircraft_type)``.

        The override lookup fires first; its absence falls back to the
        global default. Both tiers return a positive minute value.
        """
        hit = self.overrides.get((airport, aircraft_type))
        if hit is not None:
            return hit
        return self.default_min


__all__ = ["MttTable"]
