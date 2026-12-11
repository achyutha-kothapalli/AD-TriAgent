"""Explicit, idempotent migration from the legacy JSON graph to RelateDB.

This command never deletes or clears either store. It is an operator-invoked
one-time import with structural verification, not a dual-write synchronizer.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from app.graph.relate_store import RelateKnowledgeGraph
from app.graph.store import NetworkXKnowledgeGraph


def canonical_snapshot(snapshot: dict[str, list[dict[str, Any]]]) -> str:
    """Produce order-independent, JSON-safe graph content for parity checks."""

    nodes = sorted(snapshot["nodes"], key=lambda node: node["id"])
    edges = sorted(
        snapshot["edges"],
        key=lambda edge: (
            edge["source"],
            edge["relation"],
            edge["target"],
            str(edge.get("key", 0)),
        ),
    )
    return json.dumps({"nodes": nodes, "edges": edges}, sort_keys=True, default=str)


def import_snapshot(snapshot: dict[str, list[dict[str, Any]]], target: RelateKnowledgeGraph) -> None:
    """Upsert a legacy snapshot without treating the destination as disposable."""

    for node in snapshot["nodes"]:
        attributes = {key: value for key, value in node.items() if key not in {"id", "kind"}}
        target.add_node(node["id"], node["kind"], **attributes)
    for edge in snapshot["edges"]:
        attributes = {
            key: value
            for key, value in edge.items()
            if key not in {"source", "target", "key", "relation"}
        }
        target.add_edge(
            edge["source"],
            edge["target"],
            edge["relation"],
            _edge_key=edge.get("key", 0),
            **attributes,
        )


def migrate(source: Path, destination: Path) -> dict[str, int]:
    """Import and verify the full portable graph; raise if content differs."""

    if not source.exists():
        raise FileNotFoundError(f"Legacy graph does not exist: {source}")
    legacy = NetworkXKnowledgeGraph(source)
    source_snapshot = legacy.snapshot()
    relate = RelateKnowledgeGraph(destination)
    import_snapshot(source_snapshot, relate)
    destination_snapshot = relate.snapshot()
    if canonical_snapshot(source_snapshot) != canonical_snapshot(destination_snapshot):
        raise RuntimeError("RelateDB migration verification failed: graph content differs from source")
    return {"nodes": len(source_snapshot["nodes"]), "edges": len(source_snapshot["edges"])}


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate the legacy provenance graph into RelateDB")
    parser.add_argument("--source", type=Path, required=True, help="Existing rule_graph.json path")
    parser.add_argument("--destination", type=Path, required=True, help="RelateDB directory-store path")
    arguments = parser.parse_args()
    imported = migrate(arguments.source, arguments.destination)
    print(f"Verified RelateDB migration: {imported['nodes']} nodes, {imported['edges']} edges")


if __name__ == "__main__":
    main()
