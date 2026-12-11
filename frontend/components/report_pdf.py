from io import BytesIO
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from frontend.components.report_renderer import safe_url


def _text(value) -> str:
    text = str(value if value not in (None, "") else "Not available")
    text = (
        text.replace("₹", "INR ")
        .replace("–", "-")
        .replace("—", "-")
        .replace("’", "'")
    )
    return escape(text)


def _paragraph(value, style) -> Paragraph:
    return Paragraph(_text(value).replace("\n", "<br/>"), style)


def _bullet_items(items: list, style) -> list:
    if not items:
        return [_paragraph("No information available.", style)]
    return [
        _paragraph(f"- {item}", style)
        for item in items
    ]


def _claim_items(items: list[dict], style) -> list:
    if not items:
        return [_paragraph("No source-backed information available.", style)]
    return [
        _paragraph(
            f"- {item.get('text', 'Not available')} "
            f"(Evidence: {', '.join(item.get('evidence_ids') or []) or 'not cited'})",
            style,
        )
        for item in items
    ]


def _table(rows: list[list], widths: list[float]) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#173b2c")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#dfe5df")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white,
            colors.HexColor("#f5f8f5"),
        ]),
    ]))
    return table


def build_report_pdf(
    report: dict,
    preferences: dict | None = None,
) -> bytes:
    preferences = preferences or report.get("investment_profile") or {}
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"{report.get('locality', 'Locality')} Investment Research",
        author="EstateIQ",
    )
    base = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=base["Title"],
        textColor=colors.HexColor("#173b2c"),
        fontSize=22,
        leading=27,
        alignment=TA_CENTER,
        spaceAfter=6,
    )
    heading_style = ParagraphStyle(
        "ReportHeading",
        parent=base["Heading2"],
        textColor=colors.HexColor("#173b2c"),
        fontSize=13,
        leading=16,
        spaceBefore=12,
        spaceAfter=6,
        keepWithNext=True,
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=base["BodyText"],
        fontSize=9,
        leading=13,
        spaceAfter=4,
    )
    small_style = ParagraphStyle(
        "ReportSmall",
        parent=body_style,
        fontSize=7.5,
        leading=10,
    )
    header_style = ParagraphStyle(
        "ReportTableHeader",
        parent=small_style,
        textColor=colors.white,
        fontName="Helvetica-Bold",
    )
    cell_style = small_style
    width = A4[0] - 32 * mm
    content = [
        Spacer(1, 8 * mm),
        _paragraph(
            f"{report.get('locality', 'Locality')} Investment Research",
            title_style,
        ),
        _paragraph(
            f"{report.get('city', 'City')} | "
            f"Status: {str(report.get('report_status', 'provisional')).replace('_', ' ').title()}",
            body_style,
        ),
        _paragraph(
            f"Verdict: {report.get('verdict', 'INSUFFICIENT DATA')} | "
            f"Recommendation: {str(report.get('investment_recommendation', 'INSUFFICIENT_DATA')).replace('_', ' ')} | "
            f"Evidence score: {report.get('investment_score_percent', 0)}%",
            body_style,
        ),
        Spacer(1, 4 * mm),
        _paragraph("Executive summary", heading_style),
        _paragraph(
            report.get("executive_summary", "No summary is available."),
            body_style,
        ),
    ]

    snapshot = [
        [
            _paragraph("Property type", header_style),
            _paragraph("Budget", header_style),
            _paragraph("Horizon", header_style),
            _paragraph("Risk tolerance", header_style),
        ],
        [
            _paragraph(
                str(preferences.get("property_type", "Not available")).replace("_", " ").title(),
                cell_style,
            ),
            _paragraph(preferences.get("budget_inr", "Not available"), cell_style),
            _paragraph(
                f"{preferences.get('investment_horizon_years', 'Not available')} years",
                cell_style,
            ),
            _paragraph(preferences.get("risk_tolerance", "Not available"), cell_style),
        ],
    ]
    content.extend([
        _table(snapshot, [width * .25] * 4),
        _paragraph("Quick summary", heading_style),
    ])
    quick = report.get("quick_summary") or {}
    for label, key in (
        ("Promising", "promising"),
        ("Needs attention", "needs_attention"),
    ):
        content.append(_paragraph(label, base["Heading3"]))
        content.extend(_claim_items(quick.get(key) or [], body_style))
    for label, key in (("Unknown", "unknown"), ("Next steps", "next_steps")):
        content.append(_paragraph(label, base["Heading3"]))
        content.extend(_bullet_items(quick.get(key) or [], body_style))

    sections = (
        ("Locality overview", "locality_overview"),
        ("Advantages", "advantages"),
        ("Disadvantages", "disadvantages"),
        ("Investment potential", "investment_potential"),
    )
    for title, key in sections:
        content.append(_paragraph(title, heading_style))
        content.extend(_claim_items(report.get(key) or [], body_style))

    content.append(_paragraph("Budget assessment", heading_style))
    budget_rows = [[
        _paragraph(label, header_style)
        for label in ("Locality", "Property type", "Status", "Assessment")
    ]]
    for item in report.get("budget_assessments") or []:
        budget_rows.append([
            _paragraph(item.get("locality_name"), cell_style),
            _paragraph(str(item.get("property_type", "")).replace("_", " "), cell_style),
            _paragraph(item.get("status"), cell_style),
            _paragraph(item.get("explanation"), cell_style),
        ])
    if len(budget_rows) == 1:
        budget_rows.append([
            _paragraph("No assessment available.", cell_style),
            _paragraph("", cell_style),
            _paragraph("", cell_style),
            _paragraph("", cell_style),
        ])
    content.append(_table(
        budget_rows,
        [width * .18, width * .18, width * .19, width * .45],
    ))

    content.append(_paragraph("Property listing evidence", heading_style))
    listing_rows = [[
        _paragraph(label, header_style)
        for label in ("Locality", "Asking price", "Type / area", "Source")
    ]]
    for item in report.get("property_listing_evidence") or []:
        source_url = safe_url(item.get("source_url"))
        source_title = _text(item.get("source_title", "Source"))
        source = (
            f"<link href={quoteattr(source_url)} color=\"#246b47\">{source_title}</link>"
            if source_url
            else source_title
        )
        area = item.get("area_text") or item.get("area_sqft") or "Area not stated"
        listing_rows.append([
            _paragraph(item.get("locality_name"), cell_style),
            _paragraph(item.get("price_text"), cell_style),
            _paragraph(
                f"{str(item.get('property_type') or 'Unknown').replace('_', ' ')}; {area}",
                cell_style,
            ),
            Paragraph(source, cell_style),
        ])
    if len(listing_rows) == 1:
        listing_rows.append([
            _paragraph("No verified listing evidence available.", cell_style),
            _paragraph("", cell_style),
            _paragraph("", cell_style),
            _paragraph("", cell_style),
        ])
    content.append(_table(
        listing_rows,
        [width * .18, width * .22, width * .26, width * .34],
    ))

    content.append(_paragraph("Infrastructure projects", heading_style))
    project_rows = [[
        _paragraph(label, header_style)
        for label in ("Project", "Status", "Location / relevance", "Uncertainty")
    ]]
    for item in report.get("infrastructure_projects") or []:
        project_rows.append([
            _paragraph(item.get("name"), cell_style),
            _paragraph(item.get("status"), cell_style),
            _paragraph(
                f"{item.get('location', '')} {item.get('relevance', '')} "
                f"Evidence: {', '.join(item.get('evidence_ids') or []) or 'not cited'}",
                cell_style,
            ),
            _paragraph(item.get("uncertainty"), cell_style),
        ])
    if len(project_rows) == 1:
        project_rows.append([
            _paragraph("No source-backed projects available.", cell_style),
            _paragraph("", cell_style),
            _paragraph("", cell_style),
            _paragraph("", cell_style),
        ])
    content.append(_table(
        project_rows,
        [width * .23, width * .17, width * .34, width * .26],
    ))

    content.append(_paragraph("Risks and mitigations", heading_style))
    for risk in report.get("risks") or []:
        content.extend([
            _paragraph(
                f"{risk.get('title', 'Risk')} "
                f"({str(risk.get('severity', 'unknown')).upper()})",
                base["Heading3"],
            ),
            _paragraph(risk.get("potential_impact"), body_style),
            _paragraph(
                f"Verification: {risk.get('verification_action', 'Independent verification required')}",
                body_style,
            ),
            _paragraph(
                f"Evidence IDs: {', '.join(risk.get('evidence_ids') or []) or 'Not source-cited'}",
                small_style,
            ),
        ])
    if not report.get("risks"):
        content.append(_paragraph("No detailed risks were recorded.", body_style))

    content.append(_paragraph("Research findings", heading_style))
    for finding in report.get("findings") or []:
        content.extend([
            _paragraph(
                f"{str(finding.get('category', 'Research')).replace('_', ' ').title()} "
                f"({finding.get('confidence', 'unknown')} confidence)",
                base["Heading3"],
            ),
            _paragraph(finding.get("finding"), body_style),
            _paragraph(
                f"Evidence IDs: {', '.join(finding.get('evidence_ids') or []) or 'Not cited'}",
                small_style,
            ),
        ])
    if not report.get("findings"):
        content.append(_paragraph("No supported findings were available.", body_style))

    content.append(_paragraph("Sources", heading_style))
    source_rows = [[
        _paragraph(label, header_style)
        for label in ("Source", "Publisher / date", "Information used")
    ]]
    for item in report.get("sources") or []:
        source_url = safe_url(item.get("source_url") or item.get("url"))
        source_title = _text(item.get("title") or "Source")
        source_reference = _text(
            item.get("evidence_id") or item.get("category") or "Source"
        )
        source = (
            f"<link href={quoteattr(source_url)} color=\"#246b47\">{source_title}</link>"
            if source_url
            else source_title
        )
        publisher_date = " | ".join(
            str(value)
            for value in (item.get("source_name"), item.get("published_at"))
            if value
        ) or "Not identified"
        source_rows.append([
            Paragraph(
                f"{source}<br/>Reference: {source_reference}",
                cell_style,
            ),
            _paragraph(publisher_date, cell_style),
            _paragraph(item.get("information_used"), cell_style),
        ])
    if len(source_rows) == 1:
        source_rows.append([
            _paragraph("No source register available.", cell_style),
            _paragraph("", cell_style),
            _paragraph("", cell_style),
        ])
    content.append(_table(
        source_rows,
        [width * .28, width * .22, width * .5],
    ))

    for title, key in (
        ("Critical information gaps", "critical_missing_information"),
        ("Due-diligence checklist", "due_diligence_checklist"),
    ):
        content.append(_paragraph(title, heading_style))
        content.extend(_bullet_items(report.get(key) or [], body_style))
    content.extend([
        _paragraph("Disclaimer", heading_style),
        _paragraph(report.get("disclaimer", "Research assistance only."), small_style),
    ])

    def draw_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#697268"))
        canvas.drawString(16 * mm, 10 * mm, "EstateIQ | Research assistance only")
        canvas.drawRightString(A4[0] - 16 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(
        content,
        onFirstPage=draw_footer,
        onLaterPages=draw_footer,
    )
    return buffer.getvalue()
