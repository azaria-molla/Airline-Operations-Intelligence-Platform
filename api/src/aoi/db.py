from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from aoi.config import settings


def make_engine(url: str | None = None) -> Engine:
    return create_engine(url or settings.database_url, pool_pre_ping=True, future=True)


engine: Engine = make_engine()


def ping(target: Engine | None = None) -> bool:
    with (target or engine).connect() as conn:
        conn.execute(text("SELECT 1"))
    return True
