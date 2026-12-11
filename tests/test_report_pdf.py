from frontend.components import report_renderer
from frontend.components.report_pdf import build_report_pdf


def test_pdf_export_returns_a_complete_pdf_document():
    pdf = build_report_pdf({
        "locality": "Baner",
        "city": "Pune",
        "report_status": "insufficient_data",
        "verdict": "INSUFFICIENT DATA",
        "investment_recommendation": "INSUFFICIENT_DATA",
        "executive_summary": "Not enough evidence is available.",
        "property_listing_evidence": [
            {
                "locality_name": "Baner",
                "price_text": "₹75 lakh",
                "property_type": "apartment",
                "source_title": "2 BHK listing",
                "source_url": "https://example.com/listing",
            }
        ],
        "quick_summary": {
            "unknown": ["Current listing availability is unknown."],
            "next_steps": ["Verify documents independently."],
        },
        "disclaimer": "Research assistance only.",
    })

    assert pdf.startswith(b"%PDF-")
    assert pdf.rstrip().endswith(b"%%EOF")


def test_html_report_shows_evidence_sections_and_escapes_claim_text(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        report_renderer.components,
        "html",
        lambda html, **kwargs: captured.update(html=html),
    )

    report_renderer.render_report({
        "locality": "Baner",
        "city": "Pune",
        "quick_summary": {
            "promising": [
                {"text": "<script>unsafe</script>", "evidence_ids": ["ev-1"]}
            ]
        },
        "locality_overview": [],
        "budget_assessments": [],
        "infrastructure_projects": [],
    })

    assert "Quick summary" in captured["html"]
    assert "Budget assessment" in captured["html"]
    assert "Infrastructure projects" in captured["html"]
    assert "&lt;script&gt;unsafe&lt;/script&gt;" in captured["html"]
    assert "<script>unsafe</script>" not in captured["html"]
