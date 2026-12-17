from copy import deepcopy

from app.workflows.expert_investigation import DECISION_BOUNDARY, ExpertInvestigationGraph


def triage_state() -> dict:
    return {
        "primary_family": "safety_conflict",
        "contributing_factors": ["Prediction or interaction failure"],
        "evidence": [
            {"metric": "minimum TTC", "value": 1.2, "unit": "s"},
            {"metric": "maximum prediction divergence", "value": 0.8, "unit": "0-1"},
        ],
        "investigation_guidance": {
            "status": "available",
            "sources": [{"id": "pegasus-safety-guide"}, {"id": "pegasus-safety-guide"}],
        },
    }


def test_supervisor_selects_primary_and_contributing_specialists_from_shared_context() -> None:
    triage = triage_state()
    original = deepcopy(triage)

    briefs = ExpertInvestigationGraph().prepare(triage)

    assert triage == original
    assert [brief["agent_id"] for brief in briefs] == [
        "safety_specialist",
        "prediction_specialist",
    ]
    assert [brief["selection_basis"] for brief in briefs] == [
        "primary_family",
        "contributing_factor",
    ]
    assert briefs[0]["evidence_focus"] == [{"metric": "minimum TTC", "value": 1.2, "unit": "s"}]
    assert briefs[1]["evidence_focus"] == [
        {"metric": "maximum prediction divergence", "value": 0.8, "unit": "0-1"}
    ]
    assert all(brief["source_ids"] == ["pegasus-safety-guide"] for brief in briefs)
    assert all(brief["decision_boundary"] == DECISION_BOUNDARY for brief in briefs)


def test_supervisor_ignores_unknown_contributors_without_changing_primary_assignment() -> None:
    triage = triage_state()
    triage["contributing_factors"] = ["unsupported free text"]
    triage["investigation_guidance"] = {"status": "unavailable", "sources": []}

    briefs = ExpertInvestigationGraph().prepare(triage)

    assert [brief["agent_id"] for brief in briefs] == ["safety_specialist"]
    assert briefs[0]["source_ids"] == []
