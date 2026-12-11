"""Pydantic validation rejects malformed scenarios.

One passing case anchors the happy path; the rest are focused failures
that cover each cross-field invariant and field-level constraint we
rely on later tickets to enforce.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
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
            "payload": {"estimated_arrival": "2026-12-15T09:00:00Z"},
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


def test_rejects_expected_alert_for_unknown_event_reference() -> None:
    doc = _minimal()
    doc["expected_alerts"].append(
        {
            "affected_flight_id": "ET302:2026-12-15",
            "risk_category": "medium",
            "projected_delay_min": 20,
            "first_detected_after_event_id": "00-flights-only:evt-999",
        }
    )
    with pytest.raises(ValidationError, match="unknown event_id"):
        Scenario.model_validate(doc)


def test_rejects_naive_datetime() -> None:
    doc = _minimal()
    doc["flights"][0]["scheduled_departure"] = "2026-12-15T06:30:00"
    with pytest.raises(ValidationError, match="UTC offset"):
        Scenario.model_validate(doc)


def test_normalizes_non_utc_offset_to_utc() -> None:
    doc = _minimal()
    doc["flights"][0]["scheduled_departure"] = "2026-12-15T09:30:00+03:00"
    scenario = Scenario.model_validate(doc)
    dep = scenario.flights[0].scheduled_departure
    assert dep == datetime(2026, 12, 15, 6, 30, tzinfo=UTC)
    # Instant equality alone passes even if +03:00 survived. Assert the
    # tzinfo was normalized to zero UTC offset.
    assert dep.tzinfo is not None
    assert dep.utcoffset() == timedelta(0)


def test_rejects_malformed_flight_id() -> None:
    doc = _minimal()
    doc["flights"][0]["flight_id"] = "not a flight id"
    with pytest.raises(ValidationError):
        Scenario.model_validate(doc)


def test_rejects_flight_id_mismatched_against_identity() -> None:
    # Regex-well-formed but does not match iata_flight_number + UTC date.
    doc = _minimal()
    doc["flights"][0]["flight_id"] = "ZZ999:2026-12-15"
    with pytest.raises(ValidationError, match="derived identity"):
        Scenario.model_validate(doc)


def test_rejects_flight_id_with_impossible_date_component() -> None:
    doc = _minimal()
    doc["flights"][0]["flight_id"] = "ET302:2026-13-45"
    with pytest.raises(ValidationError, match="derived identity"):
        Scenario.model_validate(doc)


def test_rejects_event_id_outside_scenario_prefix() -> None:
    doc = _minimal()
    doc["events"].append(
        {
            "event_id": "mismatch:evt-001",
            "kind": "EstimatedArrivalRevised",
            "event_time": "2026-12-15T05:30:00Z",
            "received_at": "2026-12-15T05:30:10Z",
            "source": "test",
            "flight_id": "ET302:2026-12-15",
            "payload": {"estimated_arrival": "2026-12-15T09:00:00Z"},
        }
    )
    with pytest.raises(ValidationError, match="evt-NNN"):
        Scenario.model_validate(doc)


def test_rejects_event_id_with_wrong_sequence_shape() -> None:
    doc = _minimal()
    doc["events"].append(
        {
            "event_id": "00-flights-only:evt-1",
            "kind": "EstimatedArrivalRevised",
            "event_time": "2026-12-15T05:30:00Z",
            "received_at": "2026-12-15T05:30:10Z",
            "source": "test",
            "flight_id": "ET302:2026-12-15",
            "payload": {"estimated_arrival": "2026-12-15T09:00:00Z"},
        }
    )
    with pytest.raises(ValidationError, match="evt-NNN"):
        Scenario.model_validate(doc)


def test_accepts_event_id_with_four_digit_sequence() -> None:
    # :03d pads to a minimum of three digits; a 1000+ sequence is still valid.
    doc = _minimal()
    doc["events"].append(
        {
            "event_id": "00-flights-only:evt-1000",
            "kind": "EstimatedArrivalRevised",
            "event_time": "2026-12-15T05:30:00Z",
            "received_at": "2026-12-15T05:30:10Z",
            "source": "test",
            "flight_id": "ET302:2026-12-15",
            "payload": {"estimated_arrival": "2026-12-15T09:00:00Z"},
        }
    )
    Scenario.model_validate(doc)


def test_rejects_overpadded_event_sequence() -> None:
    # "evt-0001" and "evt-001" both canonicalize to sequence 1; only the :03d form is valid.
    doc = _minimal()
    doc["events"].append(
        {
            "event_id": "00-flights-only:evt-0001",
            "kind": "EstimatedArrivalRevised",
            "event_time": "2026-12-15T05:30:00Z",
            "received_at": "2026-12-15T05:30:10Z",
            "source": "test",
            "flight_id": "ET302:2026-12-15",
            "payload": {"estimated_arrival": "2026-12-15T09:00:00Z"},
        }
    )
    with pytest.raises(ValidationError, match="evt-NNN"):
        Scenario.model_validate(doc)


def test_rejects_estimated_arrival_revised_without_flight_id() -> None:
    # EstimatedArrivalRevised applies to a specific flight; a missing
    # flight_id has no legal target, so the engine would raise at step
    # time. Reject it at scenario-validation time instead.
    doc = _minimal()
    doc["events"].append(
        {
            "event_id": "00-flights-only:evt-001",
            "kind": "EstimatedArrivalRevised",
            "event_time": "2026-12-15T05:30:00Z",
            "received_at": "2026-12-15T05:30:10Z",
            "source": "test",
            "payload": {"estimated_arrival": "2026-12-15T09:00:00Z"},
        }
    )
    with pytest.raises(ValidationError, match="requires flight_id"):
        Scenario.model_validate(doc)


def test_rejects_overflow_on_utc_conversion() -> None:
    doc = _minimal()
    # min-year with a positive offset underflows during astimezone(UTC).
    doc["clock"]["start_utc"] = "0001-01-01T00:00:00+01:00"
    with pytest.raises(ValidationError, match="out of range"):
        Scenario.model_validate(doc)


def test_rejects_non_iana_display_timezone() -> None:
    doc = _minimal()
    doc["display_timezones"] = {"ADD": "Bogus/Zone"}
    with pytest.raises(ValidationError, match="IANA"):
        Scenario.model_validate(doc)


def test_accepts_etc_iana_display_timezone() -> None:
    doc = _minimal()
    doc["display_timezones"] = {"ADD": "Etc/GMT+5"}
    scenario = Scenario.model_validate(doc)
    assert scenario.display_timezones["ADD"] == "Etc/GMT+5"


def test_accepts_display_timezones_metadata() -> None:
    doc = _minimal()
    doc["display_timezones"] = {"ADD": "Africa/Addis_Ababa", "NBO": "Africa/Nairobi"}
    scenario = Scenario.model_validate(doc)
    assert scenario.display_timezones["ADD"] == "Africa/Addis_Ababa"
