"""Relational case envelope with the public review document kept as JSON."""

from sqlalchemy import JSON, Column, DateTime, Index, MetaData, String, Table
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

# PostgreSQL stores the document efficiently as JSONB. The generic JSON type lets
# unit tests exercise repository behavior with SQLite without treating SQLite as a
# supported production backend.
case_payload = JSON().with_variant(JSONB(), "postgresql")

triage_cases = Table(
    "triage_cases",
    metadata,
    Column("id", String(128), primary_key=True),
    Column("scenario_id", String(128), nullable=False, index=True),
    Column("scenario_title", String(512), nullable=False),
    Column("status", String(80), nullable=False, index=True),
    Column("primary_family", String(80), nullable=True),
    Column("payload", case_payload, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)

Index("ix_triage_cases_status_created_id", triage_cases.c.status, triage_cases.c.created_at, triage_cases.c.id)
Index(
    "ix_triage_cases_primary_family_created_id",
    triage_cases.c.primary_family,
    triage_cases.c.created_at,
    triage_cases.c.id,
)
