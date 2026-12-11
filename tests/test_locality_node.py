
from backend.agents import locality_nodes
from backend.agents.graph import route_after_locality_discovery
from backend.agents.locality_nodes import (
    locality_discovery_node,
    price_validation_node,
)

from backend.schemas.preferences import InvestmentPreferences


def test_unverified_locality_routes_to_user_clarification(monkeypatch):
    preferences = InvestmentPreferences(
        budget_inr=6_000_000,
        preferred_cities=["Pune"],
        preferred_localities=["Rohini Sector 22"],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium",
    )
    monkeypatch.setattr(
        locality_nodes,
        "verify_requested_localities",
        lambda _preferences: ([], ["Rohini Sector 22"]),
    )

    result = locality_discovery_node({"preferences": preferences})

    assert result["status"] == "locality_needs_clarification"
    assert "Rohini Sector 22" in result["clarification_message"]
    assert route_after_locality_discovery(result) == "clarify_locality"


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
