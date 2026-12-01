
from backend.schemas.preferences import InvestmentPreferences

from backend.services.research_planner import (
    create_research_plan
)


preferences = InvestmentPreferences(
    budget_inr=6000000,
    preferred_cities=["Delhi"],
    preferred_localities=["Dwarka"],
    property_type="apartment",
    investment_horizon_years=7,
    risk_tolerance="medium"
)


plan = create_research_plan(preferences)


print("========== RESEARCH PLAN ==========")

print("\nBudget:", plan.investment_budget_inr)
print("Property Type:", plan.property_type)
print("Investment Horizon:", plan.investment_horizon_years)

print("\nResearch Tasks:")

for task in plan.tasks:

    print(f"\nTask ID: {task.task_id}")
    print("Category:", task.category)
    print("Locality:", task.locality)
    print("City:", task.city)
    print("Objective:", task.objective)
    print("Search Query:", task.search_query)


print("\nTotal Tasks:", len(plan.tasks))
