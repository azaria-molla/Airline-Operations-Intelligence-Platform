"""baseline

Revision ID: 0001
Revises:
Create Date: 2026-12-09

Empty baseline so Alembic has a head revision and `alembic_version` exists
before the first real migration lands (T02).
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("SELECT 1")


def downgrade() -> None:
    pass
