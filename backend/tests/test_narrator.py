import asyncio
from types import SimpleNamespace

import app.services.narrator as narrator_module
from app.config import Settings
from app.services.narrator import TriageNarrator


class EventuallyAvailableModel:
    def __init__(self) -> None:
        self.calls = 0

    async def ainvoke(self, _: list) -> SimpleNamespace:
        self.calls += 1
        if self.calls == 1:
            raise TimeoutError("provider timed out")
        return SimpleNamespace(content="Evidence supports a human-reviewed safety investigation.")


class UnavailableModel:
    def __init__(self) -> None:
        self.calls = 0

    async def ainvoke(self, _: list) -> SimpleNamespace:
        self.calls += 1
        raise TimeoutError("provider timed out")


def narrator_settings() -> Settings:
    return Settings(
        llm_enabled=True,
        llm_api_key="test-key",
        llm_model="test-model",
        llm_timeout_seconds=1,
        llm_max_attempts=2,
        outbound_retry_base_delay_ms=0,
    )


def triage_payload() -> dict:
    return {
        "primary_family_label": "Safety-critical conflict",
        "severity": "P1",
        "investigation_guidance": {"status": "no_match"},
    }


def test_narrator_retries_a_transient_timeout_then_returns_llm_prose(monkeypatch) -> None:
    model = EventuallyAvailableModel()
    monkeypatch.setattr(narrator_module, "create_chat_model", lambda _: model)

    draft = asyncio.run(TriageNarrator(narrator_settings()).draft("Test case", triage_payload()))

    assert model.calls == 2
    assert draft.source == "llm"
    assert draft.provider == "openai"
    assert draft.text == "Evidence supports a human-reviewed safety investigation."


def test_narrator_uses_deterministic_fallback_after_bounded_timeouts(monkeypatch) -> None:
    model = UnavailableModel()
    monkeypatch.setattr(narrator_module, "create_chat_model", lambda _: model)

    draft = asyncio.run(TriageNarrator(narrator_settings()).draft("Test case", triage_payload()))

    assert model.calls == 2
    assert draft.source == "deterministic_fallback"
    assert draft.fallback_reason == "TimeoutError"
    assert "human review is required" in draft.text
