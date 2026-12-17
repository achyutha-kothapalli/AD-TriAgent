from __future__ import annotations

import asyncio
from typing import Self

import httpx

import app.collaboration.dispatcher as dispatcher_module
from app.collaboration.dispatcher import SlackNotifier
from app.config import Settings


class RetryingClient:
    def __init__(self) -> None:
        self.calls = 0

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def post(self, url: str, json: dict[str, str]) -> httpx.Response:
        self.calls += 1
        if self.calls == 1:
            raise httpx.ConnectError("temporary network failure")
        return httpx.Response(200, request=httpx.Request("POST", url))


class RejectedClient(RetryingClient):
    async def post(self, url: str, json: dict[str, str]) -> httpx.Response:
        self.calls += 1
        return httpx.Response(400, request=httpx.Request("POST", url))


def notifier_settings(**values: object) -> Settings:
    return Settings(
        slack_webhook_url="https://hooks.example.test/triage",
        slack_timeout_seconds=1,
        slack_max_attempts=2,
        outbound_retry_base_delay_ms=0,
        **values,
    )


def case() -> dict:
    return {"id": "case-scenario-001"}


def event() -> dict[str, str]:
    return {"actor": "Triage workflow", "message": "Case awaits human review"}


def test_slack_notifier_retries_transient_delivery_errors(monkeypatch) -> None:
    client = RetryingClient()
    monkeypatch.setattr(dispatcher_module.httpx, "AsyncClient", lambda **_: client)

    outcomes = asyncio.run(SlackNotifier(notifier_settings()).dispatch(case(), event()))

    assert client.calls == 2
    assert outcomes == [
        {"connector": "local", "status": "recorded"},
        {"connector": "slack", "status": "sent"},
    ]


def test_slack_notifier_does_not_retry_non_transient_rejection(monkeypatch) -> None:
    client = RejectedClient()
    monkeypatch.setattr(dispatcher_module.httpx, "AsyncClient", lambda **_: client)

    outcomes = asyncio.run(SlackNotifier(notifier_settings()).dispatch(case(), event()))

    assert client.calls == 1
    assert outcomes[-1] == {"connector": "slack", "status": "failed"}
