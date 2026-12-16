from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol


def now() -> str:
    return datetime.now(UTC).isoformat()


def append_activity(case: dict[str, Any], kind: str, message: str, actor: str) -> None:
    """Append durable activity using the case document's existing public shape."""

    case.setdefault("activity", []).append(
        {
            "id": f"activity-{len(case.get('activity', [])) + 1}",
            "at": now(),
            "kind": kind,
            "actor": actor,
            "message": message,
        }
    )


class CaseRepository(Protocol):
    """Persistence contract consumed by routes and the LangGraph workflow."""

    backend_name: str

    def get(self, case_id: str) -> dict[str, Any] | None: ...

    def all(self) -> list[dict[str, Any]]: ...

    def upsert(self, case_id: str, value: dict[str, Any]) -> dict[str, Any]: ...

    def activity(self, case: dict[str, Any], kind: str, message: str, actor: str) -> None: ...

    def close(self) -> None: ...


class CaseStore:
    """Tiny JSON case store. It is deliberately replaceable by a database later."""

    backend_name = "json"

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, data: dict[str, Any]) -> None:
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get(self, case_id: str) -> dict[str, Any] | None:
        return self._read().get(case_id)

    def all(self) -> list[dict[str, Any]]:
        return list(self._read().values())

    def upsert(self, case_id: str, value: dict[str, Any]) -> dict[str, Any]:
        data = self._read()
        data[case_id] = value
        self._write(data)
        return value

    def activity(self, case: dict[str, Any], kind: str, message: str, actor: str) -> None:
        append_activity(case, kind, message, actor)

    def close(self) -> None:
        """Keep the repository lifecycle uniform; JSON has no open resources."""
