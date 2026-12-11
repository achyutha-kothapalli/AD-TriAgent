"""Stable application contract for provenance-graph persistence.

Both the portable NetworkX baseline and the embedded RelateDB implementation
conform to this protocol. The workflow never emits Cypher or knows a storage
layout; it can only record or retrieve governed provenance through these
operations.
"""

from __future__ import annotations

from typing import Any, Protocol


class KnowledgeGraphRepository(Protocol):
    """Persistence seam for triage provenance and the governed rule lifecycle."""

    backend_name: str

    def record_triage(self, scenario_id: str, case_id: str, triage: dict[str, Any]) -> None: ...

    def record_comment(self, case_id: str, comment: dict[str, Any]) -> str: ...

    def record_rule(self, rule: dict[str, Any], case_id: str, comment_id: str) -> None: ...

    def update_rule(self, rule: dict[str, Any]) -> None: ...

    def active_rules_for(self, family: str) -> list[dict[str, Any]]: ...

    def snapshot(self) -> dict[str, list[dict[str, Any]]]: ...
