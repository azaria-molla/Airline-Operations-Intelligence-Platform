"""runs and flights tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09

First domain tables: a scenario load creates one ``runs`` row and one
``flights`` row per flight in the YAML, partitioned by ``run_id``.
Events, flight_states, alerts and the rest land in later tickets.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("run_id", sa.String(length=64), primary_key=True),
        sa.Column("scenario_name", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("clock_start_utc", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "flights",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("flight_id", sa.String(length=40), nullable=False),
        sa.Column("iata_flight_number", sa.String(length=8), nullable=False),
        sa.Column("origin", sa.String(length=3), nullable=False),
        sa.Column("destination", sa.String(length=3), nullable=False),
        sa.Column("scheduled_departure", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_arrival", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tail", sa.String(length=10), nullable=False),
        sa.Column("aircraft_type", sa.String(length=5), nullable=False),
        sa.PrimaryKeyConstraint("run_id", "flight_id", name="pk_flights"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.run_id"],
            name="fk_flights_run",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_flights_run_id", "flights", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_flights_run_id", table_name="flights")
    op.drop_table("flights")
    op.drop_table("runs")
