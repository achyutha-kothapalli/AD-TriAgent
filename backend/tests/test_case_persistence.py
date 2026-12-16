from __future__ import annotations

from typing import Any

import pytest

from app.persistence.case_schema import metadata
from app.services.case_store_factory import create_case_store
from app.services.cases import CaseStore
from app.services.postgres_cases import PostgresCaseStore


def case_fixture() -> dict[str, Any]:
    return {
        "id": "case-scenario-001",
        "scenario_id": "scenario-001",
        "scenario_title": "Synthetic safety conflict",
        "status": "awaiting_expert_review",
        "created_at": "2026-12-16T00:00:00+00:00",
        "comments": [],
        "rules": [],
        "activity": [],
        "triage": {"primary_family": "safety_conflict"},
    }


def test_postgres_case_store_round_trips_case_documents_and_activity() -> None:
    store = PostgresCaseStore("sqlite+pysqlite:///:memory:")
    metadata.create_all(store.engine)
    case = case_fixture()

    assert store.get(case["id"]) is None
    assert store.upsert(case["id"], case) == case
    loaded = store.get(case["id"])
    assert loaded == case

    store.activity(loaded, "comment", "Validate the low TTC evidence.", "Ava Safety")
    loaded["status"] = "triage_reviewed"
    store.upsert(loaded["id"], loaded)

    persisted = store.get(case["id"])
    assert persisted is not None
    assert persisted["status"] == "triage_reviewed"
    assert persisted["activity"][0]["actor"] == "Ava Safety"
    assert store.all() == [persisted]
    store.close()


def test_postgres_case_store_rejects_mismatched_document_identifier() -> None:
    store = PostgresCaseStore("sqlite+pysqlite:///:memory:")
    metadata.create_all(store.engine)

    with pytest.raises(ValueError, match="identifier"):
        store.upsert("case-other", case_fixture())
    store.close()


def test_case_store_factory_defaults_to_json(tmp_path) -> None:
    from app.config import Settings

    store = create_case_store(Settings(runtime_dir=str(tmp_path)))

    assert isinstance(store, CaseStore)
    assert store.backend_name == "json"


def test_case_store_factory_requires_database_url_for_postgresql(tmp_path) -> None:
    from app.config import Settings

    settings = Settings(runtime_dir=str(tmp_path), case_store_backend="postgresql")

    with pytest.raises(ValueError, match="DATABASE_URL"):
        create_case_store(settings)
