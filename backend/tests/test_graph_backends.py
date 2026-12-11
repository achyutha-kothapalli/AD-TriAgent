from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.config import Settings
from app.graph.factory import create_knowledge_graph
from app.graph.migrate import canonical_snapshot, migrate
from app.graph.relate_store import RelateKnowledgeGraph
from app.graph.store import NetworkXKnowledgeGraph


def triage_fixture() -> dict[str, Any]:
    return {
        "severity": "P1",
        "primary_family": "safety_conflict",
        "confidence": 0.92,
        "evidence": [
            {"metric": "minimum TTC", "value": 0.8, "unit": "s"},
            {"metric": "maximum jerk", "value": 5.2, "unit": "m/s^3"},
        ],
    }


def populate(graph: Any) -> tuple[dict[str, list[dict[str, Any]]], list[dict[str, Any]]]:
    case_id = "case-scenario-001"
    graph.record_triage("scenario-001", case_id, triage_fixture())
    comment_id = graph.record_comment(
        case_id,
        {
            "author": "Ava Safety",
            "role": "Safety reviewer",
            "body": "Validate the low TTC evidence against the replay.",
            "at": "2026-12-11T00:00:00+00:00",
        },
    )
    rule = {
        "id": "rule-safety-001",
        "version": 1,
        "status": "candidate",
        "family": "safety_conflict",
        "definition": "Route material TTC evidence to safety review.",
    }
    graph.record_rule(rule, case_id, comment_id)
    graph.update_rule(
        {
            **rule,
            "status": "active",
            "test": {"passed": True, "precision": 1.0},
            "approved_by": "System owner",
        }
    )
    return graph.snapshot(), graph.active_rules_for("safety_conflict")


def test_networkx_baseline_graph_contract(tmp_path: Path) -> None:
    snapshot, active_rules = populate(NetworkXKnowledgeGraph(tmp_path / "rule_graph.json"))

    assert len(snapshot["nodes"]) == 8
    assert len(snapshot["edges"]) == 8
    assert active_rules == [
        {
            "id": "rule-safety-001",
            "kind": "RuleVersion",
            "status": "active",
            "family": "safety_conflict",
            "definition": "Route material TTC evidence to safety review.",
            "version": 1,
            "test": {"passed": True, "precision": 1.0},
            "approved_by": "System owner",
        }
    ]


def test_relate_graph_matches_networkx_contract(tmp_path: Path) -> None:
    pytest.importorskip("relate")
    baseline_snapshot, baseline_active_rules = populate(
        NetworkXKnowledgeGraph(tmp_path / "baseline_rule_graph.json")
    )
    relate_snapshot, relate_active_rules = populate(RelateKnowledgeGraph(tmp_path / "relate_graph"))

    assert canonical_snapshot(relate_snapshot) == canonical_snapshot(baseline_snapshot)
    assert relate_active_rules == baseline_active_rules


def test_json_to_relate_migration_is_verified_and_idempotent(tmp_path: Path) -> None:
    pytest.importorskip("relate")
    source = tmp_path / "rule_graph.json"
    baseline_snapshot, _ = populate(NetworkXKnowledgeGraph(source))

    first = migrate(source, tmp_path / "relate_graph")
    second = migrate(source, tmp_path / "relate_graph")

    assert first == {"nodes": 8, "edges": 8}
    assert second == first
    assert canonical_snapshot(RelateKnowledgeGraph(tmp_path / "relate_graph").snapshot()) == canonical_snapshot(
        baseline_snapshot
    )


def test_factory_keeps_networkx_as_the_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("GRAPH_BACKEND", raising=False)
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        graph = create_knowledge_graph(get_settings())
        assert isinstance(graph, NetworkXKnowledgeGraph)
        assert graph.backend_name == "networkx-json"
    finally:
        get_settings.cache_clear()


def test_factory_selects_relate_when_configured(tmp_path: Path) -> None:
    pytest.importorskip("relate")
    settings = Settings(
        runtime_dir=str(tmp_path),
        graph_backend="relate",
        relate_graph_path=str(tmp_path / "relate_graph"),
    )

    graph = create_knowledge_graph(settings)

    assert isinstance(graph, RelateKnowledgeGraph)
    assert graph.backend_name == "relate-db"
