"""Case persistence selection at the application composition boundary."""

from __future__ import annotations

from app.config import Settings
from app.services.cases import CaseRepository, CaseStore
from app.services.postgres_cases import PostgresCaseStore


def create_case_store(settings: Settings) -> CaseRepository:
    """Construct one case-store backend; a running application never dual-writes."""

    if settings.case_store_backend == "json":
        return CaseStore(settings.runtime_path / "cases.json")
    if not settings.database_url:
        raise ValueError("DATABASE_URL is required when CASE_STORE_BACKEND=postgresql")
    if not settings.database_url.startswith("postgresql+psycopg://"):
        raise ValueError(
            "DATABASE_URL must use postgresql+psycopg:// when CASE_STORE_BACKEND=postgresql"
        )
    return PostgresCaseStore(settings.database_url)
