"""Pydantic validation rejects malformed scenarios.

One passing case anchors the happy path; the rest are focused failures
that cover each cross-field invariant and field-level constraint we
rely on later tickets to enforce.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from aoi.core.scenario import Scenario


def _minimal() -> dict[str, Any]:
    return {
        "name": "00-flights-only",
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
        "events": [],
        "bags": [],
        "expected_alerts": [],
    }


def test_minimal_scenario_parses() -> None:
    scenario = Scenario.model_validate(_minimal())
    assert scenario.name == "00-flights-only"
    assert scenario.clock.start_utc == datetime(2026, 12, 15, 5, 0, tzinfo=UTC)
    assert len(scenario.flights) == 1
    assert scenario.mtt_defaults.minutes == 40


def test_rejects_arrival_at_or_before_departure() -> None:
    doc = _minimal()
    doc["flights"][0]["scheduled_arrival"] = doc["flights"][0]["scheduled_departure"]
    with pytest.raises(ValidationError, match="scheduled_arrival must be after"):
        Scenario.model_validate(doc)


def test_rejects_origin_equals_destination() -> None:
    doc = _minimal()
    doc["flights"][0]["destination"] = doc["flights"][0]["origin"]
    with pytest.raises(ValidationError, match="origin must differ"):
        Scenario.model_validate(doc)


def test_rejects_duplicate_flight_ids() -> None:
    doc = _minimal()
    doc["flights"].append(dict(doc["flights"][0]))
    with pytest.raises(ValidationError, match="duplicate flight_id"):
        Scenario.model_validate(doc)


def test_rejects_unknown_top_level_key() -> None:
    doc = _minimal()
    doc["unexpected"] = True
    with pytest.raises(ValidationError, match="Extra inputs"):
        Scenario.model_validate(doc)


def test_rejects_empty_flight_list() -> None:
    doc = _minimal()
    doc["flights"] = []
    with pytest.raises(ValidationError):
        Scenario.model_validate(doc)


def test_rejects_malformed_airport_code() -> None:
    doc = _minimal()
    doc["flights"][0]["origin"] = "addis"
    with pytest.raises(ValidationError):
        Scenario.model_validate(doc)


def test_rejects_non_positive_mtt() -> None:
    doc = _minimal()
    doc["mtt_defaults"]["minutes"] = 0
    with pytest.raises(ValidationError):
        Scenario.model_validate(doc)


def test_rejects_event_referencing_unknown_flight() -> None:
    doc = _minimal()
    doc["events"].append(
        {
            "event_id": "00-flights-only:evt-001",
            "kind": "EstimatedArrivalRevised",
            "event_time": "2026-12-15T05:30:00Z",
            "received_at": "2026-12-15T05:30:10Z",
            "source": "test",
            "flight_id": "XX999:2026-12-15",
        }
    )
    with pytest.raises(ValidationError, match="unknown flight_id"):
        Scenario.model_validate(doc)


def test_rejects_expected_alert_for_unknown_flight() -> None:
    doc = _minimal()
    doc["expected_alerts"].append(
        {
            "affected_flight_id": "XX999:2026-12-15",
            "risk_category": "medium",
            "projected_delay_min": 20,
        }
    )
    with pytest.raises(ValidationError, match="unknown flight_id"):
        Scenario.model_validate(doc)
