from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from openai import APIConnectionError, APIError, APIStatusError, APITimeoutError, RateLimitError

from app.config import Settings
from app.llm import create_chat_model
from app.services.retry import retry_async

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NarrativeDraft:
    text: str
    source: str
    model: str | None = None
    provider: Literal["openai", "openai_compatible", "azure_openai"] | None = None
    fallback_reason: str | None = None


def is_transient_llm_error(error: Exception) -> bool:
    """Retry provider outages/rate limits, never malformed prompts or responses."""

    if isinstance(error, (APIConnectionError, APITimeoutError, RateLimitError, TimeoutError, OSError)):
        return True
    return isinstance(error, APIStatusError) and error.status_code >= 500


class TriageNarrator:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def draft(self, scenario_title: str, triage: dict) -> NarrativeDraft:
        """Use the configured LLM; deterministic evidence remains the source of truth."""
        guidance = triage.get("investigation_guidance", {})
        guidance_available = guidance.get("status") == "available"
        fallback = (
            f"{triage['primary_family_label']} is the primary route at {triage['severity']}. "
            "The decision is based on extracted telemetry; human review is required."
        )
        if guidance_available:
            fallback += " Retrieved sources provide investigation directions, not a root-cause conclusion."
        if not self.settings.llm_enabled or not self.settings.llm_api_key:
            return NarrativeDraft(
                fallback,
                source="deterministic_retrieval_fallback" if guidance_available else "deterministic_fallback",
                fallback_reason="llm_disabled",
            )
        model = create_chat_model(self.settings)
        try:
            if model is None:
                return NarrativeDraft(
                    fallback, source="deterministic_fallback", fallback_reason="model_not_configured"
                )
            messages = [
                SystemMessage(
                    content=(
                        "You are an autonomous-driving triage assistant. Explain only supplied "
                        "evidence and retrieved approved document passages. Do not claim certainty, a root cause, "
                        "or compliance. When a document passage is supplied, cite its exact source ID in square "
                        "brackets when using it. The deterministic route and human approval boundary "
                        "cannot be changed. Request human review."
                    )
                ),
                HumanMessage(
                    content=(
                        f"Case: {scenario_title}\nTriage: {triage}\n"
                        "Give a concise evidence-first explanation and, if sources are supplied, "
                        "two investigation directions grounded in those sources."
                    )
                ),
            ]

            async def invoke_model():
                return await asyncio.wait_for(
                    model.ainvoke(messages), timeout=self.settings.llm_timeout_seconds
                )

            response = await retry_async(
                invoke_model,
                max_attempts=self.settings.llm_max_attempts,
                base_delay_ms=self.settings.outbound_retry_base_delay_ms,
                is_retryable=is_transient_llm_error,
            )
            if response.content:
                return NarrativeDraft(
                    str(response.content),
                    source="llm_with_retrieval" if guidance_available else "llm",
                    model=self.settings.llm_model,
                    provider=self.settings.llm_provider,
                )
            return NarrativeDraft(
                fallback, source="deterministic_fallback", fallback_reason="empty_model_response"
            )
        except (APIError, TimeoutError, OSError, ValueError) as error:
            logger.info("LLM narrative fallback: %s", error)
            return NarrativeDraft(
                fallback,
                source="deterministic_fallback",
                fallback_reason=type(error).__name__,
            )

    async def explain(self, scenario_title: str, triage: dict) -> str:
        """Compatibility helper for callers that need only the text."""
        return (await self.draft(scenario_title, triage)).text
