"""Run LangGraph's PostgreSQL schema setup once as a release operation."""

import asyncio

from app.config import get_settings
from app.services.checkpoints import checkpoint_store


async def setup() -> None:
    settings = get_settings()
    if settings.checkpoint_backend != "postgresql":
        raise ValueError("Set CHECKPOINT_BACKEND=postgresql before running checkpoint setup")
    async with checkpoint_store(settings) as saver:
        await saver.setup()


if __name__ == "__main__":
    asyncio.run(setup())
