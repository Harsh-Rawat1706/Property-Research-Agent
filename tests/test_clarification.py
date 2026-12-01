import os

import pytest
from langgraph.types import Command

from backend.agents.graph import build_graph
from backend.config.database import create_database_components


pytestmark = pytest.mark.skipif(
    os.getenv("ESTATEIQ_RUN_EXTERNAL_TESTS") != "1",
    reason="Requires configured Groq, Tavily, and Neon credentials.",
)


def test_clarification_workflow():
    checkpointer_context, store_context = create_database_components()
    with checkpointer_context as checkpointer:
        with store_context as store:
            checkpointer.setup()
            store.setup()
            graph = build_graph(checkpointer, store)

            initial_state = {
                "user_id": "clarification-test-user",
                "user_query": "I want to invest 60 lakh in Delhi.",
                "errors": [],
                "status": "started",
            }
            config = {
                "configurable": {
                    "thread_id": "estateiq_clarification_test_01",
                    "user_id": "clarification-test-user",
                }
            }

            paused_result = graph.invoke(initial_state, config=config)
            interrupts = paused_result.get("__interrupt__", ())
            if not interrupts:
                pytest.fail("Graph did not pause for clarification.")

            final_result = graph.invoke(
                Command(resume=(
                    "I prefer apartments and my investment horizon is 7 years."
                )),
                config=config,
            )

            assert final_result["status"] in {
                "completed",
                "completed_with_warnings",
                "no_budget_validated_localities",
            }


if __name__ == "__main__":
    test_clarification_workflow()