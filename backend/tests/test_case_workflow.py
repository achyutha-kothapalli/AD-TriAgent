from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

GENERATED = get_settings().scenario_path / "scenario-001.json"


class UnavailableRetriever:
    def retrieve(self, _: dict) -> dict:
        raise OSError("simulated approved-corpus outage")

    def close(self) -> None:
        return None


@pytest.mark.skipif(not Path(GENERATED).exists(), reason="Run the MetaDrive corpus generator first")
def test_case_rule_workflow() -> None:
    with TestClient(app) as client:
        client.app.state.narrator.settings.llm_enabled = False
        response = client.post("/api/scenarios/scenario-001/triage")
        assert response.status_code == 200
        case = response.json()
        assert case["triage"]["primary_family"] == "safety_conflict"
        assert case["workflow"]["engine"] == "langgraph"
        assert case["human_review"]["status"] == "pending"
        assert "Safety reviewer" in case["human_review"]["reviewers"]
        guidance = case["triage"]["investigation_guidance"]
        assert guidance["status"] == "available"
        assert guidance["sources"]
        briefs = case["triage"]["expert_briefs"]
        assert briefs
        assert briefs[0]["family"] == "safety_conflict"
        assert briefs[0]["selection_basis"] == "primary_family"

        review = client.post(
            f"/api/cases/{case['id']}/review",
            json={
                "reviewer": "Sam Owner",
                "reviewer_role": "System owner",
                "action": "approve",
                "note": "Evidence packet is sufficient for follow-up.",
            },
        )
        assert review.status_code == 200
        assert review.json()["human_review"]["status"] == "approved"

        comment = client.post(
            f"/api/cases/{case['id']}/comments",
            json={
                "author": "Ava Safety",
                "role": "Safety reviewer",
                "body": "The minimum TTC is sufficient to require a safety review and an escalation rule.",
                "is_simulated_persona": True,
            },
        )
        assert comment.status_code == 200
        rule_id = comment.json()["rule"]["id"]

        tested = client.post(f"/api/rules/{rule_id}/test")
        assert tested.status_code == 200
        assert tested.json()["status"] == "tested"
        assert tested.json()["test"]["passed"] is True

        approved = client.post(
            f"/api/rules/{rule_id}/approve",
            json={"owner": "Sam Owner", "note": "Validated on the synthetic corpus."},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "active"


@pytest.mark.skipif(not Path(GENERATED).exists(), reason="Run the MetaDrive corpus generator first")
def test_workflow_preserves_human_review_when_all_guidance_retrieval_is_unavailable() -> None:
    with TestClient(app) as client:
        client.app.state.narrator.settings.llm_enabled = False
        client.app.state.triage_workflow.retriever = UnavailableRetriever()

        response = client.post("/api/scenarios/scenario-001/triage")

    assert response.status_code == 200
    guidance = response.json()["triage"]["investigation_guidance"]
    assert guidance["status"] == "unavailable"
    assert guidance["sources"] == []
    assert guidance["degradation_reason"] == "OSError"
