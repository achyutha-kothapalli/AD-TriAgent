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


def render_overlay(name: str) -> list[dict]:
    result = subprocess.run(
        [KUBECTL, "kustomize", str(ROOT / "kubernetes" / "overlays" / name)],
        check=True,
        capture_output=True,
        text=True,
    )
    return [resource for resource in yaml.safe_load_all(result.stdout) if resource]


@pytest.mark.skipif(KUBECTL is None, reason="kubectl required to render Kustomize manifests")
def test_local_kustomize_keeps_backend_single_writer_and_private() -> None:
    resources = render_overlay("local")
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


@pytest.mark.skipif(KUBECTL is None, reason="kubectl required to render Kustomize manifests")
@pytest.mark.parametrize("overlay", ["aws", "aws-secrets"])
def test_aws_overlay_uses_encrypted_retained_storage_and_no_public_service(overlay: str) -> None:
    resources = render_overlay(overlay)
    objects = {(item["kind"], item["metadata"]["name"]): item for item in resources}
    backend = objects[("Deployment", "triagent-backend")]
    assert backend["spec"]["replicas"] == 1
    assert backend["spec"]["strategy"]["type"] == "Recreate"
    storage = objects[("StorageClass", "triagent-ebs-gp3")]
    assert storage["provisioner"] == "ebs.csi.aws.com"
    assert storage["parameters"]["encrypted"] == "true"
    assert storage["reclaimPolicy"] == "Retain"
    assert objects[("PersistentVolumeClaim", "triagent-data")]["spec"]["storageClassName"] == "triagent-ebs-gp3"
    assert ("NetworkPolicy", "triagent-backend-ingress") in objects
    assert all(item["spec"]["type"] == "ClusterIP" for item in resources if item["kind"] == "Service")
    assert not any(item["kind"] in {"Ingress", "HorizontalPodAutoscaler"} for item in resources)
    if overlay == "aws-secrets":
        assert objects[("SecretProviderClass", "triagent-aws-secrets")]["spec"]["provider"] == "aws"
        pod = backend["spec"]["template"]["spec"]
        assert pod["serviceAccountName"] == "triagent-backend-aws"
        assert pod["containers"][0]["env"][0]["valueFrom"]["secretKeyRef"]["name"] == "triagent-external-model"


@pytest.mark.skipif(KUBECTL is None, reason="kubectl required to render Kustomize manifests")
@pytest.mark.parametrize("overlay", ["azure", "azure-secrets"])
def test_azure_overlay_uses_retained_disk_and_no_public_service(overlay: str) -> None:
    resources = render_overlay(overlay)
    objects = {(item["kind"], item["metadata"]["name"]): item for item in resources}
    backend = objects[("Deployment", "triagent-backend")]
    assert backend["spec"]["replicas"] == 1
    assert backend["spec"]["strategy"]["type"] == "Recreate"
    storage = objects[("StorageClass", "triagent-azure-disk")]
    assert storage["provisioner"] == "disk.csi.azure.com"
    assert storage["parameters"]["skuName"] == "StandardSSD_LRS"
    assert storage["reclaimPolicy"] == "Retain"
    assert objects[("PersistentVolumeClaim", "triagent-data")]["spec"]["storageClassName"] == "triagent-azure-disk"
    assert ("NetworkPolicy", "triagent-backend-ingress") in objects
    assert all(item["spec"]["type"] == "ClusterIP" for item in resources if item["kind"] == "Service")
    assert not any(item["kind"] in {"Ingress", "HorizontalPodAutoscaler"} for item in resources)
    if overlay == "azure-secrets":
        assert objects[("SecretProviderClass", "triagent-azure-secrets")]["spec"]["provider"] == "azure"
        pod = backend["spec"]["template"]["spec"]
        assert pod["serviceAccountName"] == "triagent-backend-azure"
        assert backend["spec"]["template"]["metadata"]["labels"]["azure.workload.identity/use"] == "true"
        assert pod["containers"][0]["env"][0]["valueFrom"]["secretKeyRef"]["name"] == "triagent-external-model"


@pytest.mark.skipif(KUBECTL is None, reason="kubectl required to render Kustomize manifests")
@pytest.mark.parametrize("overlay", ["aws-postgres", "azure-postgres"])
def test_postgres_overlays_reference_secrets_and_preserve_single_writer(overlay: str) -> None:
    resources = render_overlay(overlay)
    objects = {(item["kind"], item["metadata"]["name"]): item for item in resources}
    config = objects[("ConfigMap", "triagent-backend-config")]["data"]
    assert config["CASE_STORE_BACKEND"] == config["CHECKPOINT_BACKEND"] == "postgresql"
    backend = objects[("Deployment", "triagent-backend")]
    assert backend["spec"]["replicas"] == 1
    assert backend["spec"]["strategy"]["type"] == "Recreate"
    env = backend["spec"]["template"]["spec"]["containers"][0]["env"]
    refs = {item["name"]: item["valueFrom"]["secretKeyRef"] for item in env}
    for name in ("DATABASE_URL", "CHECKPOINT_DATABASE_URL"):
        assert refs[name] == {"name": "triagent-runtime-databases", "key": name}
    assert not any(item["kind"] in {"Secret", "Job"} for item in resources)


@pytest.mark.parametrize(
    ("filename", "secret_name", "secret_key"),
    [
        ("case-migration.yaml", "triagent-case-migration", "DATABASE_URL"),
        ("checkpoint-setup.yaml", "triagent-checkpoint-migration", "CHECKPOINT_DATABASE_URL"),
    ],
)
def test_database_jobs_are_operator_run_and_use_secret_references(
    filename: str, secret_name: str, secret_key: str
) -> None:
    job = yaml.safe_load((ROOT / "kubernetes" / "jobs" / filename).read_text())
    assert job["kind"] == "Job"
    assert job["metadata"]["generateName"].startswith("triagent-")
    assert job["spec"]["backoffLimit"] == 0
    pod = job["spec"]["template"]["spec"]
    assert pod["restartPolicy"] == "Never"
    assert pod["automountServiceAccountToken"] is False
    assert pod["securityContext"]["runAsNonRoot"] is True
    container = pod["containers"][0]
    assert container["image"].startswith("example.invalid/")
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    secret = next(item for item in container["env"] if item["name"] == secret_key)
    assert secret["valueFrom"]["secretKeyRef"] == {"name": secret_name, "key": secret_key}
