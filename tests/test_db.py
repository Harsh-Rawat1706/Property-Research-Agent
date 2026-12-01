import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver
from langchain_core.messages import HumanMessage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.agents.graph import build_graph

load_dotenv()

def main() -> None:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL is required for this integration script.")

    config = {
        "configurable": {
            "thread_id": "estateiq_neon_test_01"
        }
    }

    with PostgresSaver.from_conn_string(database_url) as checkpointer:
        checkpointer.setup()
        estateiq_graph = build_graph(checkpointer)

        query = (
            "I want to invest 60 lakh in Delhi. "
            "I prefer apartments and my investment horizon is 7 years."
        )
        result = estateiq_graph.invoke(
            {
                "user_id": "database_test_user",
                "user_query": query,
                "messages": [HumanMessage(content=query)],
                "errors": [],
                "status": "started"
            },
            config=config
        )

        print("Graph execution status:", result["status"])
        saved_state = estateiq_graph.get_state(config)
        print("Checkpoint saved:", bool(saved_state.values))
        print("Thread ID:", config["configurable"]["thread_id"])


if __name__ == "__main__":
    main()