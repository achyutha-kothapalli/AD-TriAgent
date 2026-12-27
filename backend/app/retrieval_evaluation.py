"""Offline evaluation of cited investigation-guidance retrieval.

The benchmark uses reviewer-written questions and approved-corpus labels. It is
never invoked by the FastAPI route or LangGraph workflow and cannot influence a
triage route, root-cause finding, or rule lifecycle.
"""

from __future__ import annotations

import argparse
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.config import Settings
from app.evaluation import ConfidenceInterval, canonical_json, wilson_interval
from app.models import FailureFamily
from app.services.retrieval import GuidanceRetriever, create_investigation_retriever

LabelSource = Literal["project_reviewed_synthetic", "human_review"]
DEFAULT_BENCHMARK_PATH = Path(__file__).parent / "knowledge" / "benchmarks" / "retrieval-v1.json"


class RetrievalBenchmarkCase(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,63}$")
    question: str = Field(min_length=8, max_length=1000)
    primary_family: FailureFamily
    expected_document_ids: list[str] = Field(default_factory=list)
    expected_passage_ids: list[str] = Field(default_factory=list)
    expect_abstention: bool = False

    @model_validator(mode="after")
    def validate_expected_labels(self) -> RetrievalBenchmarkCase:
        if self.expect_abstention and (self.expected_document_ids or self.expected_passage_ids):
            raise ValueError("Abstention cases cannot include expected document or passage labels")
        if not self.expect_abstention and not self.expected_document_ids:
            raise ValueError("Retrieval cases require at least one expected document label")
        passage_document_ids = {
            passage_id.split(":chunk-", maxsplit=1)[0] for passage_id in self.expected_passage_ids
        }
        if any(":chunk-" not in passage_id for passage_id in self.expected_passage_ids):
            raise ValueError("Expected passage labels must use the stable '<document>:chunk-<ordinal>' ID")
        if not passage_document_ids.issubset(self.expected_document_ids):
            raise ValueError("Expected passage labels must belong to an expected document")
        return self


class RetrievalQualityGates(BaseModel):
    minimum_document_hit_rate_at_k: float | None = Field(default=None, ge=0, le=1)
    minimum_citation_correctness: float | None = Field(default=None, ge=0, le=1)
    minimum_abstention_accuracy: float | None = Field(default=None, ge=0, le=1)


class RetrievalBenchmarkManifest(BaseModel):
    benchmark_id: str
    benchmark_version: str
    label_source: LabelSource
    corpus_id: str
    corpus_version: str
    cases: list[RetrievalBenchmarkCase] = Field(min_length=1)
    quality_gates: RetrievalQualityGates | None = None

    @model_validator(mode="after")
    def reject_duplicate_case_ids(self) -> RetrievalBenchmarkManifest:
        case_ids = [case.id for case in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("A retrieval benchmark may contain only one entry per case ID")
        return self


class RetrievalCaseResult(BaseModel):
    case_id: str
    expected_document_ids: list[str]
    expected_passage_ids: list[str]
    retrieved_document_ids: list[str]
    retrieved_passage_ids: list[str]
    first_relevant_document_rank: int | None = None
    document_recall_at_k: float | None = None
    document_precision_at_k: float | None = None
    passage_recall_at_k: float | None = None
    citation_correct: bool
    expected_abstention: bool
    abstained: bool


class RetrievalMetrics(BaseModel):
    k: int
    evaluated_cases: int
    relevant_cases: int
    document_hit_rate_at_k: float | None = None
    document_hit_rate_ci_95: ConfidenceInterval
    document_recall_at_k: float | None = None
    document_precision_at_k: float | None = None
    mean_reciprocal_rank: float | None = None
    labeled_passage_cases: int
    passage_recall_at_k: float | None = None
    citation_correctness: float
    expected_abstention_cases: int
    abstention_accuracy: float | None = None


class RetrievalEvaluationReport(BaseModel):
    schema_version: Literal["2026-12-17"] = "2026-12-17"
    generated_at: str
    benchmark_id: str
    benchmark_version: str
    label_source: LabelSource
    benchmark_sha256: str
    corpus_id: str
    corpus_version: str
    retrieval_backend: str
    metrics: RetrievalMetrics
    quality_gate_passed: bool | None = None
    quality_gate_failures: list[str] = Field(default_factory=list)
    decision_boundary: str = (
        "Offline retrieval evaluation only; results cannot change deterministic routing, root-cause "
        "findings, case status, rule mining, rule testing, or rule activation."
    )
    cases: list[RetrievalCaseResult]


def load_benchmark(path: Path) -> RetrievalBenchmarkManifest:
    return RetrievalBenchmarkManifest.model_validate_json(path.read_text(encoding="utf-8"))


def benchmark_hash(manifest: RetrievalBenchmarkManifest) -> str:
    payload = manifest.model_dump(mode="json")
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def evaluate_retrieval_benchmark(
    manifest: RetrievalBenchmarkManifest,
    retriever: GuidanceRetriever,
    *,
    k: int,
) -> RetrievalEvaluationReport:
    """Measure ranked approved-corpus retrieval against versioned relevance labels."""

    if k < 1:
        raise ValueError("k must be at least one")
    catalog = retriever.catalog()
    corpus_id = str(catalog.get("corpus_id", ""))
    corpus_version = str(catalog.get("version", ""))
    if corpus_id != manifest.corpus_id or corpus_version != manifest.corpus_version:
        raise ValueError("Benchmark corpus ID/version does not match the active retriever corpus")
    known_documents = {str(source["id"]) for source in catalog.get("sources", [])}
    for case in manifest.cases:
        unknown = set(case.expected_document_ids).difference(known_documents)
        if unknown:
            raise ValueError(f"Benchmark case {case.id} labels unknown documents: {sorted(unknown)}")

    case_results: list[RetrievalCaseResult] = []
    hits: list[bool] = []
    recalls: list[float] = []
    precisions: list[float] = []
    reciprocal_ranks: list[float] = []
    passage_recalls: list[float] = []
    citation_results: list[bool] = []
    abstention_results: list[bool] = []
    for case in manifest.cases:
        guidance = retriever.retrieve_for_evaluation(case.primary_family.value, case.question)
        retrieved_documents = [str(source["id"]) for source in guidance.get("sources", [])][:k]
        passages = guidance.get("retrieved_passages", [])[:k]
        retrieved_passages = [str(passage.get("id", "")) for passage in passages]
        cited_sources = set(retrieved_documents)
        status = guidance.get("status")
        citation_links_valid = all(
            str(passage.get("document_id", "")) in cited_sources
            and str(passage.get("id", "")).startswith(f"{passage.get('document_id', '')}:chunk-")
            for passage in passages
        )
        # Empty evidence is valid only for an intentional, empty no-match.
        # Infrastructure outages and an empty "available" result must not
        # inflate citation or abstention scores.
        abstained = status == "no_match" and not retrieved_documents and not passages
        citation_correct = abstained or (
            status == "available" and bool(retrieved_documents) and bool(passages) and citation_links_valid
        )
        citation_results.append(citation_correct)
        if case.expect_abstention:
            abstention_results.append(abstained)
            case_results.append(
                RetrievalCaseResult(
                    case_id=case.id,
                    expected_document_ids=[],
                    expected_passage_ids=[],
                    retrieved_document_ids=retrieved_documents,
                    retrieved_passage_ids=retrieved_passages,
                    citation_correct=citation_correct,
                    expected_abstention=True,
                    abstained=abstained,
                )
            )
            continue

        expected_documents = set(case.expected_document_ids)
        relevant_positions = [
            index for index, document_id in enumerate(retrieved_documents, start=1) if document_id in expected_documents
        ]
        first_rank = relevant_positions[0] if relevant_positions else None
        relevant_documents = set(retrieved_documents).intersection(expected_documents)
        hit = bool(relevant_documents)
        document_recall = len(relevant_documents) / len(expected_documents)
        document_precision = len(relevant_documents) / len(retrieved_documents) if retrieved_documents else 0.0
        expected_passages = set(case.expected_passage_ids)
        passage_recall = (
            len(set(retrieved_passages).intersection(expected_passages)) / len(expected_passages)
            if expected_passages
            else None
        )
        hits.append(hit)
        recalls.append(document_recall)
        precisions.append(document_precision)
        reciprocal_ranks.append(1 / first_rank if first_rank else 0.0)
        if passage_recall is not None:
            passage_recalls.append(passage_recall)
        case_results.append(
            RetrievalCaseResult(
                case_id=case.id,
                expected_document_ids=case.expected_document_ids,
                expected_passage_ids=case.expected_passage_ids,
                retrieved_document_ids=retrieved_documents,
                retrieved_passage_ids=retrieved_passages,
                first_relevant_document_rank=first_rank,
                document_recall_at_k=round(document_recall, 4),
                document_precision_at_k=round(document_precision, 4),
                passage_recall_at_k=round(passage_recall, 4) if passage_recall is not None else None,
                citation_correct=citation_correct,
                expected_abstention=False,
                abstained=abstained,
            )
        )

    metrics = RetrievalMetrics(
        k=k,
        evaluated_cases=len(case_results),
        relevant_cases=len(hits),
        document_hit_rate_at_k=round(sum(hits) / len(hits), 4) if hits else None,
        document_hit_rate_ci_95=wilson_interval(sum(hits), len(hits)),
        document_recall_at_k=round(sum(recalls) / len(recalls), 4) if recalls else None,
        document_precision_at_k=round(sum(precisions) / len(precisions), 4) if precisions else None,
        mean_reciprocal_rank=round(sum(reciprocal_ranks) / len(reciprocal_ranks), 4)
        if reciprocal_ranks
        else None,
        labeled_passage_cases=len(passage_recalls),
        passage_recall_at_k=round(sum(passage_recalls) / len(passage_recalls), 4)
        if passage_recalls
        else None,
        citation_correctness=round(sum(citation_results) / len(citation_results), 4),
        expected_abstention_cases=len(abstention_results),
        abstention_accuracy=round(sum(abstention_results) / len(abstention_results), 4)
        if abstention_results
        else None,
    )
    failures = quality_gate_failures(metrics, manifest.quality_gates)
    return RetrievalEvaluationReport(
        generated_at=datetime.now(UTC).isoformat(),
        benchmark_id=manifest.benchmark_id,
        benchmark_version=manifest.benchmark_version,
        label_source=manifest.label_source,
        benchmark_sha256=benchmark_hash(manifest),
        corpus_id=corpus_id,
        corpus_version=corpus_version,
        retrieval_backend=str(catalog.get("backend", "unknown")),
        metrics=metrics,
        quality_gate_passed=not failures if manifest.quality_gates else None,
        quality_gate_failures=failures,
        cases=case_results,
    )


def quality_gate_failures(
    metrics: RetrievalMetrics, gates: RetrievalQualityGates | None
) -> list[str]:
    if gates is None:
        return []
    checks = [
        ("document_hit_rate_at_k", metrics.document_hit_rate_at_k, gates.minimum_document_hit_rate_at_k),
        ("citation_correctness", metrics.citation_correctness, gates.minimum_citation_correctness),
        ("abstention_accuracy", metrics.abstention_accuracy, gates.minimum_abstention_accuracy),
    ]
    return [
        f"{name}={value} is below required minimum {minimum}"
        for name, value, minimum in checks
        if minimum is not None and (value is None or value < minimum)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate cited investigation-guidance retrieval")
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK_PATH)
    parser.add_argument("--backend", choices=["tfidf", "qdrant"], default="tfidf")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument(
        "--require-quality-gate",
        action="store_true",
        help="Exit nonzero when a configured offline retrieval gate is absent or fails.",
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data/runtime/evaluations/retrieval-latest.json")
    )
    args = parser.parse_args()
    settings = Settings(rag_backend=args.backend, rag_enabled=True, rag_top_k=args.top_k)
    retriever = create_investigation_retriever(settings)
    try:
        report = evaluate_retrieval_benchmark(load_benchmark(args.benchmark), retriever, k=args.top_k)
    finally:
        retriever.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(report.model_dump_json(indent=2))
    if args.require_quality_gate and report.quality_gate_passed is not True:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
