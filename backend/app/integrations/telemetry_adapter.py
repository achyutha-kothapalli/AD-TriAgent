"""Profile-driven customer telemetry mapping with explicit data-quality gates.

The adapter transforms a customer packet into the canonical scenario contract. It
does not infer a failure family or make a safety decision. Missing data is visible
in a quality report instead of being silently treated as a safe zero.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.models import FailureFamily, ReplayFrame, ScenarioRecord, VehicleState

REQUIRED_TRIAGE_METRICS = frozenset(
    {
        "ttc_s",
        "perception_confidence",
        "localization_error_m",
        "prediction_divergence",
        "lane_deviation_m",
        "jerk_mps3",
        "compliance_risk",
        "system_health_risk",
        "handover_risk",
    }
)
SAFE_SCENARIO_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
MISSING = object()


class VehicleMapping(BaseModel):
    id: str
    x: str
    y: str
    kind: str = "kind"
    heading: str = "heading"
    speed_mps: str = "speed_mps"
    color: str = "color"


class EventMapping(BaseModel):
    id: str
    title: str
    event_frame: str
    frames: str
    metadata: str = "metadata"
    primary_failure: str | None = None


class FrameMapping(BaseModel):
    timestamp_s: str
    ego: str
    actors: str = "actors"
    alerts: str = "alerts"
    ego_vehicle: VehicleMapping
    actor_vehicle: VehicleMapping
    metrics: dict[str, str]

    @model_validator(mode="after")
    def require_all_deterministic_metrics(self) -> FrameMapping:
        missing = REQUIRED_TRIAGE_METRICS.difference(self.metrics)
        if missing:
            missing_list = ", ".join(sorted(missing))
            raise ValueError(f"Profile is missing deterministic triage metrics: {missing_list}")
        return self


class TelemetryProfile(BaseModel):
    schema_version: Literal["2026-12-17"] = "2026-12-17"
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,63}$")
    source_system: str = Field(min_length=2, max_length=160)
    sampling_hz: int = Field(gt=0, le=100)
    operating_context: str = Field(min_length=2, max_length=1000)
    required_pre_event_s: float = Field(default=10.0, ge=0, le=60)
    required_post_event_s: float = Field(default=5.0, ge=0, le=60)
    event: EventMapping
    frame: FrameMapping


class TelemetryQualityIssue(BaseModel):
    code: Literal[
        "incomplete_event_window",
        "missing_metric_samples",
        "invalid_metric_samples",
        "nonmonotonic_timestamps",
    ]
    message: str


class TelemetryQualityReport(BaseModel):
    profile_id: str
    frame_count: int
    event_frame: int
    pre_event_window_s: float
    post_event_window_s: float
    required_pre_event_s: float
    required_post_event_s: float
    missing_metric_samples: dict[str, int] = Field(default_factory=dict)
    invalid_metric_samples: dict[str, int] = Field(default_factory=dict)
    timestamps_monotonic: bool
    triage_eligible: bool
    issues: list[TelemetryQualityIssue] = Field(default_factory=list)


class AdaptedTelemetry(BaseModel):
    scenario: ScenarioRecord
    quality: TelemetryQualityReport


class TelemetryAdaptationError(ValueError):
    """The packet cannot be represented safely in the canonical scenario contract."""


def load_profile(path: Path) -> TelemetryProfile:
    """Load a versioned mapping profile from a controlled filesystem location."""

    return TelemetryProfile.model_validate_json(path.read_text(encoding="utf-8"))


def value_at(payload: dict[str, Any], path: str, default: Any = None) -> Any:
    current: Any = payload
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def _finite_number(value: Any, field_name: str) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError) as error:
        raise TelemetryAdaptationError(f"{field_name} must be a number") from error
    if not math.isfinite(numeric):
        raise TelemetryAdaptationError(f"{field_name} must be finite")
    return numeric


def _vehicle(payload: dict[str, Any], mapping: VehicleMapping, fallback_id: str) -> VehicleState:
    return VehicleState(
        id=str(value_at(payload, mapping.id, fallback_id)),
        kind=str(value_at(payload, mapping.kind, "vehicle")),
        x=_finite_number(value_at(payload, mapping.x, MISSING), f"vehicle.{mapping.x}"),
        y=_finite_number(value_at(payload, mapping.y, MISSING), f"vehicle.{mapping.y}"),
        heading=_finite_number(value_at(payload, mapping.heading, 0.0), f"vehicle.{mapping.heading}"),
        speed_mps=_finite_number(value_at(payload, mapping.speed_mps, 0.0), f"vehicle.{mapping.speed_mps}"),
        color=str(value_at(payload, mapping.color, "#8bc7ff")),
    )


def _metric_value(
    raw_frame: dict[str, Any],
    metric: str,
    source_path: str,
    missing: dict[str, int],
    invalid: dict[str, int],
) -> float:
    raw_value = value_at(raw_frame, source_path, MISSING)
    if raw_value is MISSING or raw_value is None:
        missing[metric] = missing.get(metric, 0) + 1
        return 0.0
    try:
        numeric = _finite_number(raw_value, f"metric.{metric}")
    except TelemetryAdaptationError:
        invalid[metric] = invalid.get(metric, 0) + 1
        return 0.0
    return numeric


def _scenario_id(raw_id: Any) -> str:
    if not isinstance(raw_id, str) or not raw_id.strip():
        raise TelemetryAdaptationError("Mapped incident ID must be a non-empty string")
    scenario_id = f"scenario-{raw_id.strip()}"
    if not SAFE_SCENARIO_ID.fullmatch(scenario_id):
        raise TelemetryAdaptationError("Mapped incident ID contains unsupported characters")
    return scenario_id


def adapt_telemetry_with_quality(
    profile: TelemetryProfile, payload: dict[str, Any]
) -> AdaptedTelemetry:
    """Map one packet and attach the quality result that controls triage eligibility."""

    raw_frames = value_at(payload, profile.event.frames, MISSING)
    if not isinstance(raw_frames, list) or not raw_frames:
        raise TelemetryAdaptationError("Customer packet must contain at least one mapped telemetry frame")

    missing_metrics: dict[str, int] = {}
    invalid_metrics: dict[str, int] = {}
    frames: list[ReplayFrame] = []
    for index, raw_frame in enumerate(raw_frames):
        if not isinstance(raw_frame, dict):
            raise TelemetryAdaptationError(f"Mapped frame {index} is not an object")
        raw_ego = value_at(raw_frame, profile.frame.ego, MISSING)
        if not isinstance(raw_ego, dict):
            raise TelemetryAdaptationError(f"Mapped ego vehicle for frame {index} is not an object")
        raw_actors = value_at(raw_frame, profile.frame.actors, [])
        if not isinstance(raw_actors, list):
            raise TelemetryAdaptationError(f"Mapped actors for frame {index} are not a list")
        raw_alerts = value_at(raw_frame, profile.frame.alerts, [])
        alerts = [str(alert) for alert in raw_alerts] if isinstance(raw_alerts, list) else []
        frames.append(
            ReplayFrame(
                index=index,
                timestamp_s=_finite_number(
                    value_at(raw_frame, profile.frame.timestamp_s, MISSING),
                    f"frame[{index}].{profile.frame.timestamp_s}",
                ),
                ego=_vehicle(raw_ego, profile.frame.ego_vehicle, "ego"),
                actors=[
                    _vehicle(actor, profile.frame.actor_vehicle, f"actor-{actor_index}")
                    for actor_index, actor in enumerate(raw_actors)
                    if isinstance(actor, dict)
                ],
                metrics={
                    metric: _metric_value(
                        raw_frame, metric, source_path, missing_metrics, invalid_metrics
                    )
                    for metric, source_path in profile.frame.metrics.items()
                },
                alerts=alerts,
            )
        )

    raw_event_frame = value_at(payload, profile.event.event_frame, MISSING)
    try:
        event_frame = int(raw_event_frame)
    except (TypeError, ValueError) as error:
        raise TelemetryAdaptationError("Mapped event frame must be an integer") from error
    if event_frame < 0 or event_frame >= len(frames):
        raise TelemetryAdaptationError("Mapped event frame is outside the telemetry frame range")

    timestamp_values = [frame.timestamp_s for frame in frames]
    timestamps_monotonic = all(later > earlier for earlier, later in pairwise(timestamp_values))
    event_time = frames[event_frame].timestamp_s
    pre_window = round(event_time - frames[0].timestamp_s, 4)
    post_window = round(frames[-1].timestamp_s - event_time, 4)
    issues: list[TelemetryQualityIssue] = []
    if pre_window < profile.required_pre_event_s or post_window < profile.required_post_event_s:
        issues.append(
            TelemetryQualityIssue(
                code="incomplete_event_window",
                message=(
                    f"Event window is {pre_window}s before and {post_window}s after; requires "
                    f"{profile.required_pre_event_s}s before and {profile.required_post_event_s}s after."
                ),
            )
        )
    if missing_metrics:
        issues.append(
            TelemetryQualityIssue(
                code="missing_metric_samples",
                message="One or more deterministic triage metrics are missing from the packet.",
            )
        )
    if invalid_metrics:
        issues.append(
            TelemetryQualityIssue(
                code="invalid_metric_samples",
                message="One or more deterministic triage metrics are non-numeric or non-finite.",
            )
        )
    if not timestamps_monotonic:
        issues.append(
            TelemetryQualityIssue(
                code="nonmonotonic_timestamps",
                message="Telemetry timestamps must increase strictly across the event window.",
            )
        )
    quality = TelemetryQualityReport(
        profile_id=profile.id,
        frame_count=len(frames),
        event_frame=event_frame,
        pre_event_window_s=pre_window,
        post_event_window_s=post_window,
        required_pre_event_s=profile.required_pre_event_s,
        required_post_event_s=profile.required_post_event_s,
        missing_metric_samples=missing_metrics,
        invalid_metric_samples=invalid_metrics,
        timestamps_monotonic=timestamps_monotonic,
        triage_eligible=not issues,
        issues=issues,
    )
    label: dict[str, Any] = {}
    if profile.event.primary_failure:
        raw_label = value_at(payload, profile.event.primary_failure)
        if isinstance(raw_label, str) and raw_label in {family.value for family in FailureFamily}:
            label["primary_failure"] = raw_label
    scenario_id = _scenario_id(value_at(payload, profile.event.id, MISSING))
    raw_metadata = value_at(payload, profile.event.metadata, {})
    metadata = raw_metadata if isinstance(raw_metadata, dict) else {}
    return AdaptedTelemetry(
        scenario=ScenarioRecord(
            id=scenario_id,
            title=str(value_at(payload, profile.event.title, f"Customer incident {scenario_id}")),
            source="customer_telemetry_adapter",
            metadata={
                "customer_profile": profile.id,
                "source_system": profile.source_system,
                "customer_metadata": metadata,
                "data_quality": quality.model_dump(mode="json"),
            },
            event_frame=event_frame,
            sampling_hz=profile.sampling_hz,
            frames=frames,
            labels=label,
        ),
        quality=quality,
    )


def adapt_telemetry(profile: TelemetryProfile, payload: dict[str, Any]) -> ScenarioRecord:
    """Compatibility helper returning the scenario only; prefer the quality-aware API."""

    return adapt_telemetry_with_quality(profile, payload).scenario


def main() -> None:
    parser = argparse.ArgumentParser(description="Adapt a customer telemetry packet for AD-TriAgent")
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--quality-output", type=Path)
    parser.add_argument("--require-triage-eligible", action="store_true")
    args = parser.parse_args()

    adapted = adapt_telemetry_with_quality(
        load_profile(args.profile), json.loads(args.input.read_text(encoding="utf-8"))
    )
    if args.quality_output:
        args.quality_output.parent.mkdir(parents=True, exist_ok=True)
        args.quality_output.write_text(adapted.quality.model_dump_json(indent=2), encoding="utf-8")
    if args.require_triage_eligible and not adapted.quality.triage_eligible:
        raise SystemExit("Packet failed data-quality checks; scenario was not written")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(adapted.scenario.model_dump_json(indent=2), encoding="utf-8")
    print(
        f"Wrote {adapted.scenario.id} using profile {adapted.quality.profile_id}; "
        f"triage_eligible={adapted.quality.triage_eligible}"
    )


if __name__ == "__main__":
    main()
