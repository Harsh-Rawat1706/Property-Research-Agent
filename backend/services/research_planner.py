
from backend.schemas.preferences import InvestmentPreferences

from backend.schemas.research import (
    ResearchPlan,
    ResearchTask
)
from backend.schemas.locality import LocalityCandidate


def create_research_plan(
    preferences: InvestmentPreferences,
    discovered_localities: list[str] | None = None,
    locality_candidates: list[LocalityCandidate] | None = None,
) -> ResearchPlan:

    tasks = []
    task_number = 1

    # Explicit user-provided localities apply to each selected city;
    # discovered candidates retain their source city association.
    if preferences.preferred_localities:
        localities_by_city = {
            city.casefold(): preferences.preferred_localities
            for city in preferences.preferred_cities
        }
    elif locality_candidates:
        allowed_cities = {
            city.casefold()
            for city in preferences.preferred_cities
        }
        localities_by_city = {}
        for candidate in locality_candidates:
            city_key = candidate.city.casefold()
            if city_key not in allowed_cities:
                continue
            localities_by_city.setdefault(city_key, []).append(
                candidate.locality_name
            )
    else:
        localities_by_city = {
            city.casefold(): discovered_localities or []
            for city in preferences.preferred_cities
        }

    for city, city_localities in localities_by_city.items():
        localities_by_city[city] = list(dict.fromkeys(
            locality.strip()
            for locality in city_localities
            if locality and locality.strip()
        ))

    if not any(localities_by_city.values()):
        raise ValueError(
            "No localities available. "
            "Run locality discovery before creating the research plan."
        )

    # Generate three research tasks for each city/locality pair.
    for city in preferences.preferred_cities:
        localities = localities_by_city.get(city.casefold(), [])

        for locality in localities:

            # Task 1: Property Market Research
            tasks.append(
                ResearchTask(
                    task_id=f"TASK_{task_number}",
                    category="property_market",
                    locality=locality,
                    city=city,
                    objective=(
                        "Research residential property prices, "
                        "price trends, rental demand and developments. "
                        "Evaluate affordability against the user's budget."
                    ),
                    search_query=(
                        f"{preferences.property_type} property prices, "
                        f"residential market trends and rental demand "
                        f"in {locality}, {city}. "
                        f"Investment budget: INR {preferences.budget_inr}. "
                        f"Investment horizon: "
                        f"{preferences.investment_horizon_years} years."
                    )
                )
            )

            task_number += 1

            # Task 2: Infrastructure Research
            tasks.append(
                ResearchTask(
                    task_id=f"TASK_{task_number}",
                    category="infrastructure",
                    locality=locality,
                    city=city,
                    objective=(
                        "Research existing and upcoming infrastructure "
                        "projects, including their current implementation status."
                    ),
                    search_query=(
                        f"Existing, approved, under-construction and "
                        f"operational infrastructure projects near "
                        f"{locality}, {city}"
                    )
                )
            )

            task_number += 1

            # Task 3: Connectivity Research
            tasks.append(
                ResearchTask(
                    task_id=f"TASK_{task_number}",
                    category="connectivity",
                    locality=locality,
                    city=city,
                    objective=(
                        "Research transport connectivity, metro access "
                        "and nearby employment hubs."
                    ),
                    search_query=(
                        f"Metro connectivity, road transport, railway "
                        f"access and employment hubs near "
                        f"{locality}, {city}"
                    )
                )
            )

            task_number += 1

    # 4. Return structured research plan
    return ResearchPlan(
        investment_budget_inr=preferences.budget_inr,
        property_type=preferences.property_type,
        investment_horizon_years=preferences.investment_horizon_years,
        tasks=tasks
    )
