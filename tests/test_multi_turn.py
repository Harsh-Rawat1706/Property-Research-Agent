import os

import pytest
from langchain_core.messages import HumanMessage

from backend.agents.graph import build_graph
from backend.config.database import create_database_components


pytestmark = pytest.mark.skipif(
    os.getenv("ESTATEIQ_RUN_EXTERNAL_TESTS") != "1",
    reason="Requires configured Groq, Tavily, and Neon credentials.",
)


def test_multi_turn():
    checkpointer_context, store_context = create_database_components()
    with checkpointer_context as checkpointer:
        with store_context as store:
            checkpointer.setup()
            store.setup()
            graph = build_graph(checkpointer, store)
            user_id = "estateiq-multi-turn-test"
            config = {
                "configurable": {
                    "thread_id": "estateiq_user_01",
                    "user_id": user_id,
                }
            }

            first_query = (
                "I want to invest 60 lakh in Delhi. "
                "I prefer apartments and my investment horizon is 7 years."
            )
            result1 = graph.invoke(
                {
                    "user_id": user_id,
                    "user_query": first_query,
                    "messages": [HumanMessage(content=first_query)],
                    "errors": [],
                    "status": "started",
                },
                config=config,
            )
            assert result1["status"] in {
                "completed",
                "completed_with_warnings",
                "needs_clarification",
                "no_budget_validated_localities",
            }

            follow_up = "Change my investment horizon to 10 years."
            result2 = graph.invoke(
                {
                    "messages": [HumanMessage(content=follow_up)]
                },
                config=config,
            )

            assert (
                result2["preferences"].investment_horizon_years == 10
            )

if __name__ == "__main__":
    test_multi_turn()