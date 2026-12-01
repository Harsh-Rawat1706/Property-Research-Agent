
from backend.schemas.preferences import InvestmentPreferences

from backend.services.research_planner import (
    create_research_plan
)

from backend.services.research_executor import (
    execute_research_plan
)


def main() -> None:
    preferences = InvestmentPreferences(
        budget_inr=6000000,
        preferred_cities=["Delhi"],
        preferred_localities=["Dwarka"],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium"
    )

    plan = create_research_plan(preferences)
    results = execute_research_plan(plan)

    print("\n========== RESEARCH SUMMARY ==========")

    for item in results:
        print(f"\nTask: {item.task_id}")
        print("Category:", item.category)
        print("Status:", item.status)

        if item.status == "success":
            print("Result:", (item.result or "")[:500])
        else:
            print("Error:", item.error)

    successful = sum(
        1 for item in results
        if item.status == "success"
    )
    failed = len(results) - successful

    print("\n========== FINAL STATISTICS ==========")
    print("Total Tasks:", len(results))
    print("Successful:", successful)
    print("Failed:", failed)


if __name__ == "__main__":
    main()
