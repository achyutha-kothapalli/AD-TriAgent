import asyncio

from app.models import EvidenceItem
from app.narrative_evaluation import (
    HumanNarrativeLabel,
    NarrativeJudgeAssessment,
    NarrativeJudgeCandidate,
    NarrativeJudgeManifest,
    evaluate_narratives,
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
    assert report.assessments["two"].flags == ["no_actionable_direction"]
    assert "cannot change triage" in report.decision_boundary
