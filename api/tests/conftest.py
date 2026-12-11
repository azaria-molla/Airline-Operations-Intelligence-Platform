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
from aoi.core.tables import metadata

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
    if not url.startswith("postgresql"):
        pytest.fail(
            f"Integration tests require a Postgres AOI_DATABASE_URL; got {url!r}. "
            "Start one with `docker compose up db` and export "
            "AOI_DATABASE_URL=postgresql+psycopg://aoi:aoi@localhost:5432/aoi.",
        )
    eng = create_engine(url, future=True)
    # Reset the whole `public` schema so `alembic upgrade head` starts clean
    # regardless of what any earlier run left behind (future tables added to
    # `core/tables.py` and their migrations are covered automatically).
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(_alembic_config(url), "head")
    try:
        yield eng
    finally:
        eng.dispose()


@pytest.fixture
def engine(postgres_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    """Per-test engine with run/flight data cleared.

    Routes read the engine via ``aoi.db.get_engine`` (imported at module
    load into ``aoi.main``), so the fixture rebinds the symbol on both
    modules via ``monkeypatch`` — auto-reverted after the test, typed, no
    ``# type: ignore`` needed.
    """
    # Truncate everything the migrations created, keeping `alembic_version`.
    # Iterating `metadata.sorted_tables` in reverse honours FK order and
    # keeps new tables covered without a new `TRUNCATE` list here.
    table_names = ", ".join(t.name for t in reversed(metadata.sorted_tables))
    with postgres_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {table_names} RESTART IDENTITY CASCADE"))

    def _stub() -> Engine:
        return postgres_engine

    # Clear once up front so the original `get_engine`'s lru_cache can't
    # hand out a stale engine from an earlier test session.
    db_module.get_engine.cache_clear()
    monkeypatch.setattr(db_module, "get_engine", _stub)
    monkeypatch.setattr(main_module, "get_engine", _stub)
    yield postgres_engine
