from __future__ import annotations

import asyncio
import os
from typing import TypedDict
from uuid import uuid4

import pytest
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.config import Settings
from app.services.checkpoints import checkpoint_store


class State(TypedDict):
    value: str


def test_postgresql_checkpoint_requires_a_postgres_url() -> None:
    with pytest.raises(ValidationError, match="CHECKPOINT_DATABASE_URL"):
        Settings(checkpoint_backend="postgresql", checkpoint_database_url="sqlite:///bad")


def test_sqlite_checkpoint_survives_reopen(tmp_path) -> None:
    async def run() -> None:
        settings = Settings(runtime_dir=str(tmp_path), checkpoint_backend="sqlite")
        await check_roundtrip(settings, initialize=False)

    asyncio.run(run())


async def check_roundtrip(settings: Settings, *, initialize: bool) -> None:
    builder = StateGraph(State)
    builder.add_node("store", lambda state: {"value": state["value"]})
    builder.add_edge(START, "store")
    builder.add_edge("store", END)
    config = {"configurable": {"thread_id": f"test-{uuid4().hex}"}}
    async with checkpoint_store(settings) as saver:
        if initialize:
            await saver.setup()
        graph = builder.compile(checkpointer=saver)
        await graph.ainvoke({"value": "persisted"}, config)
    async with checkpoint_store(settings) as saver:
        graph = builder.compile(checkpointer=saver)
        state = await graph.aget_state(config)
        assert state.values["value"] == "persisted"


@pytest.mark.skipif(not os.getenv("TEST_CHECKPOINT_DATABASE_URL"), reason="PostgreSQL integration service required")
def test_postgresql_checkpoint_survives_reopen() -> None:
    async def run() -> None:
        settings = Settings(
            checkpoint_backend="postgresql",
            checkpoint_database_url=os.environ["TEST_CHECKPOINT_DATABASE_URL"],
        )
        await check_roundtrip(settings, initialize=True)

    asyncio.run(run())
