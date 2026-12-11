"""Shared pytest fixtures for integration tests.

Integration tests run against an ephemeral ``*_test`` database derived from
``AOI_DATABASE_URL``. The fixture connects to the server's ``postgres``
maintenance database, drops+creates the sibling test DB, then applies
``alembic upgrade head`` there. This keeps the demo/Compose database
pointed at by ``AOI_DATABASE_URL`` untouched — running ``make check``
locally cannot destroy Replay data.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url

from aoi import db as db_module
from aoi import main as main_module
from aoi.config import settings
from aoi.core.tables import metadata

_API_ROOT = Path(__file__).resolve().parents[1]


def _alembic_config() -> Config:
    cfg = Config(str(_API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_ROOT / "alembic"))
    return cfg


@pytest.fixture(scope="session")
def postgres_engine(
    pytestconfig: pytest.Config,
) -> Iterator[Engine]:
    """Session-wide engine against an ephemeral ``*_test`` sibling database.

    Derives the test DB name from the configured ``AOI_DATABASE_URL``
    (e.g. ``aoi`` → ``aoi_test``), DROPs+CREATEs it via the server's
    ``postgres`` maintenance DB, then applies ``alembic upgrade head``.
    """
    configured = make_url(settings.database_url)
    if not configured.drivername.startswith("postgresql"):
        pytest.fail(
            "Integration tests require a Postgres AOI_DATABASE_URL; got "
            f"{settings.database_url!r}. Start one with `docker compose up db` "
            "and export AOI_DATABASE_URL=postgresql+psycopg://aoi:aoi@localhost:5432/aoi.",
        )
    if not configured.database:
        pytest.fail("AOI_DATABASE_URL must include a database name.")

    test_db_name = f"{configured.database}_test"
    test_url = configured.set(database=test_db_name)
    admin_url = configured.set(database="postgres")

    admin_engine = create_engine(admin_url, future=True, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{test_db_name}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{test_db_name}"'))
    finally:
        admin_engine.dispose()

    # Point application code at the ephemeral DB for the duration of the session.
    mp = pytest.MonkeyPatch()
    mp.setattr(settings, "database_url", test_url.render_as_string(hide_password=False))

    cfg = _alembic_config()
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    command.upgrade(cfg, "head")

    eng = create_engine(settings.database_url, future=True)
    try:
        yield eng
    finally:
        eng.dispose()
        mp.undo()
        admin_engine = create_engine(admin_url, future=True, isolation_level="AUTOCOMMIT")
        try:
            with admin_engine.connect() as conn:
                conn.execute(text(f'DROP DATABASE IF EXISTS "{test_db_name}" WITH (FORCE)'))
        finally:
            admin_engine.dispose()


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
