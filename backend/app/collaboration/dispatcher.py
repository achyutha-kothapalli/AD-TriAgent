from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings
from app.services.retry import retry_async


def is_transient_slack_error(error: Exception) -> bool:
    """Retry temporary transport, rate-limit, and upstream-service failures only."""

    if isinstance(error, (httpx.TimeoutException, httpx.TransportError)):
        return True
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code == 429 or error.response.status_code >= 500
    return False


class SlackNotifier:
    """Best-effort Slack notification; the local case timeline is authoritative."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def dispatch(self, case: dict[str, Any], event: dict[str, str]) -> list[dict[str, str]]:
        outcomes = [
            {"connector": "local", "status": "recorded"},
            await self._slack(case, event),
        ]
        return outcomes

    async def _slack(self, case: dict[str, Any], event: dict[str, str]) -> dict[str, str]:
        if not self.settings.slack_webhook_url:
            return {"connector": "slack", "status": "not_configured"}
        message = f"[AD triage {case['id']}] {event['actor']}: {event['message']}"

        async def post_message() -> None:
            async with httpx.AsyncClient(timeout=self.settings.slack_timeout_seconds) as client:
                response = await client.post(self.settings.slack_webhook_url, json={"text": message})
                response.raise_for_status()

        try:
            await retry_async(
                post_message,
                max_attempts=self.settings.slack_max_attempts,
                base_delay_ms=self.settings.outbound_retry_base_delay_ms,
                is_retryable=is_transient_slack_error,
            )
            return {"connector": "slack", "status": "sent"}
        except httpx.HTTPError:
            return {"connector": "slack", "status": "failed"}
