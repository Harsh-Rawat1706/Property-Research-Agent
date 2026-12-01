
import sys

from backend.services.research_pipline import (
    run_research_pipeline
)

def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    query = """
    I have a budget of 60 lakh.

    I want to purchase an apartment in Dwarka, Delhi.

    My investment horizon is 7 years
    and my risk tolerance is medium.
    """

    result = run_research_pipeline(query)

    if result["status"] == "completed":
        report = result["research_report"]

        print("\n========== ESTATEIQ RESEARCH REPORT ==========")

        print("\nLocality:", report["locality"])
        print("City:", report["city"])

        print("\nEXECUTIVE SUMMARY")
        print(report["executive_summary"])

        print("\nRESEARCH FINDINGS")
        for finding in report["findings"]:
            print("\nCategory:", finding["category"])
            print("Finding:", finding["finding"])
            print("Confidence:", finding["confidence"])
            print("Evidence IDs:", finding["evidence_ids"])
            print("Limitations:", finding["limitations"])

        print("\nOVERALL RISKS")
        for risk in report["overall_risks"]:
            print("-", risk)

        print("\nDATA GAPS")
        for gap in report["data_gaps"]:
            print("-", gap)

        print("\nDISCLAIMER")
        print(report["disclaimer"])
    else:
        print("Status:", result["status"])


if __name__ == "__main__":
    main()
