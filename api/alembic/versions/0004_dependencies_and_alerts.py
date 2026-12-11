"""dependencies, alerts and alert_versions; mtt config on runs

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11

T04 introduces the first Alert. ``dependencies`` holds derived
Aircraft Rotation edges, ``alerts`` + ``alert_versions`` persist the
Alert contract described in GLOSSARY.md (one Alert, many Versions). The
``runs`` table gains the MTT config read from the scenario so the engine
can compute Aircraft Ready Time without re-parsing the YAML.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "runs",
        sa.Column(
            "mtt_default_min",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("40"),
        ),
    )
    op.add_column(
        "runs",
        sa.Column(
            "mtt_overrides",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )

    op.create_table(
        "dependencies",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("from_flight_id", sa.String(length=40), nullable=False),
        sa.Column("to_flight_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint(
            "run_id",
            "kind",
            "from_flight_id",
            "to_flight_id",
            name="pk_dependencies",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.run_id"],
            name="fk_dependencies_run",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_dependencies_from",
        "dependencies",
        ["run_id", "from_flight_id"],
    )

    op.create_table(
        "alerts",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("alert_id", sa.String(length=80), nullable=False),
        sa.Column("affected_flight_id", sa.String(length=40), nullable=False),
        sa.PrimaryKeyConstraint("run_id", "alert_id", name="pk_alerts"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["runs.run_id"],
            name="fk_alerts_run",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "run_id",
            "affected_flight_id",
            name="uq_alerts_run_flight",
        ),
    )

    op.create_table(
        "alert_versions",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("alert_id", sa.String(length=80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("triggering_event_id", sa.String(length=100), nullable=False),
        sa.Column("projected_delay_min", sa.Integer(), nullable=False),
        sa.Column("projected_departure", sa.DateTime(timezone=True), nullable=False),
        sa.Column("risk_category", sa.String(length=16), nullable=False),
        sa.Column("confidence", sa.String(length=16), nullable=False),
        sa.Column("lead_time_min", sa.Integer(), nullable=False),
        sa.Column("dependency_summary", sa.Text(), nullable=False),
        sa.Column("narrative", sa.Text(), nullable=False),
        sa.Column(
            "dependency_path",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.PrimaryKeyConstraint("run_id", "alert_id", "version", name="pk_alert_versions"),
        sa.ForeignKeyConstraint(
            ["run_id", "alert_id"],
            ["alerts.run_id", "alerts.alert_id"],
            name="fk_alert_versions_alert",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_alert_versions_run",
        "alert_versions",
        ["run_id", "issued_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_alert_versions_run", table_name="alert_versions")
    op.drop_table("alert_versions")
    op.drop_table("alerts")
    op.drop_index("ix_dependencies_from", table_name="dependencies")
    op.drop_table("dependencies")
    op.drop_column("runs", "mtt_overrides")
    op.drop_column("runs", "mtt_default_min")
