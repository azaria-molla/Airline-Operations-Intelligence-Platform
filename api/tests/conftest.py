"""Shared pytest fixtures for integration tests.

Integration tests run against the real Postgres pointed at by
``AOI_DATABASE_URL`` (set in CI to the ``postgres`` service container, and
locally served by ``docker compose up db``). The schema is produced by
``alembic upgrade head``, not ``metadata.create_all``, so the migrations
themselves are exercised on every CI run.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from aoi import db as db_module
from aoi import main as main_module
from aoi.config import settings

_API_ROOT = Path(__file__).resolve().parents[1]


def _alembic_config(url: str) -> Config:
    cfg = Config(str(_API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture(scope="session")
def postgres_engine() -> Iterator[Engine]:
    """Session-wide engine with the schema built by ``alembic upgrade head``."""
    url = settings.database_url
    if not url.startswith(("postgresql+psycopg", "postgresql://", "postgresql+")):
        pytest.fail(
            f"Integration tests require a Postgres AOI_DATABASE_URL; got {url!r}. "
            "Start one with `docker compose up db` and export "
            "AOI_DATABASE_URL=postgresql+psycopg://aoi:aoi@localhost:5432/aoi.",
        )
    eng = create_engine(url, future=True)
    # Reset from any prior run so `alembic upgrade head` starts clean and the
    # metadata comparison in `alembic check` is unambiguous.
    with eng.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS flights CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS runs CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS alembic_version CASCADE"))
    command.upgrade(_alembic_config(url), "head")
    try:
        yield eng
    finally:
        eng.dispose()


@pytest.fixture
def engine(postgres_engine: Engine) -> Iterator[Engine]:
    """Per-test engine with run/flight data cleared.

    The lru_cache on ``aoi.db.get_engine`` is cleared and the API's
    ``get_engine`` symbols are rebound to this engine so endpoints under
    test share the fixture's connection pool.
    """
    with postgres_engine.begin() as conn:
        conn.execute(text("TRUNCATE flights, runs RESTART IDENTITY CASCADE"))

    def _stub() -> Engine:
        return postgres_engine

    db_module.get_engine.cache_clear()
    db_original = db_module.get_engine
    main_original = main_module.get_engine
    db_module.get_engine = _stub  # type: ignore[assignment]
    main_module.get_engine = _stub  # type: ignore[assignment]
    try:
        yield postgres_engine
    finally:
        db_module.get_engine = db_original  # type: ignore[assignment]
        main_module.get_engine = main_original  # type: ignore[assignment]
        db_module.get_engine.cache_clear()
