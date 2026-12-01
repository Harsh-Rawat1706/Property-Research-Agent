
import logging

from backend.schemas.research import (
    ResearchPlan,
    ResearchResult
)

from backend.tools.research_tools import (
    research_property_market,
    research_infrastructure,
    research_connectivity
)

logger = logging.getLogger(__name__)

# Map task categories to their respective tools
TOOL_REGISTRY = {
    "property_market": research_property_market,
    "infrastructure": research_infrastructure,
    "connectivity": research_connectivity
}


def execute_research_plan(
    plan: ResearchPlan
) -> list[ResearchResult]:

    research_results = []

    for task in plan.tasks:

        print(f"\nExecuting: {task.task_id}")
        print(f"Category: {task.category}")

        try:

            # 1. Select the appropriate tool
            selected_tool = TOOL_REGISTRY.get(
                task.category
            )

            if selected_tool is None:
                raise ValueError(
                    f"No tool registered for {task.category}"
                )

            # 2. Execute the tool
            tool_output = selected_tool.invoke({
                "locality": task.locality,
                "city": task.city,
                "search_query": task.search_query,
            })

            # 3. Store successful result
            research_results.append(
                ResearchResult(
                    task_id=task.task_id,
                    category=task.category,
                    search_query=task.search_query,
                    status="success",
                    result=str(tool_output)
                )
            )

            logger.info("Research task %s completed", task.task_id)

        except Exception as error:

            # 4. Store failure without stopping other tasks
            research_results.append(
                ResearchResult(
                    task_id=task.task_id,
                    category=task.category,
                    search_query=task.search_query,
                    status="failed",
                    error=str(error)
                )
            )

            logger.exception("Research task %s failed", task.task_id)

    return research_results
