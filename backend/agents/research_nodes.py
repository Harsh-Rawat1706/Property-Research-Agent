from backend.agents.state import EstateIQState

from backend.services.research_planner import (
    create_research_plan
)

from backend.services.research_executor import (
    execute_research_plan
)


# NODE 3: Create research plan

def research_planning_node(state: EstateIQState) -> dict:
    """
    Create a research plan using budget-validated localities.
    """

    preferences = state["preferences"]
    localities = (
        state.get("discovered_localities")
        or state.get("validated_localities")
        or []
    )

    if not localities:
        raise ValueError(
            "No discovered localities available for research."
        )

    research_plan = create_research_plan(
        preferences=preferences,
        discovered_localities=localities,
        locality_candidates=(
            state["locality_discovery"].candidates
            if state.get("locality_discovery")
            else None
        ),
    )

    print("\n[Node] Research Planning Completed")
    print(f"Selected localities: {localities}")
    print(f"Total research tasks: {len(research_plan.tasks)}")

    return {
        "research_plan": research_plan,
        "status": "research_planned",
    }



# NODE 4: Execute research tasks
def research_execution_node(state: EstateIQState):

    print("\n[Node] Executing research tasks...")

    plan = state["research_plan"]

    results = execute_research_plan(plan)

    successful = sum(
        1 for result in results
        if result.status == "success"
    )

    failed_results = [
        result
        for result in results
        if result.status == "failed"
    ]

    print("Successful tasks:", successful)
    print("Failed tasks:", len(failed_results))

    errors = list(state.get("errors", []))
    errors.extend(
        f"Research task {result.task_id} failed."
        for result in failed_results
    )

    return {
        "research_results": results,
        "errors": errors,
        "status": (
            "research_failed"
            if successful == 0
            else "research_partial"
            if failed_results
            else "research_completed"
        ),
    }