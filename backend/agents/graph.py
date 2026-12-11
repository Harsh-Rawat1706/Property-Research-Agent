from langgraph.graph import StateGraph, START, END

from backend.agents.state import EstateIQState

from backend.agents.preference_nodes import (
    preference_extraction_node,
    completeness_node,
    clarification_node
)

from backend.agents.research_nodes import (
    research_planning_node,
    research_execution_node
)

from backend.agents.post_research_nodes import (
    evidence_aggregation_node,
    evidence_quality_node,
    report_generation_node
)
from backend.agents.locality_nodes import (
    locality_discovery_node,
    price_validation_node,
)

# Conditional routing
def route_after_completeness(state: EstateIQState):

    if state["status"] == "ready_for_research":
        return "ready"

    return "incomplete"


def route_after_locality_discovery(state: EstateIQState) -> str:
    if state.get("status") == "locality_needs_clarification":
        return "clarify_locality"
    return "validate_prices"


def route_after_price_validation(state: EstateIQState) -> str:
    report = state.get("price_validation_report")
    if report is not None and report.results:
        return "continue_research"

    return "stop_research"


def route_after_research_execution(state: EstateIQState) -> str:
    if any(
        result.status == "success"
        for result in state.get("research_results", [])
    ):
        return "continue_research"
    return "stop_research"


# Create graph
builder = StateGraph(EstateIQState)


# Register all nodes
builder.add_node(
    "preference_extraction",
    preference_extraction_node
)

builder.add_node(
    "completeness",
    completeness_node
)

builder.add_node(
    "research_planning",
    research_planning_node
)

builder.add_node(
    "research_execution",
    research_execution_node
)

builder.add_node(
    "evidence_aggregation",
    evidence_aggregation_node
)

builder.add_node(
    "evidence_quality",
    evidence_quality_node
)

builder.add_node(
    "report_generation",
    report_generation_node
)

builder.add_node(
    "clarification",
    clarification_node
)

builder.add_node(
    "locality_discovery",
    locality_discovery_node,
)

builder.add_node(
    "price_validation",
    price_validation_node,
)

builder.add_edge(START, "preference_extraction")

builder.add_edge(
    "preference_extraction",
    "completeness",
)

builder.add_conditional_edges(
    "completeness",
    route_after_completeness,
    {
        "ready": "locality_discovery",
        "incomplete": "clarification",
    },
)

builder.add_edge(
    "clarification",
    "preference_extraction",
)

builder.add_conditional_edges(
    "locality_discovery",
    route_after_locality_discovery,
    {
        "clarify_locality": "clarification",
        "validate_prices": "price_validation",
    },
)

builder.add_conditional_edges(
    "price_validation",
    route_after_price_validation,
    {
        "continue_research": "research_planning",
        "stop_research": END,
    },
)

builder.add_edge("research_planning", "research_execution")
builder.add_conditional_edges(
    "research_execution",
    route_after_research_execution,
    {
        "continue_research": "evidence_aggregation",
        "stop_research": END,
    },
)
builder.add_edge("evidence_aggregation", "evidence_quality")
builder.add_edge("evidence_quality", "report_generation")
builder.add_edge("report_generation", END)


def build_graph(checkpointer, store=None):
    return builder.compile(
        checkpointer=checkpointer,
        store=store,
    )