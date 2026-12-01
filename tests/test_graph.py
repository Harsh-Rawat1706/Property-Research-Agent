
import uuid
from pprint import pprint

from backend.agents.graph import build_graph
from backend.config.database import create_database_components


def main():

    # Fresh thread for every test run
    thread_id = str(uuid.uuid4())

    config = {
        "configurable": {
            "thread_id": thread_id,
            "user_id": "test_user_001",
        }
    }

    user_query = (
        "I want to invest 60 lakh in Delhi. "
        "I prefer apartments and my investment horizon "
        "is 7 years. My risk tolerance is medium."
    )

    print("\n========== ESTATEIQ GRAPH TEST ==========")
    print(f"Thread ID: {thread_id}")
    print(f"User Query: {user_query}")

    checkpointer_context, store_context = (
        create_database_components()
    )

    with checkpointer_context as checkpointer:
        with store_context as store:

            # Initialize database tables
            checkpointer.setup()
            store.setup()

            # Build graph
            graph = build_graph(
                checkpointer=checkpointer,
                store=store,
            )

            # Initial graph state
            initial_state = {
                "user_id": "test_user_001",
                "user_query": user_query,
                "messages": [],
                "errors": [],
            }

            print("\nStarting EstateIQ workflow...\n")

            # Execute graph
            result = graph.invoke(
                initial_state,
                config=config,
            )

            print("\n========== FINAL GRAPH RESULT ==========")

            print("\nStatus:")
            print(result.get("status"))

            print("\nDiscovered Localities:")
            pprint(result.get("discovered_localities", []))

            print("\nValidated Localities:")
            pprint(result.get("validated_localities", []))

            # Research plan
            research_plan = result.get("research_plan")

            if research_plan:
                print("\nResearch Tasks:")
                for task in research_plan.tasks:
                    print(
                        f"- {task.task_id}: "
                        f"{task.category} | "
                        f"{task.locality}"
                    )

            # Evidence
            evidence = result.get("evidence_items", [])

            print(f"\nTotal Evidence: {len(evidence)}")

            # Report
            report = result.get("report")

            if report:
                print("\n========== ESTATEIQ REPORT ==========")
                pprint(report.model_dump())
            else:
                print("\nNo final report was generated.")

            print("\n========== TEST COMPLETED ==========")


if __name__ == "__main__":
    main()
