"""Lifespan-owned LangGraph checkpoint backends; setup is an operator action."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.config import Settings


@asynccontextmanager
async def checkpoint_store(settings: Settings) -> AsyncIterator[BaseCheckpointSaver]:
    if settings.checkpoint_backend == "sqlite":
        async with AsyncSqliteSaver.from_conn_string(
            str(settings.runtime_path / "langgraph_checkpoints.sqlite")
        ) as saver:
            await saver.setup()
            yield saver
        return

    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    assert settings.checkpoint_database_url is not None
    connection_url = settings.checkpoint_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    async with AsyncConnectionPool(
        conninfo=connection_url,
        min_size=1,
        max_size=5,
        open=False,
        kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0},
    ) as pool:
        yield AsyncPostgresSaver(pool)
