import json
from copy import deepcopy
from pathlib import Path

import pytest

from app.integrations.telemetry_adapter import (
    TelemetryAdaptationError,
    adapt_telemetry,
    adapt_telemetry_with_quality,
    load_profile,
)

ROOT = Path(__file__).resolve().parents[2]


def test_customer_profile_maps_an_urban_event_to_the_canonical_contract() -> None:
    profile = load_profile(ROOT / "customer_profiles" / "urban-delivery-fleet.json")
    payload = json.loads((ROOT / "samples" / "customer_telemetry" / "urban-delivery-event.json").read_text())

    scenario = adapt_telemetry(profile, payload)

    assert scenario.id == "scenario-urban-0001"
    assert scenario.metadata["customer_profile"] == "urban-delivery-fleet"
    assert scenario.frames[1].metrics["ttc_s"] == 0.7
    assert scenario.labels["primary_failure"] == "safety_conflict"
    assert scenario.metadata["data_quality"]["triage_eligible"] is False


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


def test_adapter_reports_an_eligible_complete_window() -> None:
    profile = load_profile(ROOT / "customer_profiles" / "urban-delivery-fleet.json")

    adapted = adapt_telemetry_with_quality(profile, valid_event_window())

    assert adapted.quality.triage_eligible is True
    assert adapted.quality.pre_event_window_s == 10.0
    assert adapted.quality.post_event_window_s == 5.0
    assert adapted.quality.issues == []
    assert adapted.scenario.metadata["data_quality"]["triage_eligible"] is True


def test_adapter_marks_missing_metrics_ineligible_without_hiding_them() -> None:
    profile = load_profile(ROOT / "customer_profiles" / "urban-delivery-fleet.json")
    payload = valid_event_window()
    del payload["telemetry"]["samples"][7]["signals"]["ttc_seconds"]

    adapted = adapt_telemetry_with_quality(profile, payload)

    assert adapted.quality.triage_eligible is False
    assert adapted.quality.missing_metric_samples == {"ttc_s": 1}
    assert {issue.code for issue in adapted.quality.issues} == {"missing_metric_samples"}


def test_adapter_rejects_unsafe_scenario_identifiers() -> None:
    profile = load_profile(ROOT / "customer_profiles" / "urban-delivery-fleet.json")
    payload = valid_event_window()
    payload["incident"]["id"] = "../outside"

    with pytest.raises(TelemetryAdaptationError, match="unsupported characters"):
        adapt_telemetry(profile, payload)
