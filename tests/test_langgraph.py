import os

import pytest
from backend.agents.graph import build_graph
from backend.config.database import create_database_components
from langchain_core.messages import HumanMessage


pytestmark = pytest.mark.skipif(
    os.getenv("ESTATEIQ_RUN_EXTERNAL_TESTS") != "1",
    reason="Requires configured Groq, Tavily, and Neon credentials.",
)


def test_estateiq_graph():
    checkpointer_context, store_context = create_database_components()
    with checkpointer_context as checkpointer:
        with store_context as store:
            checkpointer.setup()
            store.setup()
            graph = build_graph(checkpointer, store)

            query = (
                "I want to invest 60 lakh in Delhi. "
                "I prefer apartments and my investment horizon is 7 years."
            )
            config = {
                "configurable": {
                    "thread_id": "estateiq_langgraph_integration",
                    "user_id": "estateiq-langgraph-test",
                }
            }
            result = graph.invoke(
                {
                    "user_id": config["configurable"]["user_id"],
                    "user_query": query,
                    "messages": [HumanMessage(content=query)],
                    "errors": [],
                    "status": "started",
                },
                config=config,
            )

            assert result["status"] in {
                "completed",
                "completed_with_warnings",
                "no_budget_validated_localities",
            }
            saved_state = graph.get_state(config)
            assert saved_state.values["status"] == result["status"]
            assert list(graph.get_state_history(config))


if __name__ == "__main__":
    test_estateiq_graph()