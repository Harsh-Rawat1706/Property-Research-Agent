
from backend.agents.state import EstateIQState

from backend.schemas.locality import LocalityDiscoveryResult

from backend.services.locality_discovery import (
    discover_localities,
    verify_requested_localities,
)

from backend.services.price_validator import (
    validate_locality_prices,
)


def locality_discovery_node(state: EstateIQState) -> dict:
    """Verify supplied localities or discover candidates when none are given."""

    preferences = state["preferences"]

    print("\n[Node] Locality Discovery Started")

    # Case 1: Verify user-specified localities within each selected city.
    if preferences.preferred_localities:
        candidates, unverified_localities = verify_requested_localities(
            preferences
        )
        discovery_result = LocalityDiscoveryResult(
            city=", ".join(preferences.preferred_cities),
            candidates=candidates,
        )
        if unverified_localities:
            message = (
                "I could not verify "
                f"{', '.join(unverified_localities)} in "
                f"{', '.join(preferences.preferred_cities)}. "
                "Please provide a locality within the selected city, or "
                "say that you have no preferred locality so I can discover "
                "localities for you."
            )
            return {
                "locality_discovery": discovery_result,
                "discovered_localities": [],
                "missing_fields": [message],
                "clarification_message": message,
                "status": "locality_needs_clarification",
            }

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
        "clarification_message": None,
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
