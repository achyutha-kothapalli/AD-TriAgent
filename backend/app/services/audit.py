"""Append-only audit provenance for authorization and human decision actions."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from sqlalchemy import create_engine, desc, insert, select

from app.models import AuditEvent, Principal
from app.persistence.audit_schema import triage_audit_events


class AuditRepository(Protocol):
    backend_name: str

    def record(
        self,
        principal: Principal,
        action: str,
        resource_type: str,
        resource_id: str | None,
        outcome: str,
        request_id: str | None,
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> AuditEvent: ...

    def recent(self, resource_id: str | None, limit: int) -> list[AuditEvent]: ...

    def close(self) -> None: ...


def make_event(
    principal: Principal,
    action: str,
    resource_type: str,
    resource_id: str | None,
    outcome: str,
    request_id: str | None,
    details: dict[str, str | int | float | bool | None] | None,
) -> AuditEvent:
    return AuditEvent(
        id=f"audit-{uuid4().hex}",
        at=datetime.now(UTC).isoformat(),
        actor_subject=principal.subject,
        actor_name=principal.display_name,
        actor_roles=principal.roles,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        request_id=request_id,
        details=details or {},
    )


def utc_timestamp(value: datetime) -> str:
    """Normalize SQLite's naive test values and PostgreSQL timestamptz values alike."""

    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat()


class JsonAuditRepository:
    """Local-demo append-only JSONL audit trail; one backend writer only."""

    backend_name = "jsonl"

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        principal: Principal,
        action: str,
        resource_type: str,
        resource_id: str | None,
        outcome: str,
        request_id: str | None,
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> AuditEvent:
        event = make_event(
            principal, action, resource_type, resource_id, outcome, request_id, details
        )
        with self.path.open("a", encoding="utf-8") as output:
            output.write(event.model_dump_json() + "\n")
            output.flush()
        return event

    def recent(self, resource_id: str | None, limit: int) -> list[AuditEvent]:
        if not self.path.exists():
            return []
        events = [
            AuditEvent.model_validate_json(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if resource_id:
            events = [event for event in events if event.resource_id == resource_id]
        return list(reversed(events[-limit:]))

    def close(self) -> None:
        """Keep the repository lifecycle uniform; JSONL has no open resources."""


class PostgresAuditRepository:
    """PostgreSQL audit store. Alembic owns schema creation and retention policy."""

    backend_name = "postgresql"

    def __init__(self, database_url: str) -> None:
        self.engine = create_engine(database_url, pool_pre_ping=True)

    def record(
        self,
        principal: Principal,
        action: str,
        resource_type: str,
        resource_id: str | None,
        outcome: str,
        request_id: str | None,
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> AuditEvent:
        event = make_event(
            principal, action, resource_type, resource_id, outcome, request_id, details
        )
        values = event.model_dump()
        values["at"] = datetime.fromisoformat(event.at)
        with self.engine.begin() as connection:
            connection.execute(insert(triage_audit_events).values(**values))
        return event

    def recent(self, resource_id: str | None, limit: int) -> list[AuditEvent]:
        statement = select(triage_audit_events).order_by(desc(triage_audit_events.c.at)).limit(limit)
        if resource_id:
            statement = statement.where(triage_audit_events.c.resource_id == resource_id)
        with self.engine.connect() as connection:
            rows = connection.execute(statement).mappings().all()
        return [AuditEvent.model_validate({**row, "at": utc_timestamp(row["at"])}) for row in rows]

    def close(self) -> None:
        self.engine.dispose()
