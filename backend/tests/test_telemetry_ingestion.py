import json
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.ingestion import router as ingestion_router
from app.models import Principal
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


class IngestionAuthorizer:
    def authenticate(self, _: str | None) -> Principal:
        return Principal(
            subject="operator-1",
            display_name="Triage Operator",
            roles=["triage_operator"],
            auth_mode="oidc",
        )

    def allows(self, _: Principal, permission: str) -> bool:
        return permission == "scenario:ingest"


class RecordingAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, _: Principal, **event: object) -> None:
        self.events.append(event)


def test_ingestion_api_persists_eligible_packet_and_audits_safe_metadata(tmp_path: Path) -> None:
    repository = ScenarioRepository(tmp_path / "generated", tmp_path / "ingested")
    api = FastAPI()
    api.state.ingestion = TelemetryIngestionService(ROOT / "customer_profiles", repository)
    api.state.authorizer = IngestionAuthorizer()
    api.state.audit = RecordingAudit()
    api.include_router(ingestion_router)

    with TestClient(api) as client:
        response = client.post("/api/ingestion/urban-delivery-fleet/events", json=valid_event_window())

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert api.state.audit.events == [
        {
            "action": "scenario.ingest",
            "resource_type": "scenario",
            "resource_id": "scenario-urban-0001",
            "outcome": "success",
            "request_id": None,
            "details": {
                "profile_id": "urban-delivery-fleet",
                "stored": True,
                "triage_eligible": True,
                "quality_issue_count": 0,
            },
        }
    ]
