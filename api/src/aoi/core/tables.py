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
from sqlalchemy.dialects.postgresql import JSONB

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
    PrimaryKeyConstraint("run_id", "flight_id", name="pk_flights"),
    ForeignKeyConstraint(["run_id"], ["runs.run_id"], name="fk_flights_run", ondelete="CASCADE"),
    Index("ix_flights_run_id", "run_id"),
)

events = Table(
    "events",
    metadata,
    Column("run_id", String(64), nullable=False),
    Column("event_id", String(80), nullable=False),
    Column("kind", String(40), nullable=False),
    Column("event_time", DateTime(timezone=True), nullable=False),
    Column("received_at", DateTime(timezone=True), nullable=False),
    Column("source", String(40), nullable=False),
    Column("flight_id", String(40), nullable=True),
    Column("payload", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("applied_at", DateTime(timezone=True), nullable=True),
    PrimaryKeyConstraint("run_id", "event_id", name="pk_events"),
    ForeignKeyConstraint(["run_id"], ["runs.run_id"], name="fk_events_run", ondelete="CASCADE"),
    Index(
        "ix_events_run_unapplied",
        "run_id",
        "received_at",
        "event_id",
        postgresql_where=text("applied_at IS NULL"),
    ),
)

flight_states = Table(
    "flight_states",
    metadata,
    Column("run_id", String(64), nullable=False),
    Column("flight_id", String(40), nullable=False),
    Column("estimated_departure", DateTime(timezone=True), nullable=True),
    Column("estimated_arrival", DateTime(timezone=True), nullable=True),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    PrimaryKeyConstraint("run_id", "flight_id", name="pk_flight_states"),
    ForeignKeyConstraint(
        ["run_id", "flight_id"],
        ["flights.run_id", "flights.flight_id"],
        name="fk_flight_states_flight",
        ondelete="CASCADE",
    ),
)

state_snapshots = Table(
    "state_snapshots",
    metadata,
    Column("run_id", String(64), nullable=False),
    Column("after_event_id", String(80), nullable=False),
    Column("state", JSONB, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    PrimaryKeyConstraint("run_id", "after_event_id", name="pk_state_snapshots"),
    ForeignKeyConstraint(
        ["run_id", "after_event_id"],
        ["events.run_id", "events.event_id"],
        name="fk_state_snapshots_event",
        ondelete="CASCADE",
    ),
)
