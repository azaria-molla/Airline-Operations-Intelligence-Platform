"""SQLAlchemy Core table definitions for the operational tables.

Kept as :class:`sqlalchemy.Table` objects rather than ORM models so the
engine code can speak SQL directly without an ORM session.
"""

from __future__ import annotations

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKeyConstraint,
    Index,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    text,
)

metadata = MetaData()

runs = Table(
    "runs",
    metadata,
    Column("run_id", String(64), primary_key=True),
    Column("scenario_name", String(80), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("clock_start_utc", DateTime(timezone=True), nullable=False),
)

flights = Table(
    "flights",
    metadata,
    Column("run_id", String(64), nullable=False),
    Column("flight_id", String(40), nullable=False),
    Column("iata_flight_number", String(8), nullable=False),
    Column("origin", String(3), nullable=False),
    Column("destination", String(3), nullable=False),
    Column("scheduled_departure", DateTime(timezone=True), nullable=False),
    Column("scheduled_arrival", DateTime(timezone=True), nullable=False),
    Column("tail", String(10), nullable=False),
    Column("aircraft_type", String(5), nullable=False),
    Column("drift_demo", String(8), nullable=True),
    PrimaryKeyConstraint("run_id", "flight_id", name="pk_flights"),
    ForeignKeyConstraint(["run_id"], ["runs.run_id"], name="fk_flights_run", ondelete="CASCADE"),
    Index("ix_flights_run_id", "run_id"),
)
