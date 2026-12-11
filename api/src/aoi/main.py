from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from aoi import __version__
from aoi.config import settings
from aoi.core.events import UnknownEventKind
from aoi.core.runs import (
    AlertView,
    UnknownRunError,
    create_run_from_scenario,
    read_run_alerts,
    read_run_state,
    step_run,
)
from aoi.core.scenario_store import (
    ScenarioInvalidError,
    ScenarioNotFoundError,
    load_scenario,
)
from aoi.db import get_engine, ping
from aoi.flight_risk.engine import EmittedAlert, evaluate_run
from aoi.log import configure_logging, get_logger


class Health(BaseModel):
    status: str
    version: str


class Greeting(BaseModel):
    message: str


class LoadScenarioRequest(BaseModel):
    scenario_name: str


class LoadScenarioResponse(BaseModel):
    run_id: str
    loaded_flights: int
    loaded_events: int


class FlightView(BaseModel):
    flight_id: str
    iata_flight_number: str
    origin: str
    destination: str
    scheduled_departure: datetime
    scheduled_arrival: datetime
    tail: str
    aircraft_type: str
    estimated_arrival: datetime | None = None


class AlertVersionView(BaseModel):
    alert_id: str
    affected_flight_id: str
    version: int
    issued_at: datetime
    triggering_event_id: str
    projected_delay_min: int
    projected_departure: datetime
    risk_category: str
    confidence: str
    lead_time_min: int
    dependency_summary: str
    narrative: str


class RunStateResponse(BaseModel):
    run_id: str
    scenario_name: str
    clock_start_utc: datetime
    flights: list[FlightView]
    alerts: list[AlertVersionView] = []


class StepResponse(BaseModel):
    event_consumed: str | None
    new_alerts: list[AlertVersionView] = []
    updated_alerts: list[AlertVersionView] = []


class AlertsResponse(BaseModel):
    run_id: str
    alerts: list[AlertVersionView]


def _alert_view_from_db(a: AlertView) -> AlertVersionView:
    return AlertVersionView(
        alert_id=a.alert_id,
        affected_flight_id=a.affected_flight_id,
        version=a.version,
        issued_at=a.issued_at,
        triggering_event_id=a.triggering_event_id,
        projected_delay_min=a.projected_delay_min,
        projected_departure=a.projected_departure,
        risk_category=a.risk_category,
        confidence=a.confidence,
        lead_time_min=a.lead_time_min,
        dependency_summary=a.dependency_summary,
        narrative=a.narrative,
    )


def _alert_view_from_engine(a: EmittedAlert) -> AlertVersionView:
    return AlertVersionView(
        alert_id=a.alert_id,
        affected_flight_id=a.affected_flight_id,
        version=a.version,
        issued_at=a.issued_at,
        triggering_event_id=a.triggering_event_id,
        projected_delay_min=a.projected_delay_min,
        projected_departure=a.projected_departure,
        risk_category=a.risk_category,
        confidence=a.confidence,
        lead_time_min=a.lead_time_min,
        dependency_summary=a.dependency_summary,
        narrative=a.narrative,
    )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    log = get_logger("aoi.main")
    ping()
    log.info("api_startup", version=__version__)
    yield
    log.info("api_shutdown")


app = FastAPI(title="Airline Operations Intelligence API", lifespan=lifespan)


@app.get("/healthz", response_model=Health)
def healthz() -> Health:
    return Health(status="ok", version=__version__)


@app.get("/greeting", response_model=Greeting)
def greeting() -> Greeting:
    return Greeting(message="Airline Operations Intelligence — stack is up.")


@app.post("/scenarios/load", response_model=LoadScenarioResponse)
def scenarios_load(req: LoadScenarioRequest) -> LoadScenarioResponse:
    log = get_logger("aoi.scenarios")
    try:
        scenario = load_scenario(req.scenario_name, settings.scenarios_dir)
    except ScenarioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ScenarioInvalidError as exc:
        raise HTTPException(status_code=400, detail=exc.detail) from exc
    result = create_run_from_scenario(get_engine(), scenario)
    log.info(
        "scenario_loaded",
        run_id=result.run_id,
        scenario=scenario.name,
        loaded_flights=result.loaded_flights,
        loaded_events=result.loaded_events,
    )
    return LoadScenarioResponse(
        run_id=result.run_id,
        loaded_flights=result.loaded_flights,
        loaded_events=result.loaded_events,
    )


@app.get("/runs/{run_id}/state", response_model=RunStateResponse)
def run_state(run_id: str) -> RunStateResponse:
    state = read_run_state(get_engine(), run_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"unknown run_id {run_id}")
    return RunStateResponse(
        run_id=state.run_id,
        scenario_name=state.scenario_name,
        clock_start_utc=state.clock_start_utc,
        flights=[
            FlightView(
                flight_id=f.flight_id,
                iata_flight_number=f.iata_flight_number,
                origin=f.origin,
                destination=f.destination,
                scheduled_departure=f.scheduled_departure,
                scheduled_arrival=f.scheduled_arrival,
                tail=f.tail,
                aircraft_type=f.aircraft_type,
                estimated_arrival=f.estimated_arrival,
            )
            for f in state.flights
        ],
        alerts=[_alert_view_from_db(a) for a in state.alerts],
    )


@app.post("/runs/{run_id}/step", response_model=StepResponse)
def run_step(run_id: str) -> StepResponse:
    log = get_logger("aoi.engine")
    try:
        result = step_run(get_engine(), run_id)
    except UnknownRunError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except UnknownEventKind as exc:
        # Scenario load validates known-kind payloads, so this surfaces
        # only when an event of a kind the engine does not yet apply is
        # queued (future kinds carried for forward compatibility).
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    new: list[AlertVersionView] = []
    updated: list[AlertVersionView] = []
    if result.event_consumed is not None and result.now_utc is not None:
        evaluation = evaluate_run(
            get_engine(),
            run_id=run_id,
            triggering_event_id=result.event_consumed,
            now_utc=result.now_utc,
        )
        new = [_alert_view_from_engine(a) for a in evaluation.new_alerts]
        updated = [_alert_view_from_engine(a) for a in evaluation.updated_alerts]
    log.info(
        "step_applied",
        run_id=run_id,
        event_consumed=result.event_consumed,
        new_alerts=len(new),
        updated_alerts=len(updated),
    )
    return StepResponse(
        event_consumed=result.event_consumed,
        new_alerts=new,
        updated_alerts=updated,
    )


@app.get("/runs/{run_id}/alerts", response_model=AlertsResponse)
def run_alerts(run_id: str) -> AlertsResponse:
    alerts = read_run_alerts(get_engine(), run_id)
    if alerts is None:
        raise HTTPException(status_code=404, detail=f"unknown run_id {run_id}")
    return AlertsResponse(
        run_id=run_id,
        alerts=[_alert_view_from_db(a) for a in alerts],
    )
