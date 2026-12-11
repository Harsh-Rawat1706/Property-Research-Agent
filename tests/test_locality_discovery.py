import json
import os

os.environ.setdefault("GROQ_API_KEY", "unit-test-key")

import pytest

from backend.schemas.locality import (
    LocalityCandidate,
    LocalityDiscoveryResult,
)
from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.price_validation import PriceEvidence
from backend.agents.locality_nodes import price_validation_node
from backend.services import locality_discovery as locality_service
from backend.services import price_validator as price_service
from backend.services.locality_discovery import (
    build_locality_search_queries,
    _extract_candidates,
    extract_retrieved_sources,
    is_relevant_source,
    validate_candidates,
    verify_requested_localities,
)
from backend.services.price_validator import (
    classify_locality as classify_price_locality,
    extract_tavily_results,
    validate_price_evidence,
)
from backend.tools import research_tools


URL = "https://homes.example/delhi/uttam-nagar"


def _preferences() -> InvestmentPreferences:
    return InvestmentPreferences(
        budget_inr=6_000_000,
        preferred_cities=["Delhi"],
        preferred_localities=[],
        property_type="apartment",
        investment_horizon_years=7,
        risk_tolerance="medium",
    )


def _source(
    url: str = URL,
    title: str = "2 BHK apartment for sale in Uttam Nagar, Delhi",
    content: str = (
        "2 BHK apartment for sale in Uttam Nagar, Delhi, "
        "with an asking price of INR 55 lakh."
    ),
) -> dict:
    return {
        "url": url,
        "title": title,
        "content": content,
    }


def _candidate(
    locality: str = "Uttam Nagar",
    url: str = URL,
    city: str = "Delhi",
) -> LocalityCandidate:
    return LocalityCandidate(
        locality_name=locality,
        city=city,
        reason="Model-provided reason",
        evidence_urls=[url],
    )


@pytest.mark.parametrize(
    ("title", "content", "expected"),
    [
        (
            "2 BHK flats for sale in Uttam Nagar, Delhi",
            "Apartment listing in Uttam Nagar, Delhi.",
            True,
        ),
        (
            "2 BHK apartments for sale in Raj Nagar Extension, Ghaziabad",
            "Property listings in Raj Nagar Extension, Ghaziabad.",
            False,
        ),
        (
            "2 BHK apartments for sale in Sector 56, Gurugram",
            "Property listings in Sector 56, Gurugram.",
            False,
        ),
        (
            "2 BHK apartments for sale in Sector 75, Noida",
            "Property listings in Sector 75, Noida.",
            False,
        ),
        (
            "Delhi NCR residential property price trends",
            "Generic Delhi NCR apartment market overview.",
            False,
        ),
    ],
)
def test_source_relevance_requires_requested_city(
    title: str,
    content: str,
    expected: bool,
) -> None:
    assert is_relevant_source(
        {"url": URL, "title": title, "content": content},
        "Delhi",
    ) is expected


def test_search_plan_uses_multiple_queries_and_categories() -> None:
    requests = build_locality_search_queries(_preferences(), "Delhi")

    assert {
        "one_bhk_listings",
        "two_bhk_listings",
        "locality_listings",
        "price_trends",
        "affordable_localities",
    } == {category for category, _, _ in requests}
    assert any(topic == "finance" for _, _, topic in requests)
    assert all("site:" not in query.lower() for _, query, _ in requests)


def test_company_profile_is_not_a_property_source() -> None:
    profile = {
        "url": "https://magicbricks.example/about/company-profile",
        "title": "Magicbricks company profile",
        "content": (
            "About us: a property listing portal serving users in Delhi. "
            "Our company was founded to help people find homes."
        ),
    }

    assert not is_relevant_source(profile, "Delhi")


def test_aliases_are_supported_but_locality_must_match_cited_source() -> None:
    source = _source(
        url="https://homes.example/delhi/sector-23b",
        title="2 BHK apartments for sale in Sector 23B, Dwarka, Delhi",
        content=(
            "Apartment listings in Sector 23B, Dwarka, Delhi, "
            "include 2 BHK homes."
        ),
    )
    sources = extract_retrieved_sources({"results": [source]})

    accepted = validate_candidates(
        [_candidate("Dwarka Sector 23B", source["url"])],
        "Delhi",
        sources,
    )

    assert [candidate.locality_name for candidate in accepted] == [
        "Dwarka Sector 23B"
    ]

    wrong_source = validate_candidates(
        [_candidate("Patel Nagar West", source["url"])],
        "Delhi",
        sources,
    )
    assert wrong_source == []


def test_missing_invalid_and_unretrieved_urls_are_rejected() -> None:
    sources = extract_retrieved_sources({"results": [_source()]})

    assert validate_candidates(
        [_candidate(url="file:///not-a-source")],
        "Delhi",
        sources,
    ) == []
    assert validate_candidates(
        [_candidate(url="https://other.example/unretrieved")],
        "Delhi",
        sources,
    ) == []


def test_invalid_json_and_missing_source_fields_are_ignored() -> None:
    assert extract_retrieved_sources("{invalid json") == {}
    assert extract_retrieved_sources({
        "results": [
            {"title": "Delhi apartments", "content": "No URL field."},
            {"url": "not-a-url", "title": "Missing scheme"},
        ],
    }) == {}


def test_price_result_parser_ignores_missing_fields_and_invalid_json() -> None:
    assert extract_tavily_results("{invalid json") == []
    assert extract_tavily_results(json.dumps({
        "results": [None, "invalid", {"title": "No URL or content"}],
    })) == [{"title": "No URL or content"}]


def test_duplicate_result_urls_are_deduplicated() -> None:
    sources = extract_retrieved_sources({
        "results": [
            _source(),
            {
                "url": URL + "?utm_source=test",
                "title": "Additional listing context",
                "content": "Uttam Nagar apartment listing in Delhi.",
            },
        ],
    })

    assert len(sources) == 1
    assert "Additional listing context" in sources[
        "https://homes.example/delhi/uttam-nagar"
    ]["title"]


def test_tavily_search_uses_supported_query_options(monkeypatch) -> None:
    captured = {}

    class FakeTavily:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def invoke(self, request):
            captured["query"] = request["query"]
            return {"results": [_source()]}

    monkeypatch.setattr(research_tools, "TavilySearch", FakeTavily)

    result = json.loads(research_tools.run_tavily_search(
        "apartments in Delhi",
        max_results=5,
        search_depth="advanced",
        topic="finance",
        country="india",
        include_raw_content="text",
    ))

    assert captured["max_results"] == 5
    assert captured["search_depth"] == "advanced"
    assert captured["topic"] == "finance"
    assert captured["country"] == "india"
    assert captured["include_raw_content"] == "text"
    assert result["results"][0]["url"] == URL


def test_candidate_city_must_match_requested_city() -> None:
    sources = extract_retrieved_sources({"results": [_source()]})
    candidate = _candidate(city="Delhi NCR")

    assert validate_candidates([candidate], "Delhi", sources) == []


def test_multiple_localities_are_checked_against_their_own_context() -> None:
    source = _source(
        title="Delhi apartment sale information",
        content=(
            "2 BHK apartments for sale in Patel Nagar West and "
            "Chhattarpur, Delhi, with current listing information. "
            "Dwarka Mor is mentioned in a separate paragraph."
        ),
    )
    sources = extract_retrieved_sources({"results": [source]})

    accepted = validate_candidates(
        [
            _candidate("Patel Nagar West"),
            _candidate("Chhattarpur"),
            _candidate("Dwarka Mor"),
        ],
        "Delhi",
        sources,
    )

    assert {candidate.locality_name for candidate in accepted} == {
        "Patel Nagar West",
        "Chhattarpur",
    }


def test_empty_tavily_results_return_no_candidates(monkeypatch) -> None:
    monkeypatch.setattr(
        locality_service,
        "run_tavily_search",
        lambda *args, **kwargs: json.dumps({"results": []}),
    )

    class UnexpectedLLM:
        def invoke(self, prompt):
            raise AssertionError("LLM should not run without sources")

    monkeypatch.setattr(locality_service, "structured_llm", UnexpectedLLM())

    result = locality_service.discover_localities(_preferences())
    assert result.candidates == []


def test_llm_zero_candidates_returns_empty_result(monkeypatch) -> None:
    monkeypatch.setattr(
        locality_service,
        "run_tavily_search",
        lambda *args, **kwargs: json.dumps(
            {"results": [_source(
                title="Delhi apartment market information",
                content="Residential apartment listings in Delhi.",
            )]}
        ),
    )

    class EmptyLLM:
        def invoke(self, prompt):
            return LocalityDiscoveryResult(city="Delhi", candidates=[])

    monkeypatch.setattr(locality_service, "structured_llm", EmptyLLM())

    result = locality_service.discover_localities(_preferences())
    assert result.candidates == []


def test_deterministic_extraction_handles_many_sources_without_llm(
    monkeypatch,
) -> None:
    results = [
        _source(
            url=f"https://homes.example/delhi/locality-{index}",
            title=(
                f"2 BHK apartment for sale in Locality {index}, Delhi"
            ),
            content=(
                f"2 BHK apartment listing for sale in Locality {index}, "
                f"Delhi. {'listing detail ' * 500}"
            ),
        )
        for index in range(10)
    ]
    sources = extract_retrieved_sources({"results": results})
    class UnexpectedLLM:
        def invoke(self, prompt):
            raise AssertionError("Deterministic extraction should run first.")

    monkeypatch.setattr(
        locality_service,
        "structured_llm",
        UnexpectedLLM(),
    )

    candidates = _extract_candidates(
        _preferences(),
        "Delhi",
        sources,
    )

    assert len(candidates) == 10
    assert {candidate.locality_name for candidate in candidates} == {
        f"Locality {index}" for index in range(10)
    }


def test_413_response_splits_batch_and_merges_candidates(monkeypatch) -> None:
    sources = extract_retrieved_sources({
        "results": [
            _source(
                url=f"https://homes.example/delhi/locality-{index}",
                title=(
                    f"2 BHK apartment sale listing in Delhi, reference {index}"
                ),
                content=(
                    f"Residential apartment listing in Delhi, "
                    f"reference {index}."
                ),
            )
            for index in range(4)
        ],
    })
    calls = []

    class TooLargeError(RuntimeError):
        status_code = 413

    class SplittingLLM:
        def invoke(self, prompt):
            calls.append(prompt)
            if len(calls) == 1:
                raise TooLargeError("request too large")

            source_data = json.loads(prompt.split("Sources:\n", 1)[1])
            source = source_data[0]
            return LocalityDiscoveryResult(
                city="Delhi",
                candidates=[
                    LocalityCandidate(
                        locality_name="Shared Locality",
                        city="Delhi",
                        reason="Supported by a retrieved listing",
                        evidence_urls=[source["url"]],
                    )
                ],
            )

    monkeypatch.setattr(locality_service, "structured_llm", SplittingLLM())

    candidates = _extract_candidates(
        _preferences(),
        "Delhi",
        sources,
    )

    assert len(calls) == 3
    assert len(candidates) == 1
    assert len(candidates[0].evidence_urls) == 2


def test_repeated_localities_from_different_batches_merge_sources(
    monkeypatch,
) -> None:
    sources = extract_retrieved_sources({
        "results": [
            _source(
                url=f"https://homes.example/delhi/source-{index}",
                title=f"2 BHK apartment listing in Delhi reference {index}",
                content=(
                    f"2 BHK apartment for sale in Delhi, "
                    f"listing reference {index}."
                ),
            )
            for index in range(5)
        ],
    })

    class RepeatedCandidateLLM:
        def invoke(self, prompt):
            source_data = json.loads(prompt.split("Sources:\n", 1)[1])
            return LocalityDiscoveryResult(
                city="Delhi",
                candidates=[
                    LocalityCandidate(
                        locality_name="Uttam Nagar",
                        city="Delhi",
                        reason="Listing evidence",
                        evidence_urls=[source["url"] for source in source_data],
                    )
                ],
            )

    monkeypatch.setattr(
        locality_service,
        "structured_llm",
        RepeatedCandidateLLM(),
    )

    candidates = _extract_candidates(
        _preferences(),
        "Delhi",
        sources,
    )

    assert len(candidates) == 1
    assert len(candidates[0].evidence_urls) == 5


def test_tavily_and_llm_errors_do_not_crash_discovery(monkeypatch) -> None:
    monkeypatch.setattr(
        locality_service,
        "run_tavily_search",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            RuntimeError("Tavily unavailable")
        ),
    )
    result = locality_service.discover_localities(_preferences())
    assert result.candidates == []


def test_structured_output_failure_returns_no_candidates(monkeypatch) -> None:
    monkeypatch.setattr(
        locality_service,
        "run_tavily_search",
        lambda *args, **kwargs: json.dumps(
            {"results": [_source(
                title="Delhi apartment market information",
                content="Residential apartment listings in Delhi.",
            )]}
        ),
    )

    class BrokenLLM:
        def invoke(self, prompt):
            raise ValueError("Invalid structured response")

    monkeypatch.setattr(locality_service, "structured_llm", BrokenLLM())

    result = locality_service.discover_localities(_preferences())
    assert result.candidates == []


def test_discovery_validates_candidates_and_searches_locality_listings(
    monkeypatch,
) -> None:
    targeted_url = "https://homes.example/delhi/uttam-nagar-listing"
    targeted_source = _source(
        url=targeted_url,
        title="Uttam Nagar Delhi 2 BHK apartment for sale",
        content=(
            "2 BHK apartment listing for sale in Uttam Nagar, Delhi."
        ),
    )
    calls = []

    def fake_search(query, **kwargs):
        calls.append(query)
        source = targeted_source if "Uttam Nagar" in query else _source()
        return json.dumps({"results": [source]})

    class CandidateLLM:
        def invoke(self, prompt):
            return LocalityDiscoveryResult(
                city="Delhi",
                candidates=[_candidate()],
            )

    monkeypatch.setattr(locality_service, "run_tavily_search", fake_search)
    monkeypatch.setattr(locality_service, "structured_llm", CandidateLLM())

    result = locality_service.discover_localities(_preferences())

    assert len(result.candidates) == 1
    assert result.candidates[0].locality_name == "Uttam Nagar"
    assert targeted_url in result.candidates[0].evidence_urls
    assert len(calls) == 6
    assert "Affordability was not assessed" in result.candidates[0].reason


def test_requested_locality_is_verified_against_requested_city(
    monkeypatch,
) -> None:
    source = _source(
        url="https://homes.example/pune/kothrud",
        title="2 BHK apartment for sale in Kothrud, Pune",
        content=(
            "2 BHK apartment for sale in Kothrud, Pune, "
            "with an asking price of INR 80 lakh."
        ),
    )
    sources = extract_retrieved_sources({"results": [source]})
    monkeypatch.setattr(
        locality_service,
        "_search_sources",
        lambda *args, **kwargs: sources,
    )
    preferences = _preferences().model_copy(update={
        "preferred_cities": ["Pune"],
        "preferred_localities": ["Kothrud"],
    })

    verified, unverified = verify_requested_localities(preferences)

    assert [
        (candidate.locality_name, candidate.city)
        for candidate in verified
    ] == [("Kothrud", "Pune")]
    assert verified[0].evidence_urls == [source["url"]]
    assert unverified == []


def test_requested_locality_outside_city_is_unverified(
    monkeypatch,
) -> None:
    delhi_source = _source(
        url="https://homes.example/delhi/rohini-sector-22",
        title="2 BHK apartment for sale in Rohini Sector 22, Delhi",
        content=(
            "2 BHK apartment for sale in Rohini Sector 22, Delhi, "
            "with an asking price of INR 80 lakh."
        ),
    )
    sources = extract_retrieved_sources({"results": [delhi_source]})
    monkeypatch.setattr(
        locality_service,
        "_search_sources",
        lambda *args, **kwargs: sources,
    )
    preferences = _preferences().model_copy(update={
        "preferred_cities": ["Pune"],
        "preferred_localities": ["Rohini Sector 22"],
    })

    verified, unverified = verify_requested_localities(preferences)

    assert verified == []
    assert unverified == ["Rohini Sector 22"]


def test_price_evidence_must_match_locality_city_and_listing_quote() -> None:
    evidence = PriceEvidence(
        locality_name="Uttam Nagar",
        price_text="INR 55 lakh",
        price_basis="listing_price",
        price_inr=5_500_000,
        property_type="apartment",
        bedrooms=2,
        source_title="Delhi apartment listings",
        source_url=URL,
        evidence_text=(
            "2 BHK apartment for sale in Patel Nagar, Delhi, "
            "listed at INR 55 lakh."
        ),
    )
    source = {
        "url": URL,
        "title": "Delhi apartment listings",
        "content": (
            "2 BHK apartment for sale in Patel Nagar, Delhi, "
            "listed at INR 55 lakh."
        ),
    }

    assert validate_price_evidence(
        [evidence],
        [source],
        "Uttam Nagar",
        "Delhi",
    ) == []


def test_verified_listing_price_must_match_the_quoted_amount() -> None:
    quote = (
        "2 BHK apartment for sale in Uttam Nagar, Delhi, "
        "listed at INR 55 lakh."
    )
    source = {
        "url": URL,
        "title": "Delhi apartment sale listing",
        "content": quote,
    }
    valid_evidence = PriceEvidence(
        locality_name="Uttam Nagar",
        price_text="INR 55 lakh",
        price_basis="listing_price",
        price_inr=5_500_000,
        property_type="apartment",
        bedrooms=2,
        source_title=source["title"],
        source_url=URL,
        evidence_text=quote,
    )
    incorrect_amount = valid_evidence.model_copy(update={
        "price_text": "INR 75 lakh",
        "price_inr": 7_500_000,
    })

    accepted = validate_price_evidence(
        [valid_evidence, incorrect_amount],
        [source],
        "Uttam Nagar",
        "Delhi",
    )

    assert accepted == [valid_evidence]
    classification = classify_price_locality(
        locality="Uttam Nagar",
        city="Delhi",
        budget_inr=6_000_000,
        evidence_items=accepted,
    )
    assert classification.status == "WITHIN_BUDGET"


def test_average_price_does_not_determine_budget_status() -> None:
    evidence = PriceEvidence(
        locality_name="Uttam Nagar",
        price_text="Average price INR 55 lakh",
        price_basis="average_price",
        price_inr=5_500_000,
        source_title="Uttam Nagar price trends",
        source_url=URL,
        evidence_text="Average price INR 55 lakh.",
    )
    result = classify_price_locality(
        locality="Uttam Nagar",
        city="Delhi",
        budget_inr=6_000_000,
        evidence_items=[evidence],
    )

    assert result.status == "INSUFFICIENT_DATA"


def test_graph_price_node_handles_no_discovered_localities() -> None:
    output = price_validation_node({
        "preferences": _preferences(),
        "locality_discovery": LocalityDiscoveryResult(
            city="Delhi",
            candidates=[],
        ),
    })

    assert output["validated_localities"] == []
    assert output["status"] == "no_localities_found"


def test_price_search_api_failure_becomes_insufficient_data(monkeypatch) -> None:
    monkeypatch.setattr(
        price_service,
        "run_tavily_search",
        lambda query: (_ for _ in ()).throw(
            RuntimeError("Tavily unavailable")
        ),
    )

    report = price_service.validate_locality_prices(
        _preferences(),
        [_candidate()],
    )

    assert report.results[0].status == "INSUFFICIENT_DATA"
