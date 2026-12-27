from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.models import ObservabilitySloAlert, ObservabilitySummary, WorkflowNodeSummary

SAFE_DETAIL_KEYS = {
    "error_type",
    "expert_brief_count",
    "expert_investigation_error_type",
    "expert_investigation_status",
    "guidance_degradation_reason",
    "guidance_status",
    "narrative_source",
    "retrieved_sources",
}
SCALAR_TYPES = str | int | float | bool | type(None)


class WorkflowObserver:
    """Append-only, redacted workflow telemetry with local SLO summaries."""

    def __init__(
        self,
        path: Path,
        *,
        p95_latency_slo_ms: float = 2000.0,
        error_rate_slo: float = 0.05,
        stdout_enabled: bool = False,
    ) -> None:
        self.path = path
        self.p95_latency_slo_ms = p95_latency_slo_ms
        self.error_rate_slo = error_rate_slo
        self.stdout_enabled = stdout_enabled
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        *,
        scenario_id: str,
        node: str,
        outcome: str,
        duration_ms: float,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Record only fixed, scalar diagnostic attributes; never raw case content."""

        event = {
            "schema_version": "2026-12-17",
            "at": datetime.now(UTC).isoformat(),
            "scenario_id": scenario_id,
            "node": node,
            "outcome": outcome,
            "duration_ms": round(duration_ms, 2),
            "details": self._safe_details(details or {}),
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event) + "\n")
        if self.stdout_enabled:
            # Only bounded, non-identifying attributes reach the cloud log sink.
            # Local case identifiers and free-form details remain out of stdout.
            cloud_event = {
                "event_type": "triage_workflow_node",
                "schema_version": event["schema_version"],
                "at": event["at"],
                "node": node,
                "outcome": outcome,
                "duration_ms": event["duration_ms"],
                "retrieved_sources": event["details"].get("retrieved_sources")
                if type(event["details"].get("retrieved_sources")) is int
                and 0 <= event["details"]["retrieved_sources"] <= 100
                else None,
                "narrative_source": {
                    "llm": "llm",
                    "llm_with_retrieval": "llm",
                    "deterministic_fallback": "fallback",
                    "deterministic_retrieval_fallback": "fallback",
                }.get(event["details"].get("narrative_source")),
                "guidance_degraded": bool(event["details"].get("guidance_degradation_reason")),
            }
            try:
                print(json.dumps(cloud_event), flush=True)
            except OSError:
                pass

    def summary(self) -> ObservabilitySummary:
        """Return aggregate metrics even if a previous process left a partial line."""

        if not self.path.exists():
            return ObservabilitySummary(events=0)

        node_stats: dict[str, dict[str, Any]] = {}
        events = 0
        invalid_events = 0
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                event = json.loads(line)
                node = str(event["node"])
                outcome = str(event["outcome"])
                duration_ms = float(event["duration_ms"])
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                invalid_events += 1
                continue
            if duration_ms < 0 or not math.isfinite(duration_ms):
                invalid_events += 1
                continue
            events += 1
            stats = node_stats.setdefault(
                node,
                {"runs": 0, "errors": 0, "durations": []},
            )
            stats["runs"] += 1
            stats["errors"] += int(outcome == "error")
            stats["durations"].append(duration_ms)

        nodes: dict[str, WorkflowNodeSummary] = {}
        alerts: list[ObservabilitySloAlert] = []
        for node, stats in node_stats.items():
            durations = stats["durations"]
            runs = stats["runs"]
            error_rate = stats["errors"] / runs
            summary = WorkflowNodeSummary(
                runs=runs,
                errors=stats["errors"],
                error_rate=round(error_rate, 4),
                average_duration_ms=round(sum(durations) / runs, 2),
                p50_duration_ms=round(self._percentile(durations, 0.5), 2),
                p95_duration_ms=round(self._percentile(durations, 0.95), 2),
            )
            nodes[node] = summary
            if summary.p95_duration_ms > self.p95_latency_slo_ms:
                alerts.append(
                    ObservabilitySloAlert(
                        node=node,
                        metric="p95_duration_ms",
                        observed=summary.p95_duration_ms,
                        threshold=self.p95_latency_slo_ms,
                    )
                )
            if summary.error_rate > self.error_rate_slo:
                alerts.append(
                    ObservabilitySloAlert(
                        node=node,
                        metric="error_rate",
                        observed=summary.error_rate,
                        threshold=self.error_rate_slo,
                    )
                )
        return ObservabilitySummary(
            events=events,
            invalid_events=invalid_events,
            nodes=nodes,
            slo_alerts=alerts,
        )

    @staticmethod
    def _safe_details(details: dict[str, Any]) -> dict[str, str | int | float | bool | None]:
        return {
            key: value
            for key, value in details.items()
            if key in SAFE_DETAIL_KEYS and isinstance(value, SCALAR_TYPES)
        }

    @staticmethod
    def _percentile(values: list[float], quantile: float) -> float:
        """Use nearest-rank percentiles so the rule is explicit for small samples."""

        ordered = sorted(values)
        index = max(0, math.ceil(quantile * len(ordered)) - 1)
        return ordered[index]
