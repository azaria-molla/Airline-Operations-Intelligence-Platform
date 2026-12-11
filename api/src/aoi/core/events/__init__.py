"""Event type definitions and payload validation.

Each event the Engine knows how to apply has a Pydantic payload model
here. :func:`parse_payload` validates a raw ``payload`` dict against the
schema for its ``kind`` and returns a typed object.
"""

from __future__ import annotations

from aoi.core.events.estimated_arrival_revised import (
    EstimatedArrivalRevisedPayload,
    parse_payload,
)

__all__ = ["EstimatedArrivalRevisedPayload", "parse_payload"]
