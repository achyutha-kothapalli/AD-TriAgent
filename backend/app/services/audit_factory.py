"""Audit persistence selection shares the case-store deployment boundary."""

from app.config import Settings
from app.services.audit import AuditRepository, JsonAuditRepository, PostgresAuditRepository


def create_audit_repository(settings: Settings) -> AuditRepository:
    if settings.case_store_backend == "json":
        return JsonAuditRepository(settings.runtime_path / "audit_events.jsonl")
    assert settings.database_url is not None
    return PostgresAuditRepository(settings.database_url)
