"""Shared datetime normalization used by scenario and event payloads."""

from __future__ import annotations

from datetime import UTC, datetime


def to_utc(value: datetime) -> datetime:
    """Return ``value`` converted to UTC, guarding naive and out-of-range inputs.

    Rejects offset-naive datetimes so comparisons with offset-aware values
    cannot crash downstream, and translates ``astimezone`` overflow at the
    datetime range boundaries into a legible ``ValueError`` the HTTP layer
    can surface as 400.
    """
    if value.tzinfo is None:
        raise ValueError("datetime must include a UTC offset (e.g. '...Z' or '+00:00')")
    try:
        return value.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError(f"datetime out of range after UTC conversion: {exc}") from exc
