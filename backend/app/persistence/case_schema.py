"""Relational case envelope with the public review document kept as JSON."""

from sqlalchemy import JSON, Column, DateTime, MetaData, String, Table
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
    Column("payload", case_payload, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, index=True),
)
