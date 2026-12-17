"""Add indexed failure-family filtering for the operational case queue.

Revision ID: 20261217_02
Revises: 20261217_01
Create Date: 2026-12-17 00:00:00
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "20261217_02"
down_revision = "20261217_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("triage_cases", sa.Column("primary_family", sa.String(length=80), nullable=True))
    op.execute(
        "UPDATE triage_cases "
        "SET primary_family = payload -> 'triage' ->> 'primary_family' "
        "WHERE primary_family IS NULL"
    )
    op.create_index(
        "ix_triage_cases_status_created_id",
        "triage_cases",
        ["status", "created_at", "id"],
    )
    op.create_index(
        "ix_triage_cases_primary_family_created_id",
        "triage_cases",
        ["primary_family", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_triage_cases_primary_family_created_id", table_name="triage_cases")
    op.drop_index("ix_triage_cases_status_created_id", table_name="triage_cases")
    op.drop_column("triage_cases", "primary_family")
