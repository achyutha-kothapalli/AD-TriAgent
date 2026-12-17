"""Create append-only audit-event storage for PostgreSQL deployments.

Revision ID: 20261217_01
Revises: 20261216_01
Create Date: 2026-12-17 00:00:00
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision = "20261217_01"
down_revision = "20261216_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "triage_audit_events",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_subject", sa.String(length=255), nullable=False),
        sa.Column("actor_name", sa.String(length=255), nullable=False),
        sa.Column("actor_roles", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=False),
        sa.Column("resource_id", sa.String(length=255), nullable=True),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_triage_audit_events_at", "triage_audit_events", ["at"])
    op.create_index("ix_triage_audit_events_actor_subject", "triage_audit_events", ["actor_subject"])
    op.create_index("ix_triage_audit_events_action", "triage_audit_events", ["action"])
    op.create_index("ix_triage_audit_events_resource_id", "triage_audit_events", ["resource_id"])
    op.create_index("ix_triage_audit_events_outcome", "triage_audit_events", ["outcome"])
    op.create_index("ix_triage_audit_events_request_id", "triage_audit_events", ["request_id"])


def downgrade() -> None:
    op.drop_index("ix_triage_audit_events_request_id", table_name="triage_audit_events")
    op.drop_index("ix_triage_audit_events_outcome", table_name="triage_audit_events")
    op.drop_index("ix_triage_audit_events_resource_id", table_name="triage_audit_events")
    op.drop_index("ix_triage_audit_events_action", table_name="triage_audit_events")
    op.drop_index("ix_triage_audit_events_actor_subject", table_name="triage_audit_events")
    op.drop_index("ix_triage_audit_events_at", table_name="triage_audit_events")
    op.drop_table("triage_audit_events")
