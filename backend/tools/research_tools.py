
import json
from typing import Literal

from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_tavily import TavilySearch

load_dotenv()


def console_safe_text(value: object) -> str:
    text = value if isinstance(value, str) else str(value)
    return text.encode("ascii", "backslashreplace").decode("ascii")


def run_tavily_search(
    query: str,
    *,
    max_results: int = 10,
    search_depth: Literal["basic", "advanced", "fast", "ultra-fast"] = "basic",
    topic: Literal["general", "news", "finance"] = "general",
    country: str | None = None,
    include_raw_content: Literal["markdown", "text"] | None = None,
) -> str:
    """
    Execute a configured Tavily search and return JSON results.
    """

    print("\n[TAVILY] Search Query:")
    print(console_safe_text(query))

    search = TavilySearch(
        max_results=max_results,
        search_depth=search_depth,
        topic=topic,
        country=country,
        include_answer=False,
        include_raw_content=include_raw_content,
    )

    results = search.invoke({
        "query": query
    })

    if isinstance(results, str):
        try:
            results = json.loads(results)
        except json.JSONDecodeError as error:
            raise ValueError(
                "Tavily returned a non-JSON search response."
            ) from error

    if not isinstance(results, dict):
        raise TypeError(
            "Tavily returned an unexpected response type."
        )

    if results.get("error"):
        raise RuntimeError(
            f"Tavily search failed: {results['error']}"
        )

    items = results.get("results", [])
    if not isinstance(items, list):
        items = []

    print(f"\n[TAVILY] Retrieved {len(items)} results")

    for index, item in enumerate(items, start=1):

        if not isinstance(item, dict):
            continue

        title = item.get("title")
        url = item.get("url")
        content = item.get("content")
        print(f"\nResult {index}")
        print("Title:", console_safe_text(title if isinstance(title, str) else ""))
        print("URL:", console_safe_text(url if isinstance(url, str) else ""))
        print(
            "Content:",
            console_safe_text(content[:500] if isinstance(content, str) else ""),
        )

    return json.dumps(
        results,
        ensure_ascii=False,
        default=str,
    )


@tool
def research_property_market(
    locality: str,
    city: str,
    search_query: str | None = None,
) -> str:
    """
    Research residential property market in a locality.
    Find property prices, price trends, rental demand
    and residential developments.
    """

    query = search_query or f"""
    Residential property market in {locality}, {city}, India.

    Research:
    - Current residential property prices
    - Current sale listings with the exact property type and asking price
    - Historical property price trends
    - Rental demand and rental yields
    - New residential developments

    Do not substitute another property category for the user's request.
    Prefer locality-specific property listings and reports.
    """

    return run_tavily_search(query)


@tool
def research_infrastructure(
    locality: str,
    city: str,
    search_query: str | None = None,
) -> str:
    """
    Research existing and upcoming infrastructure projects.
    """

    query = search_query or f"""
    Infrastructure projects in and around {locality}, {city}, India.

    Research:
    - Existing metro stations and road connectivity
    - Upcoming infrastructure projects
    - Approved and under-construction projects
    - Operational status of infrastructure
    - Government development projects

    Prefer official government and infrastructure sources.
    """

    return run_tavily_search(query)


@tool
def research_connectivity(
    locality: str,
    city: str,
    search_query: str | None = None,
) -> str:
    """
    Research transport and employment connectivity.
    """

    query = search_query or f"""
    Transport connectivity and employment hubs near
    {locality}, {city}, India.

    Research:
    - Nearest metro stations
    - Major road connectivity
    - Railway connectivity
    - Nearby commercial hubs
    - Employment centres and business districts

    Prefer locality-specific information.
    """

    return run_tavily_search(query)
