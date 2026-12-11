"""events, flight_states and state_snapshots tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11

Second wave of domain tables introduced for T03: the engine persists
scenario events, the current estimated state per flight, and a full JSON
state snapshot per applied event.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("event_id", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("flight_id", sa.String(length=40), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("run_id", "event_id", name="pk_events"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.run_id"],
            name="fk_events_run",
            ondelete="CASCADE",
        ),
    )
    # Hot read path for /step: "next unapplied event ordered by received_at".
    # Partial index keeps it narrow to the unapplied set.
    op.create_index(
        "ix_events_run_unapplied",
        "events",
        ["run_id", "received_at", "event_id"],
        postgresql_where=sa.text("applied_at IS NULL"),
    )

    op.create_table(
        "flight_states",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("flight_id", sa.String(length=40), nullable=False),
        sa.Column("estimated_departure", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_arrival", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("run_id", "flight_id", name="pk_flight_states"),
        sa.ForeignKeyConstraint(
            ["run_id", "flight_id"],
            ["flights.run_id", "flights.flight_id"],
            name="fk_flight_states_flight",
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "state_snapshots",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("after_event_id", sa.String(length=80), nullable=False),
        sa.Column(
            "state",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("run_id", "after_event_id", name="pk_state_snapshots"),
        sa.ForeignKeyConstraint(
            ["run_id", "after_event_id"],
            ["events.run_id", "events.event_id"],
            name="fk_state_snapshots_event",
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("state_snapshots")
    op.drop_table("flight_states")
    op.drop_index("ix_events_run_unapplied", table_name="events")
    op.drop_table("events")
