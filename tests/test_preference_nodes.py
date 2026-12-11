from backend.agents import preference_nodes
from backend.agents.preference_nodes import (
    preference_extraction_node,
    completeness_node
)
from backend.schemas.preferences import PreferenceExtraction


def test_preference_nodes_merge_and_save_preferences(monkeypatch):
    class FakeStore:
        def __init__(self):
            self.values = {}

        def get(self, namespace, key):
            value = self.values.get((namespace, key))
            return type("MemoryItem", (), {"value": value})() if value else None

        def put(self, namespace, key, value):
            self.values[(namespace, key)] = value

    store = FakeStore()
    monkeypatch.setattr(preference_nodes, "get_store", lambda: store)
    monkeypatch.setattr(
        preference_nodes,
        "extract_preferences",
        lambda query: PreferenceExtraction(
            budget_inr=6_000_000,
            preferred_cities=["Delhi"],
            property_type="apartment",
            investment_horizon_years=7,
        ),
    )
    state = {
        "user_id": "test-user",
        "user_query": """
        I want to invest 60 lakh in Delhi.
        I prefer apartments and my investment horizon is 7 years.
        """
    }

    result1 = preference_extraction_node(state)
    state.update(result1)

    result2 = completeness_node(state)
    state.update(result2)

    assert state["status"] == "ready_for_research"
    assert state["preferences"].budget_inr == 6_000_000
    assert store.values[
        (("users", "test-user", "investment_preferences"), "profile")
    ]["budget_inr"] == 6_000_000


def test_new_query_without_locality_does_not_reuse_saved_locality(
    monkeypatch,
):
    class FakeStore:
        def __init__(self):
            self.values = {
                (("users", "test-user", "investment_preferences"), "profile"): {
                    "budget_inr": 6_000_000,
                    "preferred_cities": ["Delhi"],
                    "preferred_localities": ["Rohini Sector 22"],
                    "property_type": "apartment",
                    "investment_horizon_years": 7,
                    "risk_tolerance": "medium",
                }
            }

        def get(self, namespace, key):
            value = self.values.get((namespace, key))
            return type("MemoryItem", (), {"value": value})() if value else None

    monkeypatch.setattr(preference_nodes, "get_store", lambda: FakeStore())
    monkeypatch.setattr(
        preference_nodes,
        "extract_preferences",
        lambda query: PreferenceExtraction(
            budget_inr=8_000_000,
            preferred_cities=["Pune"],
            property_type="apartment",
            investment_horizon_years=5,
        ),
    )

    result = preference_extraction_node({
        "user_id": "test-user",
        "user_query": "Research apartments in Pune.",
    })

    assert result["extracted_preferences"].preferred_cities == ["Pune"]
    assert result["extracted_preferences"].preferred_localities == []


if __name__ == "__main__":
    test_preference_nodes()