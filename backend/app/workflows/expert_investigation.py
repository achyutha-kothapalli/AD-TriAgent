"""Bounded LangGraph subgraph for preparing specialist investigation briefs.

The supervisor and specialist nodes are intentionally deterministic. They share
only the evidence and approved retrieval references already present in the
server-authoritative triage state. This is a task-preparation graph, not a
second decision maker: it cannot change the failure-family route, assert root
cause, or activate rules.
"""

from __future__ import annotations

from operator import add
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.models import ExpertInvestigationBrief, FailureFamily
from app.services.evidence import FAMILY_LABELS

DECISION_BOUNDARY = (
    "Advisory task preparation only. Human reviewers retain routing, root-cause, and rule decisions."
)


class SpecialistAssignment(TypedDict):
    family: str
    selection_basis: Literal["primary_family", "contributing_factor"]


class SpecialistProfile(TypedDict):
    agent_id: Literal[
        "safety_specialist",
        "perception_specialist",
        "prediction_specialist",
        "planning_specialist",
        "odd_handover_specialist",
    ]
    role: str
    objective: str
    evidence_metrics: tuple[str, ...]
    investigation_questions: tuple[str, ...]


SPECIALIST_PROFILES: dict[FailureFamily, SpecialistProfile] = {
    FailureFamily.SAFETY_CONFLICT: {
        "agent_id": "safety_specialist",
        "role": "Safety investigation specialist",
        "objective": "Prepare the conflict timeline and safety-evidence review for a human safety reviewer.",
        "evidence_metrics": ("minimum TTC",),
        "investigation_questions": (
            "Does the event timeline show a conflict that warrants a safety review?",
            "Which perception, prediction, or planning signals should the reviewer correlate with minimum TTC?",
        ),
    },
    FailureFamily.PERCEPTION_LOCALIZATION: {
        "agent_id": "perception_specialist",
        "role": "Perception and localization investigation specialist",
        "objective": "Prepare evidence checks for perception, localization, and map review.",
        "evidence_metrics": ("minimum perception confidence",),
        "investigation_questions": (
            "Which scene conditions coincide with the lowest perception confidence?",
            "Should localization or map inputs be compared against the replay before drawing a conclusion?",
        ),
    },
    FailureFamily.PREDICTION_INTERACTION: {
        "agent_id": "prediction_specialist",
        "role": "Prediction and interaction investigation specialist",
        "objective": "Prepare interaction-model checks for a human prediction reviewer.",
        "evidence_metrics": ("maximum prediction divergence",),
        "investigation_questions": (
            "Which actor interactions should be reconstructed around the largest prediction divergence?",
            "What prediction inputs and outputs should be compared before attributing the disengagement?",
        ),
    },
    FailureFamily.PLANNING_CONTROL: {
        "agent_id": "planning_specialist",
        "role": "Planning and control investigation specialist",
        "objective": "Prepare planning, control, and compliance checks for a human reviewer.",
        "evidence_metrics": ("maximum lane deviation",),
        "investigation_questions": (
            "Which planned path and control commands should be compared around the largest lane deviation?",
            "Should compliance signals be inspected before attributing the event to planning or control?",
        ),
    },
    FailureFamily.ODD_HANDOVER: {
        "agent_id": "odd_handover_specialist",
        "role": "ODD and handover investigation specialist",
        "objective": "Prepare operational-design-domain and handover checks for a human reviewer.",
        "evidence_metrics": ("maximum system/handover risk",),
        "investigation_questions": (
            "Which ODD or platform conditions coincide with the highest system or handover risk?",
            "What handover state and operator-facing signals require review before assigning cause?",
        ),
    },
}
FAMILY_BY_LABEL = {label: family for family, label in FAMILY_LABELS.items()}


class ExpertInvestigationState(TypedDict, total=False):
    """Private state for the specialist subgraph; it never owns triage routing."""

    triage: dict[str, Any]
    assignments: list[SpecialistAssignment]
    briefs: Annotated[list[dict[str, Any]], add]


class ExpertInvestigationGraph:
    """Supervisor/sub-agent graph that emits schema-validated advisory briefs."""

    def __init__(self) -> None:
        self.graph = self._build_graph()

    def _build_graph(self):
        workflow = StateGraph(ExpertInvestigationState)
        workflow.add_node("supervisor", self._supervise)
        workflow.add_edge(START, "supervisor")

        previous = "supervisor"
        for family, profile in SPECIALIST_PROFILES.items():
            workflow.add_node(profile["agent_id"], self._specialist_node(family))
            workflow.add_edge(previous, profile["agent_id"])
            previous = profile["agent_id"]

        workflow.add_edge(previous, END)
        return workflow.compile()

    def prepare(self, triage: dict[str, Any]) -> list[dict[str, Any]]:
        """Run the bounded subgraph without mutating the parent triage state."""

        result = self.graph.invoke({"triage": triage, "assignments": [], "briefs": []})
        return list(result.get("briefs", []))

    @staticmethod
    def _supervise(state: ExpertInvestigationState) -> ExpertInvestigationState:
        triage = state["triage"]
        assignments: list[SpecialistAssignment] = []
        try:
            primary = FailureFamily(str(triage.get("primary_family", "")))
        except ValueError:
            return {"assignments": assignments}

        assignments.append({"family": primary.value, "selection_basis": "primary_family"})
        assigned_families = {primary}
        for label in triage.get("contributing_factors", []):
            family = FAMILY_BY_LABEL.get(str(label))
            if family is not None and family not in assigned_families:
                assignments.append({"family": family.value, "selection_basis": "contributing_factor"})
                assigned_families.add(family)
        return {"assignments": assignments}

    def _specialist_node(self, family: FailureFamily):
        def prepare_brief(state: ExpertInvestigationState) -> ExpertInvestigationState:
            assignment = next(
                (item for item in state.get("assignments", []) if item["family"] == family.value),
                None,
            )
            if assignment is None:
                return {}

            profile = SPECIALIST_PROFILES[family]
            brief = ExpertInvestigationBrief(
                agent_id=profile["agent_id"],
                role=profile["role"],
                family=family,
                selection_basis=assignment["selection_basis"],
                objective=profile["objective"],
                evidence_focus=self._focused_evidence(state["triage"], profile["evidence_metrics"]),
                investigation_questions=list(profile["investigation_questions"]),
                source_ids=self._source_ids(state["triage"]),
                decision_boundary=DECISION_BOUNDARY,
            )
            return {"briefs": [brief.model_dump(mode="json")]}

        return prepare_brief

    @staticmethod
    def _focused_evidence(triage: dict[str, Any], metrics: tuple[str, ...]) -> list[dict[str, Any]]:
        evidence = triage.get("evidence", [])
        if not isinstance(evidence, list):
            return []
        return [
            dict(item)
            for item in evidence
            if isinstance(item, dict) and str(item.get("metric")) in metrics
        ]

    @staticmethod
    def _source_ids(triage: dict[str, Any]) -> list[str]:
        guidance = triage.get("investigation_guidance")
        if not isinstance(guidance, dict):
            return []
        source_ids: list[str] = []
        for source in guidance.get("sources", []):
            if isinstance(source, dict) and isinstance(source.get("id"), str):
                source_ids.append(source["id"])
        return list(dict.fromkeys(source_ids))
