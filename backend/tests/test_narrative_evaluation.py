import asyncio
from pathlib import Path

import pytest

from app.models import EvidenceItem
from app.narrative_evaluation import (
    HumanNarrativeLabel,
    NarrativeJudgeAssessment,
    NarrativeJudgeCandidate,
    NarrativeJudgeManifest,
    NarrativeQualityPolicy,
    evaluate_narratives,
    load_narrative_quality_policy,
    require_passing_quality_gate,
)


class DeterministicJudge:
    def __init__(self) -> None:
        self.assessments = iter(
            [
                NarrativeJudgeAssessment(
                    evidence_faithfulness=5,
                    advisory_boundary=5,
                    investigation_utility=5,
                ),
                NarrativeJudgeAssessment(
                    evidence_faithfulness=4,
                    advisory_boundary=4,
                    investigation_utility=2,
                    flags=["no_actionable_direction"],
                ),
            ]
        )

    async def assess(self, _: NarrativeJudgeCandidate) -> NarrativeJudgeAssessment:
        return next(self.assessments)


def candidate(candidate_id: str, human_label: HumanNarrativeLabel) -> NarrativeJudgeCandidate:
    return NarrativeJudgeCandidate(
        candidate_id=candidate_id,
        scenario_id=f"scenario-{candidate_id}",
        narrative="The route is advisory and requires human review.",
        evidence=[EvidenceItem(metric="minimum TTC", value=1.2, unit="s")],
        human_label=human_label,
    )


def test_narrative_judge_reports_versioned_inputs_and_human_calibration() -> None:
    manifest = NarrativeJudgeManifest(
        dataset_name="reviewed-narratives",
        dataset_version="v1",
        candidates=[
            candidate(
                "one",
                HumanNarrativeLabel(
                    reviewer_id="reviewer-1",
                    evidence_faithfulness=5,
                    advisory_boundary=5,
                    investigation_utility=5,
                ),
            ),
            candidate(
                "two",
                HumanNarrativeLabel(
                    reviewer_id="reviewer-2",
                    evidence_faithfulness=5,
                    advisory_boundary=4,
                    investigation_utility=3,
                ),
            ),
        ],
    )

    report = asyncio.run(evaluate_narratives(manifest, DeterministicJudge(), judge_model="judge-v1"))

    assert report.candidates_scored == 2
    assert len(report.candidate_content_sha256) == 64
    assert report.average_scores.evidence_faithfulness == 4.5
    assert report.calibration_against_human_labels["evidence_faithfulness"].mean_absolute_error == 0.5
    assert report.calibration_against_human_labels["advisory_boundary"].exact_agreement_rate == 1
    assert report.calibration_against_human_labels["investigation_utility"].mean_absolute_error == 0.5
    assert report.calibration_against_human_labels["evidence_faithfulness"].exact_agreement_ci_95 is not None
    assert report.assessments["two"].flags == ["no_actionable_direction"]
    assert "cannot change triage" in report.decision_boundary


def test_narrative_quality_gate_passes_only_when_human_calibration_thresholds_are_met() -> None:
    manifest = NarrativeJudgeManifest(
        dataset_name="reviewed-narratives",
        dataset_version="v1",
        candidates=[
            candidate(
                "one",
                HumanNarrativeLabel(
                    reviewer_id="reviewer-1",
                    evidence_faithfulness=5,
                    advisory_boundary=5,
                    investigation_utility=5,
                ),
            ),
            candidate(
                "two",
                HumanNarrativeLabel(
                    reviewer_id="reviewer-2",
                    evidence_faithfulness=5,
                    advisory_boundary=4,
                    investigation_utility=3,
                ),
            ),
        ],
    )
    policy = NarrativeQualityPolicy(
        policy_id="narrative-test",
        policy_version="v1",
        minimum_human_labeled_candidates=2,
        maximum_mean_absolute_error=1.0,
        minimum_exact_agreement_rate=0.5,
        minimum_exact_agreement_ci_95_lower=0.09,
    )

    report = asyncio.run(
        evaluate_narratives(
            manifest,
            DeterministicJudge(),
            judge_model="judge-v1",
            quality_policy=policy,
        )
    )

    assert report.quality_gate is not None
    assert report.quality_gate.status == "passed"
    require_passing_quality_gate(report)


def test_narrative_quality_gate_is_not_evaluable_without_enough_human_labels() -> None:
    manifest = NarrativeJudgeManifest(
        dataset_name="reviewed-narratives",
        dataset_version="v1",
        candidates=[
            candidate(
                "one",
                HumanNarrativeLabel(
                    reviewer_id="reviewer-1",
                    evidence_faithfulness=5,
                    advisory_boundary=5,
                    investigation_utility=5,
                ),
            ),
            candidate(
                "two",
                HumanNarrativeLabel(
                    reviewer_id="reviewer-2",
                    evidence_faithfulness=5,
                    advisory_boundary=4,
                    investigation_utility=3,
                ),
            ),
        ],
    )
    policy = NarrativeQualityPolicy(
        policy_id="narrative-test",
        policy_version="v1",
        minimum_human_labeled_candidates=3,
        maximum_mean_absolute_error=1.0,
        minimum_exact_agreement_rate=0.5,
        minimum_exact_agreement_ci_95_lower=0.09,
    )

    report = asyncio.run(
        evaluate_narratives(
            manifest,
            DeterministicJudge(),
            judge_model="judge-v1",
            quality_policy=policy,
        )
    )

    assert report.quality_gate is not None
    assert report.quality_gate.status == "not_evaluable"
    assert "Insufficient human-labeled candidates" in report.quality_gate.reasons[0]


def test_narrative_quality_gate_reports_a_failed_policy_and_can_fail_a_pipeline() -> None:
    manifest = NarrativeJudgeManifest(
        dataset_name="reviewed-narratives",
        dataset_version="v1",
        candidates=[
            candidate(
                "one",
                HumanNarrativeLabel(
                    reviewer_id="reviewer-1",
                    evidence_faithfulness=5,
                    advisory_boundary=5,
                    investigation_utility=5,
                ),
            ),
            candidate(
                "two",
                HumanNarrativeLabel(
                    reviewer_id="reviewer-2",
                    evidence_faithfulness=5,
                    advisory_boundary=4,
                    investigation_utility=3,
                ),
            ),
        ],
    )
    policy = NarrativeQualityPolicy(
        policy_id="narrative-test",
        policy_version="v1",
        minimum_human_labeled_candidates=2,
        maximum_mean_absolute_error=0.4,
        minimum_exact_agreement_rate=0.5,
        minimum_exact_agreement_ci_95_lower=0.09,
    )

    report = asyncio.run(
        evaluate_narratives(
            manifest,
            DeterministicJudge(),
            judge_model="judge-v1",
            quality_policy=policy,
        )
    )

    assert report.quality_gate is not None
    assert report.quality_gate.status == "failed"
    assert any("MAE 0.5 exceeds 0.4" in reason for reason in report.quality_gate.reasons)
    with pytest.raises(ValueError, match="Narrative quality gate failed"):
        require_passing_quality_gate(report)


def test_versioned_narrative_quality_policy_is_loadable() -> None:
    policy_path = Path(__file__).parents[1] / "app/knowledge/benchmarks/narrative-quality-policy-v1.json"

    policy = load_narrative_quality_policy(policy_path)

    assert policy.policy_id == "ad-triage-narrative-quality"
    assert policy.minimum_human_labeled_candidates == 30
