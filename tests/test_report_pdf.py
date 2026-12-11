from io import BytesIO

from pypdf import PdfReader

from frontend.components import report_renderer
from frontend.components.report_pdf import build_report_pdf


def _report():
    sentence = (
        "Dwarka Sector 10 offers planned residential access near community "
        "facilities and connected transport corridors across New Delhi."
    )
    return {
        "locality": "Dwarka Sector 10",
        "city": "New Delhi",
        "executive_summary": "Internal report content must not be exposed.",
        "evidence_quality": [{"evidence_id": "ev-private", "total_score": 99}],
        "investment_profile": {
            "property_type": "apartment",
            "budget_inr": 7_500_000,
            "investment_horizon_years": 5,
        },
        "investor_brief": {
            "overview": {"text": sentence, "evidence_ids": ["ev-1"]},
            "connectivity": [
                {"text": sentence, "evidence_ids": ["ev-1"]}
                for _ in range(4)
            ],
            "developments": [
                {
                    "name": f"Metro improvement {index}",
                    "status": "approved",
                    "benefit": sentence,
                    "evidence_ids": ["ev-1"],
                }
                for index in range(3)
            ],
            "advantages": [
                {"text": sentence, "evidence_ids": ["ev-1"]}
                for _ in range(3)
            ],
            "concerns": [
                {"text": sentence, "evidence_ids": ["ev-1"]}
                for _ in range(2)
            ],
            "verdict": "WORTH EXPLORING",
            "investment_view": {"text": sentence, "evidence_ids": ["ev-1"]},
            "final_takeaway": {"text": sentence, "evidence_ids": ["ev-1"]},
            "sources": [
                {
                    "title": f"Public planning source {index}",
                    "source_url": f"https://example.com/source-{index}",
                    "evidence_id": f"ev-{index}",
                }
                for index in range(5)
            ],
        },
    }


def test_pdf_is_one_page_and_contains_only_customer_brief():
    pdf = build_report_pdf(_report())
    reader = PdfReader(BytesIO(pdf))
    extracted = reader.pages[0].extract_text()

    assert pdf.startswith(b"%PDF-")
    assert len(reader.pages) == 1
    assert "Dwarka Sector 10" in extracted
    assert "Locality overview" in extracted
    assert "Internal report content" not in extracted
    assert "ev-private" not in extracted
    assert "Evidence:" not in extracted
    assert "unknown" not in extracted.lower()


def test_pdf_source_names_are_clickable_links():
    reader = PdfReader(BytesIO(build_report_pdf(_report())))
    annotations = reader.pages[0].get("/Annots")

    assert annotations
    urls = {
        annotation.get_object()["/A"]["/URI"]
        for annotation in annotations
    }
    assert "https://example.com/source-0" in urls
    assert "https://example.com/source-4" in urls


def test_pdf_uses_requested_locality_and_omits_internal_text():
    report = _report()
    report["locality"] = "Baner"
    report["city"] = "Pune"
    report["investor_brief"] = {
        "overview": {
            "text": "Baner in Pune is a residential locality.",
            "evidence_ids": ["ev-1"],
        }
    }
    extracted = PdfReader(
        BytesIO(build_report_pdf(report))
    ).pages[0].extract_text()

    assert "Baner" in extracted
    assert "Dwarka" not in extracted


def test_html_report_shows_brief_and_escapes_claim_text(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        report_renderer.components,
        "html",
        lambda html, **kwargs: captured.update(html=html),
    )

    report = _report()
    report["investor_brief"]["overview"]["text"] = "<script>unsafe</script>"
    report_renderer.render_report(report)

    assert "ESTATEIQ / INVESTOR BRIEF" in captured["html"]
    assert "Locality overview" in captured["html"]
    assert "&lt;script&gt;unsafe&lt;/script&gt;" in captured["html"]
    assert "<script>unsafe</script>" not in captured["html"]
    assert "ev-private" not in captured["html"]
    assert "Internal report content" not in captured["html"]
