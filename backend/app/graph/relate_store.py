"""RelateDB-backed implementation of governed triage provenance.

This module intentionally owns every Cypher statement. Callers use the same
repository operations as the NetworkX baseline; neither routes nor LangGraph
nodes construct graph queries. The store is embedded and therefore suitable for
the single-process POC deployment only.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Any

_KIND_LABELS = {
    "Scenario": "Scenario",
    "DisengagementCase": "DisengagementCase",
    "TriageDecision": "TriageDecision",
    "Evidence": "Evidence",
    "Collaborator": "Collaborator",
    "Comment": "Comment",
    "RuleVersion": "RuleVersion",
}
_RELATION_TYPES = {
    "HAS_CASE",
    "HAS_DECISION",
    "SUPPORTS",
    "AUTHORED",
    "COMMENTS_ON",
    "PROPOSES",
    "DERIVED_FROM",
}


class RelateKnowledgeGraph:
    """Embedded Cypher graph repository with an idempotent provenance model.

    A fresh connection is opened in the calling thread for each operation. This
    respects Relate's thread-affinity rule, while the process-local lock avoids
    concurrent writable opens. Multi-process writers are intentionally outside
    this POC backend's supported deployment model.
    """

    backend_name = "relate-db"

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._ensure_schema()

    @staticmethod
    def _relate() -> Any:
        try:
            import relate
        except ImportError as error:  # pragma: no cover - depends on optional runtime installation
            raise RuntimeError(
                "RelateDB is selected but relate-db is not installed. "
                "Run `uv sync --extra dev --python 3.12 --link-mode copy`."
            ) from error
        return relate

    @contextmanager
    def _connection(self, *, read_only: bool = False) -> Iterator[Any]:
        """Open, use, and close a thread-local Relate connection safely."""

        with self._lock:
            relate = self._relate()
            with relate.connect(str(self.path), read_only=read_only) as connection:
                yield connection

    @contextmanager
    def _transaction(self) -> Iterator[Any]:
        with self._connection() as connection:
            connection.autocommit = False
            try:
                yield connection
            except BaseException:
                connection.rollback()
                raise
            else:
                connection.commit()

    def _ensure_schema(self) -> None:
        """Create only stable constraints and indexes; never infer schema from input."""

        with self._connection() as connection:
            connection.execute(
                "CREATE CONSTRAINT graph_entity_id IF NOT EXISTS "
                "FOR (node:GraphEntity) REQUIRE node.id IS NODE KEY"
            )
            connection.execute(
                "CREATE INDEX rule_family_status IF NOT EXISTS "
                "FOR (rule:RuleVersion) ON (rule.family, rule.status)"
            )

    @staticmethod
    def _payload(attributes: dict[str, Any]) -> str:
        return json.dumps(attributes, sort_keys=True, default=str)

    @staticmethod
    def _decode_payload(payload: str | None) -> dict[str, Any]:
        if not payload:
            return {}
        decoded = json.loads(payload)
        return decoded if isinstance(decoded, dict) else {}

    @staticmethod
    def _node_label(kind: str) -> str:
        return _KIND_LABELS.get(kind, "GraphNode")

    @staticmethod
    def _relation_type(relation: str) -> str:
        if relation not in _RELATION_TYPES:
            raise ValueError(f"Unsupported provenance relation: {relation}")
        return relation

    def _upsert_node(self, connection: Any, node_id: str, kind: str, attributes: dict[str, Any]) -> None:
        payload = {"kind": kind, **attributes}
        label = self._node_label(kind)
        connection.execute(
            f"""
            MERGE (node:GraphEntity:{label} {{id: $id}})
            SET node.kind = $kind,
                node.payload_json = $payload_json,
                node.family = $family,
                node.status = $status,
                node.severity = $severity
            """,
            {
                "id": node_id,
                "kind": kind,
                "payload_json": self._payload(payload),
                "family": payload.get("family"),
                "status": payload.get("status"),
                "severity": payload.get("severity"),
            },
        )

    def _upsert_edge(
        self,
        connection: Any,
        source: str,
        target: str,
        relation: str,
        attributes: dict[str, Any],
        edge_key: int | str = 0,
    ) -> None:
        relation_type = self._relation_type(relation)
        edge_id = f"{source}|{relation}|{target}|{json.dumps(edge_key, sort_keys=True, default=str)}"
        connection.execute(
            f"""
            MATCH (source:GraphEntity {{id: $source_id}})
            MATCH (target:GraphEntity {{id: $target_id}})
            MERGE (source)-[edge:{relation_type} {{edge_id: $edge_id}}]->(target)
            SET edge.edge_key = $edge_key,
                edge.payload_json = $payload_json
            """,
            {
                "source_id": source,
                "target_id": target,
                "edge_id": edge_id,
                "edge_key": edge_key,
                "payload_json": self._payload(attributes),
            },
        )

    def add_node(self, node_id: str, kind: str, **attributes: Any) -> None:
        with self._transaction() as connection:
            self._upsert_node(connection, node_id, kind, attributes)

    def add_edge(self, source: str, target: str, relation: str, **attributes: Any) -> None:
        edge_key = attributes.pop("_edge_key", 0)
        with self._transaction() as connection:
            self._upsert_edge(connection, source, target, relation, attributes, edge_key)

    def record_triage(self, scenario_id: str, case_id: str, triage: dict[str, Any]) -> None:
        decision_id = f"decision:{case_id}"
        with self._transaction() as connection:
            self._upsert_node(connection, scenario_id, "Scenario", {})
            self._upsert_node(
                connection,
                case_id,
                "DisengagementCase",
                {"severity": triage["severity"]},
            )
            self._upsert_node(
                connection,
                decision_id,
                "TriageDecision",
                {
                    "family": triage["primary_family"],
                    "confidence": triage["confidence"],
                },
            )
            self._upsert_edge(connection, scenario_id, case_id, "HAS_CASE", {})
            self._upsert_edge(connection, case_id, decision_id, "HAS_DECISION", {})
            for number, item in enumerate(triage["evidence"]):
                evidence_id = f"evidence:{case_id}:{number}"
                self._upsert_node(connection, evidence_id, "Evidence", item)
                self._upsert_edge(connection, evidence_id, decision_id, "SUPPORTS", {})

    def record_comment(self, case_id: str, comment: dict[str, Any]) -> str:
        with self._transaction() as connection:
            row = connection.execute(
                "MATCH (node:GraphEntity) RETURN count(node) AS count"
            ).single()
            comment_id = f"comment:{case_id}:{row['count']}"
            author_id = f"expert:{comment['author']}"
            self._upsert_node(connection, author_id, "Collaborator", {"role": comment["role"]})
            self._upsert_node(
                connection,
                comment_id,
                "Comment",
                {"body": comment["body"], "at": comment["at"]},
            )
            self._upsert_edge(connection, author_id, comment_id, "AUTHORED", {})
            self._upsert_edge(connection, comment_id, case_id, "COMMENTS_ON", {})
            return comment_id

    def record_rule(self, rule: dict[str, Any], case_id: str, comment_id: str) -> None:
        with self._transaction() as connection:
            self._upsert_node(
                connection,
                rule["id"],
                "RuleVersion",
                {
                    "status": rule["status"],
                    "family": rule["family"],
                    "definition": rule["definition"],
                    "version": rule["version"],
                },
            )
            self._upsert_edge(connection, comment_id, rule["id"], "PROPOSES", {})
            self._upsert_edge(connection, rule["id"], case_id, "DERIVED_FROM", {})

    def update_rule(self, rule: dict[str, Any]) -> None:
        with self._transaction() as connection:
            existing = connection.execute(
                "MATCH (node:GraphEntity:RuleVersion {id: $id}) "
                "RETURN node.payload_json AS payload_json",
                {"id": rule["id"]},
            ).fetchone()
            if existing is None:
                return
            attributes = self._decode_payload(existing["payload_json"])
            attributes.update(
                status=rule["status"], test=rule.get("test"), approved_by=rule.get("approved_by")
            )
            self._upsert_node(connection, rule["id"], "RuleVersion", attributes)

    def active_rules_for(self, family: str) -> list[dict[str, Any]]:
        with self._connection(read_only=True) as connection:
            rows = connection.execute(
                """
                MATCH (rule:GraphEntity:RuleVersion)
                WHERE rule.family = $family AND rule.status = 'active'
                RETURN rule.id AS id, rule.payload_json AS payload_json
                ORDER BY rule.id
                """,
                {"family": family},
            ).fetchall()
        return [{"id": row["id"], **self._decode_payload(row["payload_json"])} for row in rows]

    def snapshot(self) -> dict[str, list[dict[str, Any]]]:
        with self._connection(read_only=True) as connection:
            node_rows = connection.execute(
                """
                MATCH (node:GraphEntity)
                RETURN node.id AS id, node.kind AS kind, node.payload_json AS payload_json
                ORDER BY node.id
                """
            ).fetchall()
            edge_rows = connection.execute(
                """
                MATCH (source:GraphEntity)-[edge]->(target:GraphEntity)
                RETURN source.id AS source, target.id AS target, type(edge) AS relation,
                       edge.edge_key AS edge_key, edge.payload_json AS payload_json
                ORDER BY source.id, type(edge), target.id, edge.edge_key
                """
            ).fetchall()

        nodes = []
        for row in node_rows:
            attributes = self._decode_payload(row["payload_json"])
            attributes["kind"] = row["kind"]
            nodes.append({"id": row["id"], **attributes})
        edges = []
        for row in edge_rows:
            attributes = self._decode_payload(row["payload_json"])
            edges.append(
                {
                    "source": row["source"],
                    "target": row["target"],
                    "key": row["edge_key"],
                    "relation": row["relation"],
                    **attributes,
                }
            )
        return {"nodes": nodes, "edges": edges}
