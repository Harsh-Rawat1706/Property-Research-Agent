import json
from datetime import datetime, timezone

from backend.schemas.report import ResearchFinding, ResearchReport
from backend.schemas.research import EvidenceItem
from backend.services import report_generator


class CapturingStructuredLLM:
    def __init__(self):
        self.messages = None

    def invoke(self, messages):
        self.messages = messages
        return ResearchReport(
            locality="Dwarka",
            city="Delhi",
            executive_summary="Summary",
            findings=[],
            overall_risks=[],
            data_gaps=[],
            disclaimer="For informational purposes only.",
        )


def test_report_prompt_bounds_evidence_payload(monkeypatch):
    model = CapturingStructuredLLM()
    monkeypatch.setattr(report_generator, "structured_llm", model)
    evidence_items = [
        EvidenceItem(
            evidence_id=f"evidence-{index}",
            task_ids=[f"task-{index}"],
            categories=["connectivity"],
            title="A" * 250,
            source_url="https://example.com/property",
            snippet="Evidence text. " * 100,
            retrieved_at=datetime.now(timezone.utc),
        )
        for index in range(15)
    ]

    report_generator.generate_research_report(
        locality="Dwarka",
        city="Delhi",
        evidence_items=evidence_items,
        quality_reports=[],
    )

    user_prompt = model.messages[1][1]
    evidence_start = user_prompt.index("[{")
    prompt_evidence, _ = json.JSONDecoder().raw_decode(
        user_prompt[evidence_start:]
    )

    assert len(prompt_evidence) == len(evidence_items)
    assert all(
        len(item["snippet"]) <= report_generator.MAX_EVIDENCE_TEXT_LENGTH
        for item in prompt_evidence
    )
    assert all(len(item["title"]) <= 200 for item in prompt_evidence)
    assert all("evidence_id" in item for item in prompt_evidence)
    assert all("source_url" not in item for item in prompt_evidence)


def test_structured_report_failure_returns_source_grounded_fallback(monkeypatch):
    class BrokenStructuredLLM:
        def invoke(self, messages):
            raise RuntimeError("Failed to parse tool call arguments as JSON")

    monkeypatch.setattr(report_generator, "structured_llm", BrokenStructuredLLM())
    evidence = EvidenceItem(
        evidence_id="evidence-1",
        task_ids=["task-1"],
        categories=["connectivity"],
        title="Metro source",
        source_url="https://example.com/metro",
        snippet="Metro evidence.",
        retrieved_at=datetime.now(timezone.utc),
    )

    report = report_generator.generate_research_report(
        locality="Dwarka",
        city="Delhi",
        evidence_items=[evidence],
        quality_reports=[],
    )

    assert "unavailable" in report.executive_summary.lower()
    assert len(report.findings) == 1
    assert report.findings[0].evidence_ids == ["evidence-1"]
    assert report.findings[0].confidence == "low"


def test_unsupported_structured_claim_is_removed(monkeypatch):
    class ClaimingStructuredLLM:
        def invoke(self, messages):
            return ResearchReport(
                locality="Dwarka",
                city="Delhi",
                executive_summary="Summary",
                findings=[
                    ResearchFinding(
                        category="connectivity",
                        finding="Metro service extends through Dwarka.",
                        evidence_ids=["evidence-1", "unknown-id"],
                        confidence="medium",
                    ),
                    ResearchFinding(
                        category="connectivity",
                        finding="A new hospital opened in Dwarka.",
                        evidence_ids=["evidence-1"],
                        confidence="high",
                    ),
                ],
                overall_risks=[],
                data_gaps=[],
                disclaimer="For information only.",
            )

    monkeypatch.setattr(
        report_generator,
        "structured_llm",
        ClaimingStructuredLLM(),
    )
    evidence = EvidenceItem(
        evidence_id="evidence-1",
        task_ids=["task-1"],
        categories=["connectivity"],
        title="Metro service in Dwarka",
        source_url="https://example.com/metro",
        snippet="Metro service is operating in Dwarka.",
        retrieved_at=datetime.now(timezone.utc),
    )

    report = report_generator.generate_research_report(
        locality="Dwarka",
        city="Delhi",
        evidence_items=[evidence],
        quality_reports=[],
    )

    assert [finding.finding for finding in report.findings] == [
        "Metro service extends through Dwarka."
    ]
    assert report.findings[0].evidence_ids == ["evidence-1"]
