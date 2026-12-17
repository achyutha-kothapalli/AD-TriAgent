from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from app.models import CasePage, CaseQuery, CaseSummary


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

    def list_page(self, query: CaseQuery) -> CasePage: ...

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

    def list_page(self, query: CaseQuery) -> CasePage:
        cases = [
            case
            for case in self._read().values()
            if _matches_case_query(case, query)
        ]
        cases.sort(key=_case_sort_key, reverse=True)
        cursor = decode_case_cursor(query.cursor) if query.cursor else None
        if cursor:
            cases = [case for case in cases if _case_sort_key(case) < cursor]
        return build_case_page(cases, query.limit)

    def upsert(self, case_id: str, value: dict[str, Any]) -> dict[str, Any]:
        data = self._read()
        data[case_id] = value
        self._write(data)
        return value

    def activity(self, case: dict[str, Any], kind: str, message: str, actor: str) -> None:
        append_activity(case, kind, message, actor)

    def close(self) -> None:
        """Keep the repository lifecycle uniform; JSON has no open resources."""


def build_case_page(cases: list[dict[str, Any]], limit: int) -> CasePage:
    """Build a cursor page after a backend has applied filters and keyset ordering."""

    page_cases = cases[:limit]
    next_cursor = encode_case_cursor(page_cases[-1]) if len(cases) > limit and page_cases else None
    return CasePage(items=[case_summary(case) for case in page_cases], next_cursor=next_cursor)


def case_summary(case: dict[str, Any]) -> CaseSummary:
    triage = case.get("triage") if isinstance(case.get("triage"), dict) else {}
    human_review = case.get("human_review") if isinstance(case.get("human_review"), dict) else {}
    return CaseSummary(
        id=str(case["id"]),
        scenario_id=str(case["scenario_id"]),
        scenario_title=str(case["scenario_title"]),
        status=str(case["status"]),
        created_at=str(case["created_at"]),
        primary_family=triage.get("primary_family"),
        severity=triage.get("severity"),
        human_review_status=human_review.get("status"),
    )


def encode_case_cursor(case: dict[str, Any]) -> str:
    """Encode only the stable ordering key; cursors never contain case payloads."""

    payload = json.dumps({"created_at": case["created_at"], "id": case["id"]}, separators=(",", ":"))
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def decode_case_cursor(cursor: str) -> tuple[str, str]:
    """Validate an opaque keyset cursor before using it in either repository."""

    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        created_at = str(payload["created_at"])
        case_id = str(payload["id"])
        datetime.fromisoformat(created_at)
    except (KeyError, TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Invalid case cursor") from error
    if not case_id:
        raise ValueError("Invalid case cursor")
    return created_at, case_id


def _matches_case_query(case: dict[str, Any], query: CaseQuery) -> bool:
    if query.status and case.get("status") != query.status:
        return False
    triage = case.get("triage") if isinstance(case.get("triage"), dict) else {}
    return not query.primary_family or triage.get("primary_family") == query.primary_family.value


def _case_sort_key(case: dict[str, Any]) -> tuple[str, str]:
    return str(case["created_at"]), str(case["id"])
