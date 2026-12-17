"""Small, bounded retry helper for explicitly transient outbound calls."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

Result = TypeVar("Result")


async def retry_async(
    operation: Callable[[], Awaitable[Result]],
    *,
    max_attempts: int,
    base_delay_ms: int,
    is_retryable: Callable[[Exception], bool],
) -> Result:
    """Retry only caller-classified transient failures with capped exponential delay."""

    if max_attempts < 1:
        raise ValueError("max_attempts must be at least one")
    for attempt in range(1, max_attempts + 1):
        try:
            return await operation()
        except Exception as error:
            if attempt == max_attempts or not is_retryable(error):
                raise
            await asyncio.sleep((base_delay_ms * 2 ** (attempt - 1)) / 1000)
    raise AssertionError("retry_async must return or raise")
