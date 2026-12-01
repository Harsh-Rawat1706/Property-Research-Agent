from backend.config.database import create_database_components
from backend.agents.graph import build_graph


def main() -> None:
    checkpointer_context, store_context = create_database_components()
    config = {
        "configurable": {
            "thread_id": "estateiq_restart_test_01"
        }
    }

    with checkpointer_context as checkpointer:
        with store_context as store:
            graph = build_graph(checkpointer, store)
            saved_state = graph.get_state(config)

            print("Checkpoint found:", bool(saved_state.values))
            print("Graph status:", saved_state.values.get("status"))
            print("Pending nodes:", saved_state.next)


if __name__ == "__main__":
    main()