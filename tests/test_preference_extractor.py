import pytest

from backend.schemas.preferences import PreferenceExtraction
from backend.services import preference_extractor


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("My budget is 60 lakh for an apartment.", 6_000_000),
        ("I want to invest ₹1.5 crore.", 15_000_000),
        ("I can spend Rs. 18 lacs.", 1_800_000),
    ],
)
def test_numeric_lakh_and_crore_budgets_are_converted(
    query: str,
    expected: int,
) -> None:
    assert preference_extractor.parse_budget_inr(query) == expected


def test_budget_parser_ignores_amount_without_investment_context() -> None:
    assert preference_extractor.parse_budget_inr(
        "A listing in the area is priced at 60 lakh."
    ) is None


def test_explicit_budget_corrects_structured_extraction(monkeypatch) -> None:
    class StubLLM:
        def invoke(self, messages):
            return PreferenceExtraction(budget_inr=5_000_000)

    monkeypatch.setattr(
        preference_extractor,
        "structured_llm",
        StubLLM(),
    )

    result = preference_extractor.extract_preferences(
        "My budget is 60 lakh."
    )

    assert result.budget_inr == 6_000_000


def test_explicitly_no_locality_clears_extracted_localities(monkeypatch) -> None:
    class StubLLM:
        def invoke(self, messages):
            return PreferenceExtraction(
                preferred_localities=["Rohini Sector 22"]
            )

    monkeypatch.setattr(
        preference_extractor,
        "structured_llm",
        StubLLM(),
    )

    result = preference_extractor.extract_preferences(
        "I have no preferred locality; find areas in Pune."
    )

    assert result.preferred_localities == []
