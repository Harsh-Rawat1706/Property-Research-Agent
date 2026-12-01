import os
from typing import TypedDict
from uuid import uuid4

import psycopg
import pytest
from langgraph.graph import END, START, StateGraph

from backend.agents.graph import build_graph
from backend.config.database import (
    create_database_components,
    postgres_connection_string,
)


pytestmark = pytest.mark.skipif(
    os.getenv("ESTATEIQ_RUN_NEON_INTEGRATION") != "1",
    reason="Set ESTATEIQ_RUN_NEON_INTEGRATION=1 to write isolated Neon test records.",
)


class ProbeState(TypedDict):
    value: str


def test_neon_langgraph_checkpoint_and_memory_persistence() -> None:
    with psycopg.connect(postgres_connection_string()) as connection:
        assert connection.execute("SELECT 1").fetchone() == (1,)

    checkpointer_context, store_context = create_database_components()
    with checkpointer_context as checkpointer:
        with store_context as store:
            checkpointer.setup()
            store.setup()

            estate_graph = build_graph(checkpointer, store)
            assert estate_graph is not None

            builder = StateGraph(ProbeState)
            builder.add_node("persist", lambda state: {"value": state["value"]})
            builder.add_edge(START, "persist")
            builder.add_edge("persist", END)
            graph = builder.compile(
                checkpointer=checkpointer,
                store=store,
            )

            marker = str(uuid4())
            thread_id = f"estateiq-neon-integration-{uuid4()}"
            user_id = f"estateiq-neon-integration-{uuid4()}"
            config = {
                "configurable": {
                    "thread_id": thread_id,
                    "user_id": user_id,
                }
            }

            result = graph.invoke({"value": marker}, config=config)
            assert result["value"] == marker
            assert graph.get_state(config).values["value"] == marker

            namespace = ("users", user_id, "investment_preferences")
            store.put(namespace, "profile", {"integration_marker": marker})
            memory = store.get(namespace, "profile")
            assert memory is not None
            assert memory.value["integration_marker"] == marker
