"""Create the PostgreSQL-backed case document envelope.

Revision ID: 20261216_01
Revises:
Create Date: 2026-12-16 00:00:00
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision = "20261216_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "triage_cases",
        sa.Column("id", sa.String(length=128), nullable=False),
        sa.Column("scenario_id", sa.String(length=128), nullable=False),
        sa.Column("scenario_title", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=80), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_triage_cases_scenario_id", "triage_cases", ["scenario_id"])
    op.create_index("ix_triage_cases_status", "triage_cases", ["status"])
    op.create_index("ix_triage_cases_updated_at", "triage_cases", ["updated_at"])


def downgrade() -> None:
    op.drop_index("ix_triage_cases_updated_at", table_name="triage_cases")
    op.drop_index("ix_triage_cases_status", table_name="triage_cases")
    op.drop_index("ix_triage_cases_scenario_id", table_name="triage_cases")
    op.drop_table("triage_cases")
