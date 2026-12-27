from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.health import router


class ReadyScenarios:
    def all(self) -> list:
        return []


class ReadyCases:
    def all(self) -> list:
        return []


class DegradedRetriever:
    def catalog(self) -> dict:
        return {"backend": "tfidf", "degraded": True}


class UnavailableScenarios:
    def all(self) -> list:
        raise OSError("simulated storage outage")


def readiness_app(scenarios) -> FastAPI:
    app = FastAPI()
    app.state.scenarios = scenarios
    app.state.cases = ReadyCases()
    app.state.retriever = DegradedRetriever()
    app.include_router(router)
    return app


def test_readiness_reports_serving_local_fallback_as_degraded() -> None:
    with TestClient(readiness_app(ReadyScenarios())) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["components"][-1] == {
        "name": "investigation_guidance",
        "status": "degraded",
        "detail": "Approved local retrieval fallback is serving guidance.",
    }


def test_readiness_returns_503_when_core_state_cannot_be_read() -> None:
    with TestClient(readiness_app(UnavailableScenarios())) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json()["detail"] == "Core triage state is unavailable"


def test_liveness_remains_available_when_scenario_storage_fails() -> None:
    with TestClient(readiness_app(UnavailableScenarios())) as client:
        response = client.get("/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
