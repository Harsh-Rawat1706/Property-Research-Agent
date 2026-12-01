
from backend.agents.locality_nodes import (
    locality_discovery_node,
    price_validation_node,
)

from backend.schemas.preferences import InvestmentPreferences


def main() -> None:
    preferences = InvestmentPreferences(
        budget_inr=6000000,
        preferred_cities=["Delhi"],
        preferred_localities=[],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium",
    )
    state = {"preferences": preferences}
    state.update(locality_discovery_node(state))
    print("\nDiscovery node test completed.")
    state.update(price_validation_node(state))
    print("\nPrice validation node test completed.")
    print("\nFinal validated localities:")
    print(state["validated_localities"])


if __name__ == "__main__":
    main()
