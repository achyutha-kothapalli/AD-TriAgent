from __future__ import annotations

from typing import Any

import pytest

from app.models import CaseQuery, FailureFamily
from app.persistence.case_schema import metadata
from app.services.case_store_factory import create_case_store
from app.services.cases import CaseStore, decode_case_cursor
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


def case_with(
    case_id: str,
    *,
    created_at: str,
    status: str = "awaiting_expert_review",
    primary_family: str = "safety_conflict",
) -> dict[str, Any]:
    case = case_fixture()
    case.update(
        {
            "id": case_id,
            "scenario_id": case_id.replace("case-", "scenario-"),
            "created_at": created_at,
            "status": status,
        }
    )
    case["triage"] = {"primary_family": primary_family, "severity": "P1"}
    return case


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


@pytest.mark.parametrize("store_kind", ["json", "postgresql"])
def test_case_page_uses_stable_cursor_and_indexable_filters(tmp_path, store_kind: str) -> None:
    if store_kind == "json":
        store = CaseStore(tmp_path / "cases.json")
    else:
        store = PostgresCaseStore("sqlite+pysqlite:///:memory:")
        metadata.create_all(store.engine)
    cases = [
        case_with("case-001", created_at="2026-12-17T00:00:00+00:00"),
        case_with(
            "case-002",
            created_at="2026-12-17T00:00:01+00:00",
            primary_family="prediction_interaction",
        ),
        case_with("case-003", created_at="2026-12-17T00:00:02+00:00"),
    ]
    for case in cases:
        store.upsert(case["id"], case)

    first_page = store.list_page(CaseQuery(limit=1, primary_family=FailureFamily.SAFETY_CONFLICT))
    assert [item.id for item in first_page.items] == ["case-003"]
    assert first_page.next_cursor is not None
    assert decode_case_cursor(first_page.next_cursor) == ("2026-12-17T00:00:02+00:00", "case-003")

    second_page = store.list_page(
        CaseQuery(
            limit=1,
            primary_family=FailureFamily.SAFETY_CONFLICT,
            cursor=first_page.next_cursor,
        )
    )
    assert [item.id for item in second_page.items] == ["case-001"]
    assert second_page.next_cursor is None
    assert store.list_page(CaseQuery(status="triage_reviewed")).items == []
    store.close()


def test_case_page_rejects_malformed_cursor(tmp_path) -> None:
    store = CaseStore(tmp_path / "cases.json")

    with pytest.raises(ValueError, match="Invalid case cursor"):
        store.list_page(CaseQuery(cursor="not-a-cursor"))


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
