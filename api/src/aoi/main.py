from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

from aoi import __version__
from aoi.db import ping
from aoi.logging import configure_logging, get_logger


class Health(BaseModel):
    status: str
    version: str


class Greeting(BaseModel):
    message: str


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
