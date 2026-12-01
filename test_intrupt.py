from backend.config.database import create_database_components
from backend.agents.graph import build_graph
from langchain_core.messages import HumanMessage


def main() -> None:
    user_id = "clarification_test_user"
    config = {
        "configurable": {
            "thread_id": "estateiq_restart_test_01",
            "user_id": user_id,
        }
    }
    checkpointer_context, store_context = create_database_components()

    with checkpointer_context as checkpointer:
        with store_context as store:
            checkpointer.setup()
            store.setup()
            graph = build_graph(checkpointer, store)
            query = "I want to invest 60 lakh in Delhi."
            result = graph.invoke(
                {
                    "user_id": user_id,
                    "user_query": query,
                    "messages": [HumanMessage(content=query)],
                    "errors": [],
                    "status": "started"
                },
                config=config
            )

            print("\nExecution status:", result["status"])
            saved_state = graph.get_state(config)
            print("Checkpoint values found:", bool(saved_state.values))
            print("Pending nodes:", saved_state.next)
            print("Interrupt data:", result.get("__interrupt__"))


if __name__ == "__main__":
    main()
