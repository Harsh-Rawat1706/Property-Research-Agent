
from datetime import datetime, timezone

from backend.schemas.research import ResearchResult

from backend.services.research_aggregator import (
    aggregate_research
)


sample_results = [

    ResearchResult(
        task_id="TASK_1",
        category="property_market",
        search_query="Dwarka property prices",
        status="success",
        result="""
        {
            "results": [
                {
                    "title": "Dwarka Property Market",
                    "url": "https://example.com/dwarka",
                    "content": "Residential property market information.",
                    "score": 0.95
                }
            ]
        }
        """
    ),

    ResearchResult(
        task_id="TASK_2",
        category="infrastructure",
        search_query="Dwarka infrastructure",
        status="success",
        result="""
        {
            "results": [
                {
                    "title": "Dwarka Property Market",
                    "url": "https://example.com/dwarka/",
                    "content": "Residential property market information.",
                    "score": 0.95
                },
                {
                    "title": "Dwarka Infrastructure",
                    "url": "https://example.com/metro",
                    "content": "Infrastructure development information.",
                    "score": 0.90
                }
            ]
        }
        """
    )
]


evidence = aggregate_research(sample_results)


print("========== AGGREGATED EVIDENCE ==========")

for item in evidence:

    print("\nEvidence ID:", item.evidence_id)
    print("Title:", item.title)
    print("URL:", item.source_url)
    print("Categories:", item.categories)
    print("Task IDs:", item.task_ids)
    print("Snippet:", item.snippet)


print("\nTotal Research Results:", 3)
print("Unique Evidence Items:", len(evidence))
