"""Shared pytest fixtures for integration tests.

Integration tests run against an ephemeral, uniquely-named test database
created on the same server as ``AOI_DATABASE_URL``. The fixture connects
to the server's ``postgres`` maintenance database, CREATEs a fresh DB
with a session-unique name (``aoi_test_<uuid>``), then applies
``alembic upgrade head`` there. This keeps the demo/Compose database
pointed at by ``AOI_DATABASE_URL`` untouched — running ``make check``
locally cannot destroy Replay data, and two concurrent runs cannot
clobber each other.
"""

from __future__ import annotations

import uuid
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

# PostgreSQL truncates unquoted identifiers at 63 bytes. Keep the whole
# derived name (prefix + separator + suffix) strictly under that so the
# server cannot silently fold it onto a neighbouring database.
_PG_IDENT_MAX = 63


def _alembic_config() -> Config:
    cfg = Config(str(_API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_ROOT / "alembic"))
    return cfg


def _unique_test_db_name(base: str) -> str:
    """Derive a session-unique test DB name bounded to Postgres limits.

    Uses only ``[a-z0-9_]`` so the name needs no identifier escaping, and
    the uuid suffix prevents collisions with an operator-created database
    or a concurrent test run.
    """
    suffix = f"_test_{uuid.uuid4().hex}"
    # Trim the base so prefix+suffix fits under the identifier limit.
    budget = _PG_IDENT_MAX - len(suffix) - 1
    if budget < 1:
        # suffix alone is longer than Postgres allows; should not happen.
        raise RuntimeError("uuid suffix exceeds Postgres identifier limit")
    prefix = base[:budget] if base else "aoi"
    return f"{prefix}{suffix}"


@pytest.fixture(scope="session")
def postgres_engine(
    pytestconfig: pytest.Config,
) -> Iterator[Engine]:
    """Session-wide engine against a uniquely-named ephemeral DB.

    Generates a per-session test DB name from the configured
    ``AOI_DATABASE_URL`` (e.g. ``aoi`` → ``aoi_test_<uuid>``), CREATEs
    it via the server's ``postgres`` maintenance DB, then applies
    ``alembic upgrade head``. Resources are released in reverse order of
    acquisition so a failure partway through setup does not leak the
    database or the ``settings.database_url`` override.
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

    test_db_name = _unique_test_db_name(configured.database)
    test_url = configured.set(database=test_db_name)
    admin_url = configured.set(database="postgres")

    # `test_db_name` is restricted to [a-z0-9_] by `_unique_test_db_name`,
    # so bare double quoting is safe — no embedded quotes can appear.
    quoted_name = f'"{test_db_name}"'

    admin_engine = create_engine(admin_url, future=True, isolation_level="AUTOCOMMIT")
    created = False
    try:
        with admin_engine.connect() as conn:
            conn.execute(text(f"CREATE DATABASE {quoted_name}"))
            created = True

        mp = pytest.MonkeyPatch()
        settings_patched = False
        eng: Engine | None = None
        try:
            mp.setattr(
                settings,
                "database_url",
                test_url.render_as_string(hide_password=False),
            )
            settings_patched = True

            cfg = _alembic_config()
            cfg.set_main_option("sqlalchemy.url", settings.database_url)
            command.upgrade(cfg, "head")

            eng = create_engine(settings.database_url, future=True)
            yield eng
        finally:
            if eng is not None:
                eng.dispose()
            if settings_patched:
                mp.undo()
    finally:
        try:
            if created:
                with admin_engine.connect() as conn:
                    conn.execute(text(f"DROP DATABASE IF EXISTS {quoted_name} WITH (FORCE)"))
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
