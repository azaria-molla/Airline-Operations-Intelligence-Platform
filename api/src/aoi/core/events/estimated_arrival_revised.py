"""The ``EstimatedArrivalRevised`` event type.

A single operational update stating that a specific flight's estimated
arrival has been revised to a new UTC instant. The Engine applies it to
the flight's row in ``flight_states``; downstream alerting lands in
later tickets.
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator


class EventPayloadError(ValueError):
    """Raised when an event's raw payload fails schema validation."""


class UnknownEventKind(EventPayloadError):
    """Raised when ``kind`` has no registered payload schema.

    Separate subclass so callers can distinguish "kind the engine does
    not know yet" from "payload is malformed" without matching against
    exception message strings.
    """


class EstimatedArrivalRevisedPayload(BaseModel):
    """The one field this kind carries: the revised arrival instant."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    estimated_arrival: datetime

    @field_validator("estimated_arrival")
    @classmethod
    def _normalize(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("estimated_arrival must include a UTC offset")
        return v.astimezone(UTC)


# Registry so ``parse_payload`` can dispatch on ``kind`` without a long
# if/elif chain and later kinds slot in with one line each.
_PAYLOAD_TYPES: dict[str, type[BaseModel]] = {
    "EstimatedArrivalRevised": EstimatedArrivalRevisedPayload,
}


def parse_payload(kind: str, raw: dict[str, object]) -> BaseModel:
    """Validate ``raw`` against the payload schema for ``kind``.

    Raises :class:`EventPayloadError` with a legible message on either an
    unknown kind or a schema mismatch — the caller turns that into an
    HTTP 4xx without leaking Pydantic's internal shape.
    """
    model = _PAYLOAD_TYPES.get(kind)
    if model is None:
        raise UnknownEventKind(f"unknown event kind {kind!r}")
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        raise EventPayloadError(f"invalid payload for {kind}: {exc}") from exc
