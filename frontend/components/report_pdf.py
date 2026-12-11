from io import BytesIO
import re
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from frontend.components.report_renderer import safe_url


_FORBIDDEN_TEXT = re.compile(
    r"\b(?:unknown|null|none|error|traceback|no evidence found|"
    r"research failed|synthesis failed|no items reported|"
    r"automated narrative synthesis unavailable|evidence id|"
    r"source score|freshness score|relevance score|completeness score|"
    r"missing data|missing information|insufficient data)\b",
    re.IGNORECASE,
)
_ALLOWED_STATUSES = {
    "operational",
    "under_construction",
    "approved",
    "proposed",
    "announced",
}


def _safe_text(value: object) -> str:
    text = " ".join(str(value).split())
    if not text or _FORBIDDEN_TEXT.search(text):
        return ""
    return escape(
        text.replace("₹", "INR ")
        .replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("–", "-")
        .replace("—", "-")
        .replace("’", "'")
        .replace("\u00a0", " ")
        .replace("\u202f", " ")
    )


def _claim_text(claim: dict | None) -> str:
    return _safe_text(claim.get("text", "")) if isinstance(claim, dict) else ""


def _draw_paragraph(
    pdf: canvas.Canvas,
    text: str,
    style: ParagraphStyle,
    x: float,
    top: float,
    width: float,
    bottom: float,
) -> float | None:
    paragraph = Paragraph(text, style)
    _, height = paragraph.wrap(width, top - bottom)
    if top - height < bottom:
        return None
    paragraph.drawOn(pdf, x, top - height)
    return top - height - 4


def build_report_pdf(
    report: dict,
    preferences: dict | None = None,
) -> bytes:
    preferences = preferences or report.get("investment_profile") or {}
    brief = report.get("investor_brief") or {}
    page_width, page_height = A4
    left = right = 16 * mm
    bottom = 16 * mm
    width = page_width - left - right
    footer_limit = bottom + 16
    buffer = BytesIO()
    pdf = canvas.Canvas(
        buffer,
        pagesize=A4,
        pageCompression=1,
        invariant=1,
    )
    pdf.setTitle(f"{report.get('locality', 'Locality')} Investor Brief")
    pdf.setAuthor("EstateIQ")

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BriefTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=23,
        alignment=0,
        textColor=colors.HexColor("#173b2c"),
        spaceAfter=0,
    )
    body_style = ParagraphStyle(
        "BriefBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#25332b"),
        spaceAfter=0,
    )
    heading_style = ParagraphStyle(
        "BriefHeading",
        parent=body_style,
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=12,
        textColor=colors.HexColor("#173b2c"),
    )
    source_style = ParagraphStyle(
        "BriefSource",
        parent=body_style,
        fontSize=7.5,
        leading=9,
        textColor=colors.HexColor("#246b47"),
    )

    y = page_height - 13 * mm
    pdf.setFillColor(colors.HexColor("#246b47"))
    pdf.setFont("Helvetica-Bold", 7)
    pdf.drawString(left, y, "ESTATEIQ  /  INVESTOR BRIEF")
    y -= 8 * mm
    raw_locality = str(report.get("locality", "")).title()
    locality = _safe_text(raw_locality)
    title = _safe_text(f"{raw_locality} | {report.get('city', '')}")
    if not title:
        title = locality or "Property investment brief"
    title_bottom = _draw_paragraph(
        pdf, title, title_style, left, y, width, footer_limit + 80
    )
    if title_bottom is not None:
        y = title_bottom
    y -= 3 * mm

    profile_fields = []
    property_type = _safe_text(
        str(preferences.get("property_type", "")).replace("_", " ").title()
    )
    budget = preferences.get("budget_inr")
    if isinstance(budget, (int, float)):
        if budget >= 10_000_000:
            budget_text = f"INR {budget / 10_000_000:.2f} crore"
        elif budget >= 100_000:
            budget_text = f"INR {budget / 100_000:.2f} lakh"
        else:
            budget_text = f"INR {budget:,.0f}"
        profile_fields.append(f"Budget: {budget_text}")
    horizon = preferences.get("investment_horizon_years")
    if isinstance(horizon, (int, float)):
        profile_fields.append(f"Horizon: {horizon:g} years")
    if property_type:
        profile_fields.insert(0, f"Property: {property_type}")
    profile = escape("  |  ".join(profile_fields))
    if profile:
        profile_bottom = _draw_paragraph(
            pdf, profile, body_style, left, y, width, footer_limit + 70
        )
        if profile_bottom is not None:
            y = profile_bottom

    pdf.setStrokeColor(colors.HexColor("#dfe8df"))
    pdf.setLineWidth(0.8)
    pdf.line(left, y, page_width - right, y)
    y -= 8
    content_bottom = footer_limit + 100

    def draw_section(title_text: str, rows: list[str], limit: int) -> None:
        nonlocal y
        candidates = [row for row in rows if row]
        if not candidates:
            return
        heading = _draw_paragraph(
            pdf,
            escape(title_text),
            heading_style,
            left,
            y,
            width,
            content_bottom,
        )
        if heading is None:
            return
        y = heading - 1
        drawn = 0
        for row in candidates[:limit]:
            next_y = _draw_paragraph(
                pdf,
                row,
                body_style,
                left + 2 * mm,
                y,
                width - 2 * mm,
                content_bottom,
            )
            if next_y is None:
                break
            y = next_y
            drawn += 1
        if not drawn:
            y += 13

    overview = _claim_text(brief.get("overview"))
    if overview:
        draw_section("Locality overview", [overview], 1)

    draw_section(
        "Connectivity",
        [_claim_text(item) for item in brief.get("connectivity", [])],
        4,
    )

    development_rows = []
    for item in brief.get("developments", [])[:3]:
        if not isinstance(item, dict):
            continue
        name = _safe_text(item.get("name", ""))
        benefit = _safe_text(item.get("benefit", ""))
        status = str(item.get("status", ""))
        if name and benefit and status in _ALLOWED_STATUSES:
            status_label = status.replace("_", " ").title()
            development_rows.append(
                f"<b>{name}</b> ({escape(status_label)}): {benefit}"
            )
    draw_section("Key developments", development_rows, 3)

    draw_section(
        "Advantages",
        [_claim_text(item) for item in brief.get("advantages", [])],
        3,
    )
    draw_section(
        "Concerns",
        [_claim_text(item) for item in brief.get("concerns", [])],
        2,
    )

    verdict = _safe_text(brief.get("verdict", ""))
    if verdict:
        draw_section("Investor view", [f"<b>{verdict}</b>"], 1)
    investment_view = _claim_text(brief.get("investment_view"))
    if investment_view:
        draw_section("Investment view", [investment_view], 1)
    takeaway = _claim_text(brief.get("final_takeaway"))
    if takeaway:
        draw_section("Takeaway", [takeaway], 1)

    sources = []
    for item in brief.get("sources", [])[:5]:
        if not isinstance(item, dict):
            continue
        source_title = _safe_text(item.get("title", ""))
        source_url = safe_url(item.get("source_url"))
        if source_title and source_url:
            sources.append(
                f'<link href={quoteattr(source_url)} color="#246b47">'
                f"{source_title}</link>"
            )
    if sources:
        source_heading = _draw_paragraph(
            pdf,
            "Sources",
            heading_style,
            left,
            y,
            width,
            footer_limit,
        )
        if source_heading is not None:
            y = source_heading - 1
            for source in sources:
                next_y = _draw_paragraph(
                    pdf, source, source_style, left + 2 * mm, y, width - 2 * mm, footer_limit
                )
                if next_y is None:
                    break
                y = next_y

    pdf.setStrokeColor(colors.HexColor("#dfe8df"))
    pdf.line(left, bottom + 11, page_width - right, bottom + 11)
    pdf.setFillColor(colors.HexColor("#697268"))
    pdf.setFont("Helvetica", 7)
    pdf.drawString(left, bottom, "EstateIQ  |  Research assistance only")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
