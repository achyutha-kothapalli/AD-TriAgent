from app.api.scenarios import public_scenario
from app.main import app
from app.models import CaseRecord, ScenarioRecord


def test_openapi_exposes_the_stable_router_paths() -> None:
    paths = app.openapi()["paths"]

    assert "/live" in paths
    assert "/ready" in paths
    assert "/api/scenarios" in paths
    assert "/api/scenarios/{scenario_id}/triage" in paths
    assert "/api/ingestion/{profile_id}/events" in paths
    assert "/api/cases" in paths
    assert "/api/cases/{case_id}/comments" in paths
    assert "/api/rules/{rule_id}/approve" in paths


def test_public_scenario_contract_excludes_internal_labels() -> None:
    internal_scenario = ScenarioRecord.model_validate(
        {
            "id": "scenario-001",
            "title": "Synthetic safety conflict",
            "source": "metadrive",
            "event_frame": 100,
            "metadata": {},
            "sampling_hz": 10,
            "frames": [],
            "road_geometry": [],
            "labels": {"primary_failure": "safety_conflict"},
        }
    )

    assert "labels" not in public_scenario(internal_scenario).model_dump()


def test_case_contract_accepts_persisted_provenance_without_losing_core_fields() -> None:
    case = CaseRecord.model_validate(
        {
            "id": "case-scenario-001",
            "scenario_id": "scenario-001",
            "scenario_title": "Synthetic safety conflict",
            "status": "awaiting_expert_review",
            "created_at": "2026-12-06T00:00:00+00:00",
            "comments": [],
            "rules": [],
            "activity": [],
            "triage": {
                "primary_family": "safety_conflict",
                "primary_family_label": "Safety-critical conflict",
                "severity": "P1",
                "confidence": 0.8,
                "evidence": [{"metric": "minimum TTC", "value": 1.2, "unit": "s"}],
                "contributing_factors": [],
                "active_rules": [],
                "narrative": "Human review is required.",
            },
            "workflow": {
                "engine": "langgraph",
                "state": "awaiting_human_review",
                "review_route": ["Safety reviewer", "System owner"],
            },
            "human_review": {
                "status": "pending",
                "required": True,
                "reviewers": ["Safety reviewer", "System owner"],
                "decision_boundary": "A system owner must approve a passing candidate rule.",
            },
            "legacy_provenance": {"preserved": True},
        }
    )

    assert case.triage.primary_family == "safety_conflict"
    assert case.model_dump()["legacy_provenance"] == {"preserved": True}
