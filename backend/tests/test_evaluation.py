import pytest
from pydantic import ValidationError

from app.evaluation import LabelManifest, LabelRecord, evaluate_scenarios
from app.models import FailureFamily, ReplayFrame, ScenarioRecord, VehicleState
from app.services.evidence import EvidenceExtractor, EvidenceResult


def evaluation_scenario(scenario_id: str = "scenario-test") -> ScenarioRecord:
    return ScenarioRecord(
        id=scenario_id,
        title="Evaluation test",
        source="metadrive_procedural",
        metadata={},
        event_frame=0,
        frames=[
            ReplayFrame(
                index=0,
                timestamp_s=0.0,
                ego=VehicleState(id="ego", x=0.0, y=0.0),
                metrics={
                    "ttc_s": 10.0,
                    "perception_confidence": 0.1,
                    "localization_error_m": 2.1,
                    "prediction_divergence": 0.1,
                    "lane_deviation_m": 0.0,
                    "jerk_mps3": 0.0,
                    "compliance_risk": 0.0,
                    "system_health_risk": 0.0,
                    "handover_risk": 0.0,
                },
            )
        ],
        labels={"primary_failure": FailureFamily.PERCEPTION_LOCALIZATION.value},
    )


def test_evaluation_reports_routing_and_safety_boundary() -> None:
    scenario = evaluation_scenario()

    report = evaluate_scenarios([scenario], EvidenceExtractor())

    assert report["routing"]["accuracy"] == 1.0
    assert report["safety_boundary"]["human_review_rate"] == 1.0
    assert report["safety_boundary"]["automatic_rule_activations"] == 0
    assert report["dataset"]["label_source"] == "synthetic_controlled"
    assert report["routing"]["accuracy_ci_95"]["method"] == "wilson_95"


class StaticExtractor:
    def __init__(self, results: list[EvidenceResult]) -> None:
        self.results = iter(results)

    def extract(self, _: ScenarioRecord) -> EvidenceResult:
        return next(self.results)


def test_evaluation_uses_versioned_human_labels_and_reports_false_positives() -> None:
    scenarios = [evaluation_scenario("scenario-one"), evaluation_scenario("scenario-two")]
    labels = LabelManifest(
        dataset_name="reviewed-disengagements",
        dataset_version="2026-12-17",
        label_source="human_review",
        labels=[
            LabelRecord(
                scenario_id="scenario-one",
                primary_family=FailureFamily.PERCEPTION_LOCALIZATION,
                reviewer_id="reviewer-1",
            ),
            LabelRecord(
                scenario_id="scenario-two",
                primary_family=FailureFamily.PREDICTION_INTERACTION,
                reviewer_id="reviewer-2",
            ),
        ],
    )
    extractor = StaticExtractor(
        [
            EvidenceResult(
                FailureFamily.PERCEPTION_LOCALIZATION,
                "P1",
                0.8,
                [],
                [],
            ),
            EvidenceResult(FailureFamily.PERCEPTION_LOCALIZATION, "P2", 0.6, [], []),
        ]
    )

    report = evaluate_scenarios(scenarios, extractor, labels)  # type: ignore[arg-type]

    perception = report["routing"]["by_family"]["perception_localization"]
    prediction = report["routing"]["by_family"]["prediction_interaction"]
    assert report["dataset"]["dataset_name"] == "reviewed-disengagements"
    assert report["dataset"]["label_source"] == "human_review"
    assert len(report["dataset"]["dataset_sha256"]) == 64
    assert report["routing"]["accuracy"] == 0.5
    assert perception["false_positives"] == 1
    assert prediction["false_negatives"] == 1
    assert report["routing"]["brier_score"] == 0.2
    assert report["routing"]["expected_calibration_error"] == 0.4


def test_label_manifest_rejects_multiple_labels_for_one_scenario() -> None:
    with pytest.raises(ValidationError, match="only one label"):
        LabelManifest(
            dataset_name="reviewed-disengagements",
            dataset_version="v1",
            label_source="human_review",
            labels=[
                LabelRecord(
                    scenario_id="scenario-one",
                    primary_family=FailureFamily.PERCEPTION_LOCALIZATION,
                ),
                LabelRecord(
                    scenario_id="scenario-one",
                    primary_family=FailureFamily.PREDICTION_INTERACTION,
                ),
            ],
        )
