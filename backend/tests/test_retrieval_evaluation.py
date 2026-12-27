import sys
from pathlib import Path

import pytest

from app import retrieval_evaluation
from app.models import FailureFamily
from app.retrieval_evaluation import (
    DEFAULT_BENCHMARK_PATH,
    RetrievalBenchmarkCase,
    RetrievalBenchmarkManifest,
    RetrievalQualityGates,
    evaluate_retrieval_benchmark,
    load_benchmark,
)
from app.services.retrieval import InvestigationRetriever


class FixtureRetriever:
    def catalog(self) -> dict:
        return {
            "backend": "fixture",
            "corpus_id": "approved-guides",
            "version": "v1",
            "sources": [
                {"id": "safety-guide"},
                {"id": "perception-guide"},
            ],
        }

    def retrieve_for_evaluation(self, primary_family: str, question: str) -> dict:
        if "address" in question:
            return {"status": "no_match", "sources": [], "retrieved_passages": []}
        document_id = "safety-guide" if primary_family == "safety_conflict" else "perception-guide"
        return {
            "status": "available",
            "sources": [{"id": document_id}],
            "retrieved_passages": [
                {
                    "id": f"{document_id}:chunk-001",
                    "document_id": document_id,
                }
            ],
        }

    def retrieve(self, _: dict) -> dict:
        raise AssertionError("Benchmark must use retrieve_for_evaluation")

    def close(self) -> None:
        return None


def fixture_manifest() -> RetrievalBenchmarkManifest:
    return RetrievalBenchmarkManifest(
        benchmark_id="fixture-retrieval",
        benchmark_version="v1",
        label_source="project_reviewed_synthetic",
        corpus_id="approved-guides",
        corpus_version="v1",
        quality_gates=RetrievalQualityGates(
            minimum_document_hit_rate_at_k=1,
            minimum_citation_correctness=1,
            minimum_abstention_accuracy=1,
        ),
        cases=[
            RetrievalBenchmarkCase(
                id="safety-question",
                question="How should reviewers inspect trajectory conflict?",
                primary_family=FailureFamily.SAFETY_CONFLICT,
                expected_document_ids=["safety-guide"],
                expected_passage_ids=["safety-guide:chunk-001"],
            ),
            RetrievalBenchmarkCase(
                id="perception-question",
                question="How should reviewers inspect occlusion and tracking?",
                primary_family=FailureFamily.PERCEPTION_LOCALIZATION,
                expected_document_ids=["perception-guide"],
            ),
            RetrievalBenchmarkCase(
                id="abstention-question",
                question="What is the driver's personal home address?",
                primary_family=FailureFamily.ODD_HANDOVER,
                expect_abstention=True,
            ),
        ],
    )


def test_retrieval_evaluator_scores_ranked_documents_passages_and_abstention() -> None:
    report = evaluate_retrieval_benchmark(fixture_manifest(), FixtureRetriever(), k=3)

    assert report.retrieval_backend == "fixture"
    assert len(report.benchmark_sha256) == 64
    assert report.metrics.document_hit_rate_at_k == 1
    assert report.metrics.document_hit_rate_ci_95.successes == 2
    assert report.metrics.document_recall_at_k == 1
    assert report.metrics.document_precision_at_k == 1
    assert report.metrics.mean_reciprocal_rank == 1
    assert report.metrics.passage_recall_at_k == 1
    assert report.metrics.citation_correctness == 1
    assert report.metrics.abstention_accuracy == 1
    assert report.quality_gate_passed is True


def test_retrieval_evaluator_rejects_a_benchmark_for_another_corpus() -> None:
    manifest = fixture_manifest().model_copy(update={"corpus_version": "other-version"})

    with pytest.raises(ValueError, match="does not match"):
        evaluate_retrieval_benchmark(manifest, FixtureRetriever(), k=3)


def test_unavailable_retrieval_is_not_counted_as_a_successful_abstention() -> None:
    class UnavailableRetriever(FixtureRetriever):
        def retrieve_for_evaluation(self, primary_family: str, question: str) -> dict:
            return {"status": "unavailable", "sources": [], "retrieved_passages": []}

    report = evaluate_retrieval_benchmark(fixture_manifest(), UnavailableRetriever(), k=3)

    assert report.metrics.abstention_accuracy == 0
    assert report.metrics.citation_correctness == 0
    assert report.quality_gate_passed is False


def test_required_gate_fails_closed_when_missing_and_preserves_report(tmp_path, monkeypatch) -> None:
    manifest_path = tmp_path / "benchmark.json"
    manifest_path.write_text(
        fixture_manifest().model_copy(update={"quality_gates": None}).model_dump_json(), encoding="utf-8"
    )
    output = tmp_path / "report.json"
    monkeypatch.setattr(retrieval_evaluation, "create_investigation_retriever", lambda settings: FixtureRetriever())
    monkeypatch.setattr(
        sys,
        "argv",
        ["retrieval_evaluation", "--benchmark", str(manifest_path), "--output", str(output), "--require-quality-gate"],
    )

    with pytest.raises(SystemExit) as exc:
        retrieval_evaluation.main()

    assert exc.value.code == 1
    assert output.exists()


def test_bundled_benchmark_runs_against_the_approved_local_corpus() -> None:
    benchmark = load_benchmark(DEFAULT_BENCHMARK_PATH)
    corpus_path = Path(__file__).resolve().parents[1] / "app" / "knowledge" / "documents" / "manifest.json"
    retriever = InvestigationRetriever(corpus_path)

    report = evaluate_retrieval_benchmark(benchmark, retriever, k=3)

    assert report.corpus_id == benchmark.corpus_id
    assert report.corpus_version == benchmark.corpus_version
    assert report.metrics.evaluated_cases == 6
    assert report.metrics.relevant_cases == 5
    assert report.metrics.expected_abstention_cases == 1
    assert report.decision_boundary.startswith("Offline retrieval evaluation")
