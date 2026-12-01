import json
import os

import pytest
from dotenv import load_dotenv

load_dotenv()

from backend.tools.research_tools import run_tavily_search


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_TAVILY_INTEGRATION") != "1"
    or not os.getenv("TAVILY_API_KEY"),
    reason=(
        "Set RUN_TAVILY_INTEGRATION=1 and TAVILY_API_KEY "
        "to run the live Tavily integration test."
    ),
)


def test_live_tavily_returns_usable_delhi_property_results() -> None:
    response = run_tavily_search(
        (
            "1 BHK apartment for sale in Delhi, India; "
            "return locality-specific listings and asking prices"
        ),
        max_results=5,
        search_depth="basic",
        topic="general",
        country="india",
        include_raw_content="text",
    )
    data = json.loads(response)
    results = data.get("results", [])

    assert results
    assert any(
        isinstance(result, dict)
        and result.get("url")
        and (result.get("title") or result.get("content"))
        for result in results
    )
