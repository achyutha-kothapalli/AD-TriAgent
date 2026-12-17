"""Controlled customer telemetry ingestion into the runtime scenario overlay."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.integrations.telemetry_adapter import (
    TelemetryAdaptationError,
    TelemetryProfile,
    adapt_telemetry_with_quality,
    load_profile,
)
from app.models import TelemetryIngestionResult
from app.scenarios.repository import ScenarioRepository

SAFE_PROFILE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")


class UnknownTelemetryProfileError(ValueError):
    """The requested server-owned mapping profile does not exist."""


class TelemetryIngestionService:
    """Map only approved profiles and store only quality-eligible scenarios."""

    def __init__(self, profiles_directory: Path, scenarios: ScenarioRepository) -> None:
        self.profiles_directory = profiles_directory
        self.scenarios = scenarios

    def ingest(self, profile_id: str, payload: dict[str, Any]) -> TelemetryIngestionResult:
        profile = self.profile(profile_id)
        adapted = adapt_telemetry_with_quality(profile, payload)
        if not adapted.quality.triage_eligible:
            return TelemetryIngestionResult(
                profile_id=profile.id,
                scenario_id=adapted.scenario.id,
                status="rejected_data_quality",
                stored=False,
                quality=adapted.quality,
            )
        self.scenarios.upsert(adapted.scenario)
        return TelemetryIngestionResult(
            profile_id=profile.id,
            scenario_id=adapted.scenario.id,
            status="accepted",
            stored=True,
            quality=adapted.quality,
        )

    def profile(self, profile_id: str) -> TelemetryProfile:
        if not SAFE_PROFILE_ID.fullmatch(profile_id):
            raise UnknownTelemetryProfileError("Unknown customer telemetry profile")
        if not self.profiles_directory.exists():
            raise UnknownTelemetryProfileError("Customer telemetry profile directory is unavailable")
        matches = [
            profile
            for path in self.profiles_directory.glob("*.json")
            if (profile := load_profile(path)).id == profile_id
        ]
        if len(matches) != 1:
            raise UnknownTelemetryProfileError("Unknown customer telemetry profile")
        return matches[0]


__all__ = [
    "TelemetryAdaptationError",
    "TelemetryIngestionService",
    "UnknownTelemetryProfileError",
]
