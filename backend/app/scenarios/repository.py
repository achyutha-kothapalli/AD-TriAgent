from __future__ import annotations

import json
import re
from pathlib import Path

from app.models import ScenarioRecord


class ScenarioRepository:
    """Read a generated baseline plus an optional writable customer-ingestion overlay."""

    _SAFE_SCENARIO_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")

    def __init__(self, directory: Path, writable_directory: Path | None = None) -> None:
        self.directory = directory
        self.writable_directory = writable_directory

    @property
    def directories(self) -> list[Path]:
        return [self.directory, *([self.writable_directory] if self.writable_directory else [])]

    def all(self) -> list[ScenarioRecord]:
        scenarios: dict[str, ScenarioRecord] = {}
        for directory in self.directories:
            if not directory.exists():
                continue
            for path in sorted(directory.glob("scenario-*.json")):
                scenario = ScenarioRecord.model_validate_json(path.read_text(encoding="utf-8"))
                scenarios[scenario.id] = scenario
        return [scenarios[scenario_id] for scenario_id in sorted(scenarios)]

    def get(self, scenario_id: str) -> ScenarioRecord | None:
        if not self._SAFE_SCENARIO_ID.fullmatch(scenario_id):
            return None
        for directory in reversed(self.directories):
            path = directory / f"{scenario_id}.json"
            if path.exists():
                return ScenarioRecord.model_validate_json(path.read_text(encoding="utf-8"))
        return None

    def upsert(self, scenario: ScenarioRecord) -> ScenarioRecord:
        """Persist only to the configured runtime overlay using an atomic replacement."""

        if self.writable_directory is None:
            raise RuntimeError("Scenario repository has no writable ingestion directory")
        self._validate_scenario_id(scenario.id)
        self.writable_directory.mkdir(parents=True, exist_ok=True)
        destination = self.writable_directory / f"{scenario.id}.json"
        temporary = destination.with_suffix(".json.tmp")
        temporary.write_text(scenario.model_dump_json(indent=2), encoding="utf-8")
        temporary.replace(destination)
        return scenario

    def public_summary(self, scenario: ScenarioRecord) -> dict:
        return {
            "id": scenario.id,
            "title": scenario.title,
            "source": scenario.source,
            "event_frame": scenario.event_frame,
            "metadata": scenario.metadata,
        }

    def write_index(self) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        index = [self.public_summary(scenario) for scenario in self.all()]
        (self.directory / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")

    @classmethod
    def _validate_scenario_id(cls, scenario_id: str) -> None:
        if not cls._SAFE_SCENARIO_ID.fullmatch(scenario_id):
            raise ValueError("Scenario ID contains unsupported characters")
