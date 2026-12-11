"""Graph backend selection at the application composition boundary."""

from __future__ import annotations

from app.config import Settings
from app.graph.contracts import KnowledgeGraphRepository
from app.graph.relate_store import RelateKnowledgeGraph
from app.graph.store import NetworkXKnowledgeGraph


def create_knowledge_graph(settings: Settings) -> KnowledgeGraphRepository:
    """Construct exactly one graph backend; never dual-write runtime provenance."""

    if settings.graph_backend == "networkx":
        return NetworkXKnowledgeGraph(settings.runtime_path / "rule_graph.json")
    return RelateKnowledgeGraph(settings.relate_graph_directory)
