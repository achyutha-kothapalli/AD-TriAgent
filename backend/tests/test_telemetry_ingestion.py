import json
from copy import deepcopy
from pathlib import Path

import pytest

from app.scenarios.repository import ScenarioRepository
from app.services.telemetry_ingestion import (
    TelemetryIngestionService,
    UnknownTelemetryProfileError,
)

ROOT = Path(__file__).resolve().parents[2]


def valid_event_window() -> dict:
    payload = json.loads(
        (ROOT / "samples" / "customer_telemetry" / "urban-delivery-event.json").read_text()
    )
    template = payload["telemetry"]["samples"][0]
    payload["telemetry"]["samples"] = []
    for index in range(151):
        frame = deepcopy(template)
        frame["timestamp_s"] = round(-10 + index * 0.1, 1)
        payload["telemetry"]["samples"].append(frame)
    payload["disengagement"]["frame_index"] = 100
    return payload


def test_ingestion_persists_only_quality_eligible_customer_scenarios(tmp_path: Path) -> None:
    repository = ScenarioRepository(tmp_path / "generated", tmp_path / "ingested")
    service = TelemetryIngestionService(ROOT / "customer_profiles", repository)

    result = service.ingest("urban-delivery-fleet", valid_event_window())

    assert result.status == "accepted"
    assert result.stored is True
    stored = repository.get(result.scenario_id)
    assert stored is not None
    assert stored.metadata["data_quality"]["triage_eligible"] is True
    assert (tmp_path / "ingested" / f"{result.scenario_id}.json").exists()


def test_ingestion_does_not_persist_packets_that_fail_quality_checks(tmp_path: Path) -> None:
    repository = ScenarioRepository(tmp_path / "generated", tmp_path / "ingested")
    service = TelemetryIngestionService(ROOT / "customer_profiles", repository)
    incomplete = json.loads(
        (ROOT / "samples" / "customer_telemetry" / "urban-delivery-event.json").read_text()
    )

    result = service.ingest("urban-delivery-fleet", incomplete)

    assert result.status == "rejected_data_quality"
    assert result.stored is False
    assert repository.get(result.scenario_id) is None


def test_ingestion_rejects_unknown_profiles_without_resolving_a_file_path(tmp_path: Path) -> None:
    service = TelemetryIngestionService(
        ROOT / "customer_profiles",
        ScenarioRepository(tmp_path / "generated", tmp_path / "ingested"),
    )

    with pytest.raises(UnknownTelemetryProfileError, match="Unknown customer telemetry profile"):
        service.ingest("../customer-profile", {})
    assert service.scenarios.get("../customer-scenario") is None
