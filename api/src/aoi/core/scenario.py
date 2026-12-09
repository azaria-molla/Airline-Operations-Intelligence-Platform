"""Pydantic models for the scenario YAML schema.

This is the full schema the engine will eventually consume. T02 only
loads the ``flights`` section into Postgres, but the models must cover
every top-level section (clock, mtt_defaults, mtt_overrides, flights,
events, bags, expected_alerts) so that scenarios authored today still
validate when later tickets wire up events, bags and expected alerts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

IataAirport = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
AircraftType = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{3,5}$")]
FlightNumber = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{2,3}[0-9]{1,4}$")]
EventId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_\-]+:[A-Za-z0-9_\-:]+$")]
ScenarioName = Annotated[str, StringConstraints(pattern=r"^[0-9]{2}[a-z]?-[a-z0-9\-]+$")]
MinutesPositive = Annotated[int, Field(gt=0, le=600)]
MinutesSmallSigned = Annotated[int, Field(ge=-120, le=600)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Clock(_Strict):
    start_utc: datetime


class MttDefaults(_Strict):
    minutes: MinutesPositive


class MttOverride(_Strict):
    airport: IataAirport
    aircraft_type: AircraftType
    minutes: MinutesPositive


class Flight(_Strict):
    flight_id: str
    iata_flight_number: FlightNumber
    origin: IataAirport
    destination: IataAirport
    scheduled_departure: datetime
    scheduled_arrival: datetime
    tail: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9\-]{3,10}$")]
    aircraft_type: AircraftType

    @model_validator(mode="after")
    def _arrival_after_departure(self) -> Flight:
        if self.scheduled_arrival <= self.scheduled_departure:
            raise ValueError(
                f"flight {self.flight_id}: scheduled_arrival must be after scheduled_departure",
            )
        if self.origin == self.destination:
            raise ValueError(f"flight {self.flight_id}: origin must differ from destination")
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

    @model_validator(mode="after")
    def _received_not_before_recorded(self) -> Event:
        # received_at may be earlier than event_time (out-of-order feed), but the
        # inverse ordering constraint lives in the per-kind payload validators.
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
    flights: list[Flight] = Field(min_length=1)
    events: list[Event] = Field(default_factory=list)
    bags: list[Bag] = Field(default_factory=list)
    expected_alerts: list[ExpectedAlert] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_identifiers(self) -> Scenario:
        flight_ids = [f.flight_id for f in self.flights]
        if len(set(flight_ids)) != len(flight_ids):
            raise ValueError("duplicate flight_id in flights")
        event_ids = [e.event_id for e in self.events]
        if len(set(event_ids)) != len(event_ids):
            raise ValueError("duplicate event_id in events")
        known = set(flight_ids)
        for event in self.events:
            if event.flight_id is not None and event.flight_id not in known:
                raise ValueError(
                    f"event {event.event_id} references unknown flight_id {event.flight_id}",
                )
        for bag in self.bags:
            for side in (bag.inbound_flight_id, bag.outbound_flight_id):
                if side not in known:
                    raise ValueError(f"bag {bag.bag_id} references unknown flight_id {side}")
        for exp in self.expected_alerts:
            if exp.affected_flight_id not in known:
                raise ValueError(
                    f"expected_alert references unknown flight_id {exp.affected_flight_id}",
                )
        return self
