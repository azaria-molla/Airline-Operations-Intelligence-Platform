"""Payload validation for EstimatedArrivalRevised.

Direct unit coverage over ``parse_payload`` plus a scenario-level check
that a known-kind event with a malformed payload is rejected at
``Scenario.model_validate`` time (and therefore returns a 400 at
``/scenarios/load`` without the engine needing a runtime guard).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from aoi.core.events import EstimatedArrivalRevisedPayload, parse_payload
from aoi.core.events.estimated_arrival_revised import EventPayloadError
from aoi.core.scenario import Scenario


def test_parse_payload_normalizes_to_utc() -> None:
    model = parse_payload(
        "EstimatedArrivalRevised",
        {"estimated_arrival": "2026-12-15T10:10:00+01:00"},
    )
    assert isinstance(model, EstimatedArrivalRevisedPayload)
    assert model.estimated_arrival == datetime(2026, 12, 15, 9, 10, tzinfo=UTC)


def test_parse_payload_rejects_naive_datetime() -> None:
    with pytest.raises(EventPayloadError, match="UTC offset"):
        parse_payload("EstimatedArrivalRevised", {"estimated_arrival": "2026-12-15T10:10:00"})


def test_parse_payload_rejects_extra_field() -> None:
    with pytest.raises(EventPayloadError, match="Extra inputs"):
        parse_payload(
            "EstimatedArrivalRevised",
            {"estimated_arrival": "2026-12-15T10:10:00Z", "stray": 1},
        )


def test_parse_payload_unknown_kind() -> None:
    with pytest.raises(EventPayloadError, match="unknown event kind"):
        parse_payload("MadeUpKind", {})


def test_parse_payload_rejects_overflow_on_utc_conversion() -> None:
    # Share the scenario-side overflow guard: a far-boundary offset-aware
    # value such as 0001-01-01T00:00:00+01:00 must surface as a legible
    # 400, not a 500 from astimezone(UTC) raising OverflowError.
    with pytest.raises(EventPayloadError, match="out of range"):
        parse_payload(
            "EstimatedArrivalRevised",
            {"estimated_arrival": "0001-01-01T00:00:00+01:00"},
        )


def _minimal_scenario_doc() -> dict[str, Any]:
    return {
        "name": "00b-one-event",
        "clock": {"start_utc": "2026-12-15T05:00:00Z"},
        "mtt_defaults": {"minutes": 40},
        "mtt_overrides": [],
        "flights": [
            {
                "flight_id": "ET302:2026-12-15",
                "iata_flight_number": "ET302",
                "origin": "ADD",
                "destination": "NBO",
                "scheduled_departure": "2026-12-15T06:30:00Z",
                "scheduled_arrival": "2026-12-15T08:35:00Z",
                "tail": "ET-AUP",
                "aircraft_type": "B788",
            }
        ],
        "events": [
            {
                "event_id": "00b-one-event:evt-001",
                "kind": "EstimatedArrivalRevised",
                "event_time": "2026-12-15T07:50:00Z",
                "received_at": "2026-12-15T07:52:00Z",
                "source": "ops-sim",
                "flight_id": "ET302:2026-12-15",
                "payload": {"estimated_arrival": "2026-12-15T09:10:00Z"},
            }
        ],
        "bags": [],
        "expected_alerts": [],
    }


def test_scenario_accepts_valid_estimated_arrival_event() -> None:
    assert Scenario.model_validate(_minimal_scenario_doc()).events[0].kind == (
        "EstimatedArrivalRevised"
    )


def test_scenario_rejects_malformed_payload_for_known_kind() -> None:
    doc = _minimal_scenario_doc()
    doc["events"][0]["payload"] = {"wrong_field": 1}
    with pytest.raises(ValidationError, match="invalid payload for EstimatedArrivalRevised"):
        Scenario.model_validate(doc)
