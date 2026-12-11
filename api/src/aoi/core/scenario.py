"""Pydantic models for the scenario YAML schema.

This is the full schema the engine will eventually consume. T02 only
loads the ``flights`` section into Postgres, but the models must cover
every top-level section (clock, mtt_defaults, mtt_overrides, flights,
events, bags, expected_alerts) so that scenarios authored today still
validate when later tickets wire up events, bags and expected alerts.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

IataAirport = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
AircraftType = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{3,5}$")]
FlightNumber = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{2,3}[0-9]{1,4}$")]
# Parent spec: flight_id = f"{iata_flight_number}:{scheduled_departure_date_utc}".
# Length cap matches the flights.flight_id Postgres column (String(40)).
FlightId = Annotated[
    str,
    StringConstraints(pattern=r"^[A-Z0-9]{2,3}[0-9]{1,4}:\d{4}-\d{2}-\d{2}$", max_length=40),
]
EventId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_\-]+:[A-Za-z0-9_\-:]+$")]
# Length cap matches the runs.scenario_name Postgres column (String(80)).
ScenarioName = Annotated[
    str, StringConstraints(pattern=r"^[0-9]{2}[a-z]?-[a-z0-9\-]+$", max_length=80)
]
MinutesPositive = Annotated[int, Field(gt=0, le=600)]
MinutesSmallSigned = Annotated[int, Field(ge=-120, le=600)]


def _validate_iana_tz(value: str) -> str:
    # Validate by lookup: the tzdata set of real zones, not a regex guess.
    # Covers "Etc/GMT+5" (real) and rejects "Bogus/Zone" (not a zone).
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"not an IANA time zone: {value!r}") from exc
    return value


IanaTimezone = Annotated[str, AfterValidator(_validate_iana_tz)]


def _to_utc(value: datetime) -> datetime:
    # All internal times UTC (parent spec). Reject naive datetimes so an
    # offset-naive value cannot be compared against an offset-aware one at
    # validation time and crash with TypeError. Guard astimezone against
    # OverflowError so a far-boundary offset-aware value such as
    # "0001-01-01T00:00:00+01:00" surfaces as a legible 400, not a 500.
    if value.tzinfo is None:
        raise ValueError("datetime must include a UTC offset (e.g. '...Z' or '+00:00')")
    try:
        return value.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError(f"datetime out of range after UTC conversion: {exc}") from exc


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Clock(_Strict):
    start_utc: datetime

    @field_validator("start_utc")
    @classmethod
    def _normalize(cls, v: datetime) -> datetime:
        return _to_utc(v)


class MttDefaults(_Strict):
    minutes: MinutesPositive


class MttOverride(_Strict):
    airport: IataAirport
    aircraft_type: AircraftType
    minutes: MinutesPositive


class Flight(_Strict):
    flight_id: FlightId
    iata_flight_number: FlightNumber
    origin: IataAirport
    destination: IataAirport
    scheduled_departure: datetime
    scheduled_arrival: datetime
    tail: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9\-]{3,10}$")]
    aircraft_type: AircraftType

    @field_validator("scheduled_departure", "scheduled_arrival")
    @classmethod
    def _normalize_times(cls, v: datetime) -> datetime:
        return _to_utc(v)

    @model_validator(mode="after")
    def _validate_flight_invariants(self) -> Flight:
        if self.scheduled_arrival <= self.scheduled_departure:
            raise ValueError(
                f"flight {self.flight_id}: scheduled_arrival must be after scheduled_departure",
            )
        if self.origin == self.destination:
            raise ValueError(f"flight {self.flight_id}: origin must differ from destination")
        # Parent spec: flight_id is derived, not free-form. Reject a row whose
        # authored id does not match "{iata_flight_number}:{UTC departure date}".
        expected = f"{self.iata_flight_number}:{self.scheduled_departure.date().isoformat()}"
        if self.flight_id != expected:
            raise ValueError(
                f"flight_id {self.flight_id!r} does not match derived identity {expected!r}",
            )
        return self


EventKind = Literal[
    "FlightScheduled",
    "EstimatedArrivalRevised",
    "EstimatedDepartureRevised",
    "AircraftUnavailable",
    "CrewReadinessChanged",
]


class Event(_Strict):
    event_id: EventId
    kind: EventKind
    event_time: datetime
    received_at: datetime
    source: str = Field(min_length=1, max_length=40)
    flight_id: str | None = None
    payload: dict[str, object] = Field(default_factory=dict)

    @field_validator("event_time", "received_at")
    @classmethod
    def _normalize_times(cls, v: datetime) -> datetime:
        return _to_utc(v)

    @model_validator(mode="after")
    def _validate_payload_against_kind(self) -> Event:
        # Validate the payload against its kind's schema when the kind is
        # known to the engine. Kinds not yet implemented are accepted
        # as-is so a scenario can carry them ahead of engine support.
        # Deferred import keeps core.scenario free of engine runtime
        # dependencies at module load time.
        from aoi.core.events import parse_payload
        from aoi.core.events.estimated_arrival_revised import EventPayloadError

        try:
            parse_payload(self.kind, self.payload)
        except EventPayloadError as exc:
            # Unknown kinds surface as EventPayloadError too; swallow only
            # the "unknown event kind" case so the scenario still loads.
            if str(exc).startswith("unknown event kind"):
                return self
            raise ValueError(str(exc)) from exc
        return self


class Bag(_Strict):
    bag_id: str = Field(min_length=1, max_length=40)
    inbound_flight_id: str
    outbound_flight_id: str
    mct_minutes: MinutesPositive


RiskCategory = Literal["high", "medium", "low"]
AlertConfidence = Literal["firm", "tentative"]


class ExpectedAlert(_Strict):
    affected_flight_id: str
    risk_category: RiskCategory
    confidence: AlertConfidence = "firm"
    projected_delay_min: MinutesSmallSigned
    first_detected_after_event_id: EventId | None = None


class Scenario(_Strict):
    name: ScenarioName
    clock: Clock
    mtt_defaults: MttDefaults
    mtt_overrides: list[MttOverride] = Field(default_factory=list)
    # Parent spec §Time handling: scenarios declare optional display timezones
    # per airport. Accepting the key here keeps strict-mode validation from
    # rejecting scenarios that supply it even though T02 does not consume it.
    display_timezones: dict[IataAirport, IanaTimezone] = Field(default_factory=dict)
    flights: list[Flight] = Field(min_length=1)
    events: list[Event] = Field(default_factory=list)
    bags: list[Bag] = Field(default_factory=list)
    expected_alerts: list[ExpectedAlert] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_identifiers(self) -> Scenario:
        flight_ids = [f.flight_id for f in self.flights]
        if len(set(flight_ids)) != len(flight_ids):
            raise ValueError("duplicate flight_id in flights")
        # Parent spec: scenario-authored events use "{scenario_name}:evt-{seq:03d}".
        # :03d pads to a minimum of three digits (001..999); 1000+ is unpadded.
        # Reject overpadded forms (e.g. "evt-0001") so each sequence has one ID.
        event_id_re = re.compile(rf"^{re.escape(self.name)}:evt-(0\d{{2}}|[1-9]\d{{2,}})$")
        for event in self.events:
            if not event_id_re.match(event.event_id):
                raise ValueError(
                    f"event_id {event.event_id!r} does not match "
                    f"'{self.name}:evt-NNN' (at least three-digit sequence)",
                )
        event_ids = [e.event_id for e in self.events]
        if len(set(event_ids)) != len(event_ids):
            raise ValueError("duplicate event_id in events")
        known_flights = set(flight_ids)
        known_events = set(event_ids)
        for event in self.events:
            if event.flight_id is not None and event.flight_id not in known_flights:
                raise ValueError(
                    f"event {event.event_id} references unknown flight_id {event.flight_id}",
                )
        for bag in self.bags:
            for side in (bag.inbound_flight_id, bag.outbound_flight_id):
                if side not in known_flights:
                    raise ValueError(f"bag {bag.bag_id} references unknown flight_id {side}")
        for exp in self.expected_alerts:
            if exp.affected_flight_id not in known_flights:
                raise ValueError(
                    f"expected_alert references unknown flight_id {exp.affected_flight_id}",
                )
            if (
                exp.first_detected_after_event_id is not None
                and exp.first_detected_after_event_id not in known_events
            ):
                raise ValueError(
                    f"expected_alert references unknown event_id "
                    f"{exp.first_detected_after_event_id}",
                )
        return self
