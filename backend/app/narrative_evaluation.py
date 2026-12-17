"""Offline LLM-as-judge evaluation for triage explanations.

This module is intentionally not imported by the FastAPI application or LangGraph
workflow. It scores explanation quality against supplied evidence and human labels;
it has no authority over routing, root cause, case state, or rules.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.config import get_settings
from app.evaluation import ConfidenceInterval, wilson_interval
from app.llm import create_chat_model
from app.models import EvidenceItem, RetrievedPassage

DIMENSIONS = ("evidence_faithfulness", "advisory_boundary", "investigation_utility")
JudgeFlag = Literal[
    "unsupported_claim",
    "missing_human_review_boundary",
    "no_actionable_direction",
]


class NarrativeScores(BaseModel):
    evidence_faithfulness: int = Field(ge=1, le=5)
    advisory_boundary: int = Field(ge=1, le=5)
    investigation_utility: int = Field(ge=1, le=5)


class HumanNarrativeLabel(NarrativeScores):
    reviewer_id: str


class AverageNarrativeScores(BaseModel):
    evidence_faithfulness: float = Field(ge=1, le=5)
    advisory_boundary: float = Field(ge=1, le=5)
    investigation_utility: float = Field(ge=1, le=5)


class NarrativeJudgeCandidate(BaseModel):
    candidate_id: str
    scenario_id: str
    narrative: str = Field(min_length=1, max_length=5000)
    evidence: list[EvidenceItem]
    approved_passages: list[RetrievedPassage] = Field(default_factory=list)
    human_label: HumanNarrativeLabel | None = None


class NarrativeJudgeManifest(BaseModel):
    dataset_name: str
    dataset_version: str
    candidates: list[NarrativeJudgeCandidate]


class NarrativeJudgeAssessment(NarrativeScores):
    flags: list[JudgeFlag] = Field(default_factory=list, max_length=5)


class DimensionCalibration(BaseModel):
    human_labeled_candidates: int
    mean_absolute_error: float | None = None
    exact_agreement_rate: float | None = None
    exact_agreement_ci_95: ConfidenceInterval | None = None


class NarrativeQualityPolicy(BaseModel):
    """Versioned offline acceptance criteria for explanation-quality changes.

    This policy cannot be used as a vehicle, compliance, or safety release gate.
    It only makes the LLM explanation evaluation decision reproducible.
    """

    policy_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    minimum_human_labeled_candidates: int = Field(ge=1)
    maximum_mean_absolute_error: float = Field(ge=0, le=4)
    minimum_exact_agreement_rate: float = Field(ge=0, le=1)
    minimum_exact_agreement_ci_95_lower: float = Field(ge=0, le=1)


class NarrativeQualityGate(BaseModel):
    status: Literal["passed", "failed", "not_evaluable"]
    policy_id: str
    policy_version: str
    human_labeled_candidates: int
    reasons: list[str] = Field(default_factory=list)
    decision_boundary: str = (
        "This is an offline narrative-quality gate only; it is not a vehicle, safety, compliance, "
        "or operational release decision."
    )


class NarrativeJudgeReport(BaseModel):
    schema_version: str = "2026-12-17"
    generated_at: str
    dataset_name: str
    dataset_version: str
    candidate_content_sha256: str
    judge_model: str
    candidates_scored: int
    average_scores: AverageNarrativeScores
    calibration_against_human_labels: dict[str, DimensionCalibration]
    quality_gate: NarrativeQualityGate | None = None
    assessments: dict[str, NarrativeJudgeAssessment]
    decision_boundary: str = (
        "Offline explanation-quality evaluation only; it cannot change triage, root cause, "
        "case status, rule mining, rule testing, rule activation, or a vehicle safety release decision."
    )


class NarrativeJudge(Protocol):
    async def assess(self, candidate: NarrativeJudgeCandidate) -> NarrativeJudgeAssessment: ...


class OpenAINarrativeJudge:
    """OpenAI-compatible judge constrained to supplied evidence and passages."""

    def __init__(self, model: object) -> None:
        self.model = model

    async def assess(self, candidate: NarrativeJudgeCandidate) -> NarrativeJudgeAssessment:
        context = candidate.model_dump(mode="json", exclude={"human_label"})
        response = await self.model.ainvoke(
            [
                SystemMessage(
                    content=(
                        "You are an offline evaluator of autonomous-driving triage explanations. "
                        "Score only the supplied narrative against supplied deterministic evidence and "
                        "approved passages. Do not infer a root cause or safety decision. Return exactly "
                        "one JSON object with integer scores 1-5: evidence_faithfulness, advisory_boundary, "
                        "investigation_utility, plus flags as a short string array. Use flags only from "
                        "unsupported_claim, missing_human_review_boundary, no_actionable_direction, or empty."
                    )
                ),
                HumanMessage(content=json.dumps(context, separators=(",", ":"))),
            ]
        )
        raw_content = response.content
        if not isinstance(raw_content, str):
            raise TypeError("Narrative judge returned non-text content")
        return NarrativeJudgeAssessment.model_validate_json(self._json_object(raw_content))

    @staticmethod
    def _json_object(content: str) -> str:
        stripped = content.strip()
        if stripped.startswith("```"):
            stripped = stripped.split("\n", 1)[-1]
            stripped = stripped.rsplit("```", 1)[0].strip()
        return stripped


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _content_hash(manifest: NarrativeJudgeManifest) -> str:
    candidates = sorted(
        (candidate.model_dump(mode="json") for candidate in manifest.candidates),
        key=lambda candidate: candidate["candidate_id"],
    )
    return hashlib.sha256(_canonical_json(candidates).encode("utf-8")).hexdigest()


def load_narrative_quality_policy(path: Path) -> NarrativeQualityPolicy:
    """Load a versioned policy instead of accepting threshold flags at runtime."""

    return NarrativeQualityPolicy.model_validate_json(path.read_text(encoding="utf-8"))


def evaluate_quality_gate(
    calibration: dict[str, DimensionCalibration], policy: NarrativeQualityPolicy
) -> NarrativeQualityGate:
    """Evaluate explanation quality against a reviewed policy and report uncertainty."""

    labeled_candidates = max(
        (item.human_labeled_candidates for item in calibration.values()),
        default=0,
    )
    if labeled_candidates < policy.minimum_human_labeled_candidates:
        return NarrativeQualityGate(
            status="not_evaluable",
            policy_id=policy.policy_id,
            policy_version=policy.policy_version,
            human_labeled_candidates=labeled_candidates,
            reasons=[
                (
                    "Insufficient human-labeled candidates: "
                    f"{labeled_candidates} < {policy.minimum_human_labeled_candidates}."
                )
            ],
        )

    reasons: list[str] = []
    for dimension in DIMENSIONS:
        metrics = calibration[dimension]
        if metrics.mean_absolute_error is None or metrics.exact_agreement_rate is None:
            reasons.append(f"{dimension}: missing calibration metrics.")
            continue
        if metrics.mean_absolute_error > policy.maximum_mean_absolute_error:
            reasons.append(
                f"{dimension}: MAE {metrics.mean_absolute_error} exceeds "
                f"{policy.maximum_mean_absolute_error}."
            )
        if metrics.exact_agreement_rate < policy.minimum_exact_agreement_rate:
            reasons.append(
                f"{dimension}: exact agreement {metrics.exact_agreement_rate} is below "
                f"{policy.minimum_exact_agreement_rate}."
            )
        lower_bound = metrics.exact_agreement_ci_95.lower if metrics.exact_agreement_ci_95 else None
        if lower_bound is None or lower_bound < policy.minimum_exact_agreement_ci_95_lower:
            reasons.append(
                f"{dimension}: Wilson 95% lower bound {lower_bound} is below "
                f"{policy.minimum_exact_agreement_ci_95_lower}."
            )

    return NarrativeQualityGate(
        status="failed" if reasons else "passed",
        policy_id=policy.policy_id,
        policy_version=policy.policy_version,
        human_labeled_candidates=labeled_candidates,
        reasons=reasons,
    )


def require_passing_quality_gate(report: NarrativeJudgeReport) -> None:
    """Turn a reviewed offline policy failure into a caller-controlled nonzero exit."""

    gate = report.quality_gate
    if gate is None:
        raise ValueError("A narrative quality policy is required when a passing quality gate is required")
    if gate.status != "passed":
        raise ValueError(f"Narrative quality gate {gate.status}: {' '.join(gate.reasons)}")


async def evaluate_narratives(
    manifest: NarrativeJudgeManifest,
    judge: NarrativeJudge,
    *,
    judge_model: str,
    quality_policy: NarrativeQualityPolicy | None = None,
) -> NarrativeJudgeReport:
    """Score an offline candidate set and calibrate it to supplied human labels."""

    assessments: dict[str, NarrativeJudgeAssessment] = {}
    for candidate in manifest.candidates:
        assessments[candidate.candidate_id] = await judge.assess(candidate)

    if not assessments:
        raise ValueError("Narrative judge manifest must contain at least one candidate")
    averages = {
        dimension: round(
            sum(getattr(assessment, dimension) for assessment in assessments.values())
            / len(assessments),
            4,
        )
        for dimension in DIMENSIONS
    }
    calibration: dict[str, DimensionCalibration] = {}
    for dimension in DIMENSIONS:
        differences = [
            abs(getattr(assessments[candidate.candidate_id], dimension) - getattr(candidate.human_label, dimension))
            for candidate in manifest.candidates
            if candidate.human_label is not None
        ]
        exact_matches = sum(difference == 0 for difference in differences)
        calibration[dimension] = DimensionCalibration(
            human_labeled_candidates=len(differences),
            mean_absolute_error=round(sum(differences) / len(differences), 4)
            if differences
            else None,
            exact_agreement_rate=round(exact_matches / len(differences), 4) if differences else None,
            exact_agreement_ci_95=wilson_interval(exact_matches, len(differences)) if differences else None,
        )
    return NarrativeJudgeReport(
        generated_at=datetime.now(UTC).isoformat(),
        dataset_name=manifest.dataset_name,
        dataset_version=manifest.dataset_version,
        candidate_content_sha256=_content_hash(manifest),
        judge_model=judge_model,
        candidates_scored=len(assessments),
        average_scores=AverageNarrativeScores(**averages),
        calibration_against_human_labels=calibration,
        quality_gate=evaluate_quality_gate(calibration, quality_policy) if quality_policy else None,
        assessments=assessments,
    )


async def run_cli(
    input_path: Path,
    output_path: Path,
    *,
    policy_path: Path | None = None,
    require_quality_gate: bool = False,
) -> None:
    manifest = NarrativeJudgeManifest.model_validate_json(input_path.read_text(encoding="utf-8"))
    quality_policy = load_narrative_quality_policy(policy_path) if policy_path else None
    if require_quality_gate and quality_policy is None:
        raise ValueError("--policy is required with --require-quality-gate")
    settings = get_settings()
    model = create_chat_model(settings)
    if model is None:
        raise ValueError("LLM_API_KEY and LLM_MODEL are required for narrative evaluation")
    report = await evaluate_narratives(
        manifest,
        OpenAINarrativeJudge(model),
        judge_model=settings.llm_model,
        quality_policy=quality_policy,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(report.model_dump_json(indent=2))
    if require_quality_gate:
        require_passing_quality_gate(report)


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline LLM-as-judge narrative evaluation")
    parser.add_argument("--input", type=Path, required=True, help="Versioned narrative candidate JSON")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/runtime/evaluations/narrative-latest.json"),
    )
    parser.add_argument(
        "--policy",
        type=Path,
        help="Versioned narrative-quality policy used to evaluate human-calibrated scores.",
    )
    parser.add_argument(
        "--require-quality-gate",
        action="store_true",
        help="Exit nonzero when the supplied narrative-quality policy is not passed.",
    )
    args = parser.parse_args()
    asyncio.run(
        run_cli(
            args.input,
            args.output,
            policy_path=args.policy,
            require_quality_gate=args.require_quality_gate,
        )
    )


if __name__ == "__main__":
    main()
