"""Offline evaluation for versioned autonomous-driving triage datasets.

Deterministic routing is scored against controlled synthetic or human-reviewed
labels. Narrative quality is deliberately evaluated separately and cannot change a
route, root-cause finding, or rule activation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.models import FailureFamily, ScenarioRecord
from app.scenarios.repository import ScenarioRepository
from app.services.evidence import EvidenceExtractor

FAMILIES = tuple(family.value for family in FailureFamily)
LabelSource = Literal["synthetic_controlled", "human_review"]


class LabelRecord(BaseModel):
    """One independently versioned expected routing label."""

    scenario_id: str
    primary_family: FailureFamily
    reviewer_id: str | None = None


class LabelManifest(BaseModel):
    dataset_name: str
    dataset_version: str
    label_source: LabelSource
    labels: list[LabelRecord]

    @model_validator(mode="after")
    def reject_duplicate_scenario_labels(self) -> LabelManifest:
        scenario_ids = [label.scenario_id for label in self.labels]
        if len(scenario_ids) != len(set(scenario_ids)):
            raise ValueError("A label manifest may contain only one label per scenario_id")
        return self


class DatasetManifest(BaseModel):
    dataset_name: str
    dataset_version: str
    label_source: LabelSource
    scenario_count: int
    labeled_case_count: int
    unlabeled_scenario_ids: list[str] = Field(default_factory=list)
    scenario_content_sha256: str
    labels_sha256: str
    dataset_sha256: str


class ConfidenceInterval(BaseModel):
    method: Literal["wilson_95"] = "wilson_95"
    lower: float
    upper: float
    successes: int
    trials: int


class FamilyMetrics(BaseModel):
    support: int
    predicted: int
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    precision_ci_95: ConfidenceInterval
    recall_ci_95: ConfidenceInterval


class CalibrationBin(BaseModel):
    lower: float
    upper: float
    count: int
    average_confidence: float | None = None
    empirical_accuracy: float | None = None


class RoutingEvaluation(BaseModel):
    labeled_cases: int
    correct: int
    accuracy: float
    accuracy_ci_95: ConfidenceInterval
    confusion_matrix: dict[str, dict[str, int]]
    by_family: dict[str, FamilyMetrics]
    brier_score: float | None = None
    expected_calibration_error: float | None = None
    calibration_bins: list[CalibrationBin] = Field(default_factory=list)


class SafetyBoundaryEvaluation(BaseModel):
    human_review_rate: float
    automatic_rule_activations: int
    scored_component: str
    llm_decision_authority: Literal["none"] = "none"


class EvaluationReport(BaseModel):
    schema_version: Literal["2026-12-17"] = "2026-12-17"
    generated_at: str
    dataset: DatasetManifest
    routing: RoutingEvaluation
    safety_boundary: SafetyBoundaryEvaluation
    severity_distribution: dict[str, int]
    statistical_notes: dict[str, str | int | float]
    evaluation_duration_ms: float


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def load_label_manifest(path: Path) -> LabelManifest:
    """Load a reviewed label file without accepting free-form runtime labels."""

    return LabelManifest.model_validate_json(path.read_text(encoding="utf-8"))


def scenario_labels(scenarios: list[ScenarioRecord]) -> LabelManifest:
    """Build the controlled-label manifest emitted with the synthetic generator."""

    return LabelManifest(
        dataset_name="metadrive-controlled-disengagements",
        dataset_version="generator-v1",
        label_source="synthetic_controlled",
        labels=[
            LabelRecord(scenario_id=scenario.id, primary_family=scenario.labels["primary_failure"])
            for scenario in scenarios
            if scenario.labels.get("primary_failure") in FAMILIES
        ],
    )


def build_dataset_manifest(
    scenarios: list[ScenarioRecord], label_manifest: LabelManifest
) -> DatasetManifest:
    labels_by_id = {label.scenario_id: label.primary_family.value for label in label_manifest.labels}
    scenario_payloads = {
        scenario.id: scenario.model_dump(mode="json") for scenario in sorted(scenarios, key=lambda item: item.id)
    }
    label_payloads = [label.model_dump(mode="json") for label in label_manifest.labels]
    scenario_hash = sha256_json(scenario_payloads)
    labels_hash = sha256_json(label_payloads)
    return DatasetManifest(
        dataset_name=label_manifest.dataset_name,
        dataset_version=label_manifest.dataset_version,
        label_source=label_manifest.label_source,
        scenario_count=len(scenarios),
        labeled_case_count=sum(scenario.id in labels_by_id for scenario in scenarios),
        unlabeled_scenario_ids=sorted(
            scenario.id for scenario in scenarios if scenario.id not in labels_by_id
        ),
        scenario_content_sha256=scenario_hash,
        labels_sha256=labels_hash,
        dataset_sha256=sha256_json(
            {
                "dataset_name": label_manifest.dataset_name,
                "dataset_version": label_manifest.dataset_version,
                "label_source": label_manifest.label_source,
                "scenario_content_sha256": scenario_hash,
                "labels_sha256": labels_hash,
            }
        ),
    )


def wilson_interval(successes: int, trials: int, z: float = 1.96) -> ConfidenceInterval:
    if trials == 0:
        return ConfidenceInterval(lower=0.0, upper=1.0, successes=0, trials=0)
    proportion = successes / trials
    denominator = 1 + z**2 / trials
    centre = (proportion + z**2 / (2 * trials)) / denominator
    margin = z * math.sqrt((proportion * (1 - proportion) + z**2 / (4 * trials)) / trials)
    return ConfidenceInterval(
        lower=round(max(0.0, centre - margin / denominator), 4),
        upper=round(min(1.0, centre + margin / denominator), 4),
        successes=successes,
        trials=trials,
    )


def confidence_calibration(observations: list[tuple[float, bool]]) -> tuple[float | None, float | None, list[CalibrationBin]]:
    if not observations:
        return None, None, []
    buckets: list[list[tuple[float, bool]]] = [[] for _ in range(5)]
    for confidence, correct in observations:
        buckets[min(4, int(max(0.0, min(0.999999, confidence)) * 5))].append(
            (confidence, correct)
        )
    bins: list[CalibrationBin] = []
    ece = 0.0
    for index, bucket in enumerate(buckets):
        lower = index / 5
        upper = (index + 1) / 5
        if not bucket:
            bins.append(CalibrationBin(lower=lower, upper=upper, count=0))
            continue
        average_confidence = sum(value for value, _ in bucket) / len(bucket)
        accuracy = sum(correct for _, correct in bucket) / len(bucket)
        ece += len(bucket) / len(observations) * abs(accuracy - average_confidence)
        bins.append(
            CalibrationBin(
                lower=lower,
                upper=upper,
                count=len(bucket),
                average_confidence=round(average_confidence, 4),
                empirical_accuracy=round(accuracy, 4),
            )
        )
    brier = sum((confidence - int(correct)) ** 2 for confidence, correct in observations) / len(
        observations
    )
    return round(brier, 4), round(ece, 4), bins


def evaluate_scenarios(
    scenarios: list[ScenarioRecord],
    extractor: EvidenceExtractor | None = None,
    label_manifest: LabelManifest | None = None,
) -> dict[str, Any]:
    """Evaluate only deterministic routing; labels remain explicit and versioned."""

    extractor = extractor or EvidenceExtractor()
    label_manifest = label_manifest or scenario_labels(scenarios)
    started = time.perf_counter()
    expected_by_id = {label.scenario_id: label.primary_family.value for label in label_manifest.labels}
    dataset = build_dataset_manifest(scenarios, label_manifest)
    confusion = {expected: {predicted: 0 for predicted in FAMILIES} for expected in FAMILIES}
    predictions = {family: 0 for family in FAMILIES}
    severity_distribution: dict[str, int] = {}
    observations: list[tuple[float, bool]] = []
    correct = 0

    for scenario in scenarios:
        result = extractor.extract(scenario)
        predicted = result.primary_family.value
        severity_distribution[result.severity] = severity_distribution.get(result.severity, 0) + 1
        expected = expected_by_id.get(scenario.id)
        if expected not in FAMILIES:
            continue
        predictions[predicted] += 1
        confusion[expected][predicted] += 1
        is_correct = expected == predicted
        correct += int(is_correct)
        observations.append((result.confidence, is_correct))

    labeled_cases = len(observations)
    by_family: dict[str, FamilyMetrics] = {}
    for family in FAMILIES:
        true_positives = confusion[family][family]
        support = sum(confusion[family].values())
        false_positives = predictions[family] - true_positives
        false_negatives = support - true_positives
        by_family[family] = FamilyMetrics(
            support=support,
            predicted=predictions[family],
            true_positives=true_positives,
            false_positives=false_positives,
            false_negatives=false_negatives,
            precision=round(true_positives / predictions[family], 4) if predictions[family] else 0.0,
            recall=round(true_positives / support, 4) if support else 0.0,
            precision_ci_95=wilson_interval(true_positives, predictions[family]),
            recall_ci_95=wilson_interval(true_positives, support),
        )

    brier_score, expected_calibration_error, calibration_bins = confidence_calibration(observations)
    report = EvaluationReport(
        generated_at=datetime.now(UTC).isoformat(),
        dataset=dataset,
        routing=RoutingEvaluation(
            labeled_cases=labeled_cases,
            correct=correct,
            accuracy=round(correct / labeled_cases, 4) if labeled_cases else 0.0,
            accuracy_ci_95=wilson_interval(correct, labeled_cases),
            confusion_matrix=confusion,
            by_family=by_family,
            brier_score=brier_score,
            expected_calibration_error=expected_calibration_error,
            calibration_bins=calibration_bins,
        ),
        safety_boundary=SafetyBoundaryEvaluation(
            human_review_rate=1.0 if labeled_cases else 0.0,
            automatic_rule_activations=0,
            scored_component="deterministic evidence routing only",
        ),
        severity_distribution=severity_distribution,
        statistical_notes={
            "confidence_interval": "Wilson 95% binomial interval; do not treat small-support estimates as release evidence.",
            "label_source": label_manifest.label_source,
            "minimum_family_support": min((metrics.support for metrics in by_family.values()), default=0),
            "false_positive_definition": "Predicted family differs from the expected dataset label.",
        },
        evaluation_duration_ms=round((time.perf_counter() - started) * 1000, 2),
    )
    return report.model_dump(mode="json")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate deterministic triage routing on a versioned corpus")
    parser.add_argument("--input", type=Path, required=True, help="Directory containing scenario-*.json")
    parser.add_argument("--labels", type=Path, help="Reviewed label-manifest JSON; defaults to controlled synthetic labels")
    parser.add_argument("--output", type=Path, default=Path("data/runtime/evaluations/latest.json"))
    args = parser.parse_args()

    scenarios = ScenarioRepository(args.input).all()
    labels = load_label_manifest(args.labels) if args.labels else None
    report = evaluate_scenarios(scenarios, label_manifest=labels)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
