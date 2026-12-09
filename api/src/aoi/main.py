from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from aoi import __version__
from aoi.config import settings
from aoi.core.runs import create_run_from_scenario, read_run_state
from aoi.core.scenario_store import (
    ScenarioInvalidError,
    ScenarioNotFoundError,
    load_scenario,
)
from aoi.db import get_engine, ping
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


class RunStateResponse(BaseModel):
    run_id: str
    scenario_name: str
    clock_start_utc: datetime
    flights: list[FlightView]
    alerts: list[dict[str, object]] = []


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
            )
            for f in state.flights
        ],
        alerts=[],
    )
