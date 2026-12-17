"""Audit-event schema shared by Alembic and the PostgreSQL audit adapter."""

from sqlalchemy import JSON, Column, DateTime, MetaData, String, Table
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()
audit_details = JSON().with_variant(JSONB(), "postgresql")

triage_audit_events = Table(
    "triage_audit_events",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("at", DateTime(timezone=True), nullable=False, index=True),
    Column("actor_subject", String(255), nullable=False, index=True),
    Column("actor_name", String(255), nullable=False),
    Column("actor_roles", audit_details, nullable=False),
    Column("action", String(120), nullable=False, index=True),
    Column("resource_type", String(80), nullable=False),
    Column("resource_id", String(255), nullable=True, index=True),
    Column("outcome", String(32), nullable=False, index=True),
    Column("request_id", String(64), nullable=True, index=True),
    Column("details", audit_details, nullable=False),
)
