import app.services.retrieval as retrieval_module
from app.config import Settings
from app.services.retrieval import (
    InvestigationRetriever,
    QdrantInvestigationRetriever,
    create_investigation_retriever,
    unavailable_guidance,
)


class TestEmbedder:
    """Small deterministic vectors so this test never downloads an embedding model."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        def vector(text: str) -> list[float]:
            normalized = text.lower()
            return [
                1.0 if "collision" in normalized or "ttc" in normalized else 0.01,
                1.0 if "perception" in normalized or "occlusion" in normalized else 0.01,
                1.0 if "handover" in normalized or "fallback" in normalized else 0.01,
                1.0,
            ]

        return [vector(text) for text in texts]


class QueryOutageClient:
    """Delegate collection setup but fail the remote query path deterministically."""

    def __init__(self, delegate) -> None:
        self.delegate = delegate

    def __getattr__(self, name: str):
        return getattr(self.delegate, name)

    def query_points(self, **_: object):
        raise OSError("simulated Qdrant outage")


def test_retriever_returns_cited_safety_guidance() -> None:
    settings = Settings()
    retriever = InvestigationRetriever(settings.rag_corpus_file)

    guidance = retriever.retrieve(
        {
            "primary_family": "safety_conflict",
            "primary_family_label": "Safety conflict",
            "contributing_factors": ["Prediction and interaction"],
            "evidence": [{"metric": "minimum TTC"}],
        }
    )

    assert guidance["status"] == "available"
    assert guidance["retrieval_method"] == "local_tfidf_chunked_documents_with_family_metadata"
    assert guidance["sources"]
    assert guidance["directions"]
    assert guidance["retrieved_passages"]
    assert all(":chunk-" in passage["id"] for passage in guidance["retrieved_passages"])
    assert all(source["url"].startswith("https://") for source in guidance["sources"])

    catalog = retriever.catalog()
    assert catalog["document_count"] >= 4
    assert catalog["chunk_count"] > catalog["document_count"]


def test_retriever_can_be_disabled_without_affecting_triage_routing() -> None:
    settings = Settings()
    retriever = InvestigationRetriever(settings.rag_corpus_file, enabled=False)

    guidance = retriever.retrieve({"primary_family": "planning_control"})

    assert guidance["status"] == "disabled"
    assert guidance["sources"] == []
    assert guidance["retrieved_passages"] == []


def test_qdrant_retriever_returns_filtered_cited_guidance() -> None:
    from qdrant_client import QdrantClient

    settings = Settings()
    client = QdrantClient(location=":memory:")
    retriever = QdrantInvestigationRetriever(
        settings.rag_corpus_file,
        top_k=3,
        embedding_model="test-model",
        collection_name="test_guidance",
        local_path=settings.qdrant_local_directory,
        embedder=TestEmbedder(),
        client=client,
    )
    try:
        guidance = retriever.retrieve(
            {
                "primary_family": "safety_conflict",
                "primary_family_label": "Safety conflict",
                "contributing_factors": [],
                "evidence": [{"metric": "minimum TTC"}],
            }
        )
    finally:
        retriever.close()

    assert guidance["status"] == "available"
    assert guidance["retrieval_method"] == "qdrant_dense_chunked_documents_with_metadata_filter"
    assert guidance["sources"]
    assert guidance["retrieved_passages"]
    source_by_id = {source.id: source for source in retriever.lexical.documents}
    assert all("safety_conflict" in source_by_id[item["id"]].families for item in guidance["sources"])
    assert all("safety_conflict" in source_by_id[item["document_id"]].families for item in guidance["retrieved_passages"])


def test_qdrant_retriever_degrades_to_approved_lexical_guidance() -> None:
    from qdrant_client import QdrantClient

    settings = Settings()
    client = QueryOutageClient(QdrantClient(location=":memory:"))
    retriever = QdrantInvestigationRetriever(
        settings.rag_corpus_file,
        top_k=3,
        embedding_model="test-model",
        collection_name="test_guidance_outage",
        local_path=settings.qdrant_local_directory,
        embedder=TestEmbedder(),
        client=client,
    )
    try:
        guidance = retriever.retrieve(
            {
                "primary_family": "safety_conflict",
                "primary_family_label": "Safety conflict",
                "contributing_factors": [],
                "evidence": [{"metric": "minimum TTC"}],
            }
        )
    finally:
        retriever.close()

    assert guidance["status"] == "available"
    assert guidance["degraded"] is True
    assert guidance["degradation_reason"] == "OSError"
    assert guidance["retrieval_method"] == "qdrant_unavailable_fallback_tfidf"
    assert guidance["sources"]


def test_qdrant_startup_failure_keeps_the_service_available(monkeypatch) -> None:
    def unavailable_qdrant(*_: object, **__: object):
        raise OSError("simulated Qdrant startup outage")

    monkeypatch.setattr(retrieval_module, "QdrantInvestigationRetriever", unavailable_qdrant)
    settings = Settings(rag_backend="qdrant")

    retriever = create_investigation_retriever(settings)
    catalog = retriever.catalog()
    guidance = retriever.retrieve({"primary_family": "planning_control"})

    assert catalog["backend"] == "tfidf"
    assert catalog["configured_backend"] == "qdrant"
    assert catalog["degraded"] is True
    assert guidance["degraded"] is True
    assert guidance["retrieval_method"] == "qdrant_unavailable_fallback_tfidf"


def test_unavailable_guidance_preserves_the_deterministic_decision_boundary() -> None:
    guidance = unavailable_guidance(OSError("simulated corpus outage"))

    assert guidance["status"] == "unavailable"
    assert guidance["sources"] == []
    assert guidance["degradation_reason"] == "OSError"
    assert "cannot change the deterministic routing decision" in guidance["decision_boundary"]
