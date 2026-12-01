
from backend.agents.state import EstateIQState

from backend.schemas.locality import (
    LocalityCandidate,
)

from backend.services.locality_discovery import (
    discover_localities,
)

from backend.services.price_validator import (
    validate_locality_prices,
)


def locality_discovery_node(state: EstateIQState) -> dict:
    """
    Discover localities or use localities explicitly
    provided by the user.
    """

    preferences = state["preferences"]

    print("\n[Node] Locality Discovery Started")

    # Case 1: User has already specified localities.
    if preferences.preferred_localities:

        candidates = [
            LocalityCandidate(
                locality_name=locality,
                city=preferences.preferred_cities[0],
                reason="Locality explicitly provided by the user",
                evidence_urls=[],
            )
            for locality in preferences.preferred_localities
        ]

        from backend.schemas.locality import LocalityDiscoveryResult

        discovery_result = LocalityDiscoveryResult(
            city=preferences.preferred_cities[0],
            candidates=candidates,
        )

    # Case 2: Discover localities automatically.
    else:
        discovery_result = discover_localities(preferences)

    discovered_localities = [
        candidate.locality_name
        for candidate in discovery_result.candidates
    ]

    print(f"Discovered localities: {discovered_localities}")

    return {
        "locality_discovery": discovery_result,
        "discovered_localities": discovered_localities,
    }


def price_validation_node(state: EstateIQState) -> dict:
    """
    Validate discovered localities against
    the user's investment budget.
    """

    preferences = state["preferences"]

    discovery_result = state["locality_discovery"]

    candidates = discovery_result.candidates

    print("\n[Node] Price Validation Started")

    if not candidates:
        print("No locality candidates found.")

        return {
            "validated_localities": [],
            "status": "no_localities_found",
        }

    # Validate property prices for every candidate.
    validation_report = validate_locality_prices(
        preferences=preferences,
        candidates=candidates,
    )

    # Only retain localities with verified within-budget evidence.
    validated_localities = [
        result.locality_name
        for result in validation_report.results
        if result.status == "WITHIN_BUDGET"
    ]

    print("\nPrice Validation Summary")

    for result in validation_report.results:
        print(
            f"{result.locality_name}: "
            f"{result.status}"
        )

    print(f"\nValidated localities: {validated_localities}")

    return {
        "price_validation_report": validation_report,
        "validated_localities": validated_localities,
        "status": (
            "localities_validated"
            if validated_localities
            else "no_budget_validated_localities"
        ),
    }
