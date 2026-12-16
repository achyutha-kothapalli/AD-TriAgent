"""PostgreSQL-backed case repository.

The table holds an indexable envelope and the full version-tolerant case document.
Schema creation is intentionally owned by Alembic, not application startup.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.persistence.case_schema import triage_cases
from app.services.cases import append_activity


def _as_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


class PostgresCaseStore:
    """Case document store for PostgreSQL, with SQLite used only in unit tests."""

    backend_name = "postgresql"

    def __init__(self, database_url: str) -> None:
        self.engine = create_engine(database_url, pool_pre_ping=True)

    def get(self, case_id: str) -> dict[str, Any] | None:
        statement = select(triage_cases.c.payload).where(triage_cases.c.id == case_id)
        with self.engine.connect() as connection:
            payload = connection.execute(statement).scalar_one_or_none()
        return deepcopy(payload) if payload is not None else None

    def all(self) -> list[dict[str, Any]]:
        statement = select(triage_cases.c.payload).order_by(triage_cases.c.created_at.asc())
        with self.engine.connect() as connection:
            return [deepcopy(payload) for payload in connection.execute(statement).scalars()]

    def upsert(self, case_id: str, value: dict[str, Any]) -> dict[str, Any]:
        if value.get("id") != case_id:
            raise ValueError("Case identifier must match the persisted case document")

        persisted_at = _as_datetime(value["created_at"])
        updated_at = datetime.now(UTC)
        values = {
            "id": case_id,
            "scenario_id": value["scenario_id"],
            "scenario_title": value["scenario_title"],
            "status": value["status"],
            "payload": deepcopy(value),
            "created_at": persisted_at,
            "updated_at": updated_at,
        }
        statement = self._upsert_statement(values)
        with self.engine.begin() as connection:
            connection.execute(statement)
        return value

    def activity(self, case: dict[str, Any], kind: str, message: str, actor: str) -> None:
        append_activity(case, kind, message, actor)

    def close(self) -> None:
        self.engine.dispose()

    def _upsert_statement(self, values: dict[str, Any]):
        dialect_insert = {
            "postgresql": postgres_insert,
            "sqlite": sqlite_insert,
        }.get(self.engine.dialect.name)
        if dialect_insert is None:
            raise RuntimeError(
                "PostgresCaseStore supports PostgreSQL only; SQLite is reserved for repository tests"
            )
        insert = dialect_insert(triage_cases).values(**values)
        return insert.on_conflict_do_update(
            index_elements=[triage_cases.c.id],
            set_={
                "scenario_id": insert.excluded.scenario_id,
                "scenario_title": insert.excluded.scenario_title,
                "status": insert.excluded.status,
                "payload": insert.excluded.payload,
                "updated_at": insert.excluded.updated_at,
            },
        )
