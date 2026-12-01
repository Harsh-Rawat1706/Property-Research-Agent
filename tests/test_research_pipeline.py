
from backend.services.research_pipline import (
    run_research_pipeline
)


def main() -> None:
    query = """
    I have a budget of 60 lakh.

    I want to purchase an apartment in Dwarka, Delhi.

    My investment horizon is 7 years
    and my risk tolerance is medium.
    """

    result = run_research_pipeline(query)

    print("\n========== FINAL OUTPUT ==========")

    print("Status:", result["status"])

    if result["status"] == "needs_clarification":
        print("\nMissing Information:")
        for field in result["missing_fields"]:
            print("-", field)
    else:
        print("\nPreferences:")
        print(result["preferences"])

        print("\nResearch Statistics:")
        print("Total Tasks:", result["total_tasks"])
        print("Successful:", result["successful_tasks"])
        print("Failed:", result["failed_tasks"])

        print("\nEvidence Count:", len(result["evidence"]))

        print("\nQuality Reports:")
        for report in result["quality_reports"]:
            print("\nEvidence ID:", report["evidence_id"])
            print("Source Type:", report["source_type"])
            print("Source Score:", report["source_score"])
            print("Freshness Score:", report["freshness_score"])
            print("Relevance Score:", report["relevance_score"])
            print("Completeness Score:", report["completeness_score"])
            print("Total Score:", report["total_score"])
            print("Quality Level:", report["quality_level"])
            print("Warnings:", report["warnings"])


if __name__ == "__main__":
    main()
