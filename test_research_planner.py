from backend.schemas.preferences import InvestmentPreferences
from backend.services.research_planner import create_research_plan

preferences = InvestmentPreferences(
    budget_inr=6000000,
    preferred_cities=["Delhi"],
    preferred_localities=[],
    property_type="apartment",
    investment_horizon_years=7,
    risk_tolerance="medium"
)

plan = create_research_plan(
    preferences,
    discovered_localities=[
        "Dwarka",
        "Rohini",
        "Dwarka"
    ]
)

print("Total tasks:", len(plan.tasks))

for task in plan.tasks:
    print(
        task.task_id,
        task.category,
        task.locality
    )

assert len(plan.tasks) == 6
assert len(set(task.locality for task in plan.tasks)) == 2

print("Research planner test: PASSED")