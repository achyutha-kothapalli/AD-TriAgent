"""Validate rendered Kubernetes application boundaries without a cluster."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

ROOT = Path(__file__).resolve().parents[2]
KUBECTL = shutil.which("kubectl")


def test_ci_fixture_can_triage_without_external_services(tmp_path, monkeypatch) -> None:
    fixture_directory = Path(__file__).parent / "fixtures" / "kubernetes"
    monkeypatch.setenv("DATA_DIR", str(fixture_directory))
    monkeypatch.setenv("RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("INGESTED_SCENARIO_DIR", str(tmp_path / "runtime" / "ingested"))
    monkeypatch.setenv("AUTH_MODE", "disabled")
    monkeypatch.setenv("LLM_ENABLED", "false")
    monkeypatch.setenv("MLFLOW_ENABLED", "false")
    monkeypatch.setenv("RAG_BACKEND", "tfidf")
    monkeypatch.setenv("CASE_STORE_BACKEND", "json")
    monkeypatch.setenv("CHECKPOINT_BACKEND", "sqlite")
    monkeypatch.setenv("GRAPH_BACKEND", "networkx")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            response = client.post("/api/scenarios/scenario-smoke/triage")
            assert response.status_code == 200
            case = response.json()
            assert case["human_review"]["status"] == "pending"
            assert case["workflow"]["state"] == "awaiting_human_review"
    finally:
        get_settings.cache_clear()


@pytest.mark.skipif(KUBECTL is None, reason="kubectl required to render Kustomize manifests")
def test_local_kustomize_keeps_backend_single_writer_and_private() -> None:
    result = subprocess.run(
        [KUBECTL, "kustomize", str(ROOT / "kubernetes" / "overlays" / "local")],
        check=True,
        capture_output=True,
        text=True,
    )
    resources = [resource for resource in yaml.safe_load_all(result.stdout) if resource]
    objects = {(item["kind"], item["metadata"]["name"]): item for item in resources}

    backend = objects[("Deployment", "triagent-backend")]
    assert backend["spec"]["replicas"] == 1
    assert backend["spec"]["strategy"]["type"] == "Recreate"
    pod = backend["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    assert pod["securityContext"]["runAsNonRoot"] is True
    container = pod["containers"][0]
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert container["livenessProbe"]["httpGet"]["path"] == "/live"
    assert container["readinessProbe"]["exec"]["command"]
    assert objects[("PersistentVolumeClaim", "triagent-data")]["spec"]["accessModes"] == [
        "ReadWriteOnce"
    ]
    assert all(
        item["spec"]["type"] == "ClusterIP" for item in resources if item["kind"] == "Service"
    )
    assert not any(item["kind"] in {"Ingress", "HorizontalPodAutoscaler"} for item in resources)
    config = objects[("ConfigMap", "triagent-backend-config")]["data"]
    assert config["AUTH_MODE"] == "disabled"  # Local, synthetic-only demo.
    assert config["LLM_ENABLED"] == "false"
