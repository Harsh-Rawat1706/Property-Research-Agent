from html import escape
from urllib.parse import urlparse

import streamlit.components.v1 as components


def safe_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value if "://" in value else f"https://{value}")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return parsed.geturl()


def _cards(preferences: dict, report: dict) -> str:
    budget = preferences.get("budget_inr")
    budget_text = "Not available"
    if isinstance(budget, (int, float)):
        if budget >= 10_000_000:
            budget_text = f"₹{budget / 10_000_000:.2f} crore"
        elif budget >= 100_000:
            budget_text = f"₹{budget / 100_000:.2f} lakh"
        else:
            budget_text = f"₹{budget:,.0f}"
    cards = [
        ("Location", f"{preferences.get('preferred_cities', ['Not available'])[0] if preferences.get('preferred_cities') else 'Not available'}"),
        ("Property type", str(preferences.get("property_type", "Not available")).replace("_", " ").title()),
        ("Budget", budget_text),
        ("Horizon", f"{preferences.get('investment_horizon_years', 'Not available')} years"),
    ]
    return "".join(
        f'<div class="snapshot-card"><span>{escape(label)}</span><strong>{escape(value)}</strong></div>'
        for label, value in cards
    )


def render_report(report: dict, preferences: dict | None = None, research: dict | None = None):
    preferences = preferences or report.get("investment_profile") or {}
    research = research or {}
    verdict = escape(str(report.get("verdict") or "INSUFFICIENT DATA"))
    investment_recommendation = escape(
        str(report.get("investment_recommendation") or "INSUFFICIENT_DATA")
        .replace("_", " ")
    )
    investment_score = report.get("investment_score_percent")
    if not isinstance(investment_score, (int, float)):
        investment_score = 0
    investment_score = max(0, min(100, int(investment_score)))
    status = escape(str(report.get("report_status") or "provisional").replace("_", " ").title())
    locality = escape(str(report.get("locality") or "Not available"))
    city = escape(str(report.get("city") or "Not available"))
    title = escape(f"{locality} Investment Research")

    reasons = "".join(
        f"<li>{escape(str(reason))}</li>"
        for reason in report.get("verdict_reasons") or []
    )
    missing = "".join(
        f"<li>{escape(str(item))}</li>"
        for item in report.get("critical_missing_information") or report.get("data_gaps") or []
    )

    ranking_rows = ""
    for item in report.get("locality_rankings") or []:
        component_scores = item.get("component_scores") or {}
        completeness = (item.get("data_completeness") or {}).get("percentage")
        ranking_rows += (
            "<tr>"
            f"<td><strong>{escape(str(item.get('locality_name', 'Unknown')))}</strong></td>"
            f"<td>{escape(str(item.get('score', 'N/A')))}</td>"
            f"<td>{escape(str(component_scores.get('budget_compatibility', 'N/A')))}</td>"
            f"<td>{escape(str(component_scores.get('infrastructure', 'N/A')))}</td>"
            f"<td>{escape(str(component_scores.get('connectivity', 'N/A')))}</td>"
            f"<td>{escape(str(completeness if completeness is not None else 'N/A'))}%</td>"
            "</tr>"
        )

    listing_rows = ""
    for item in report.get("property_listing_evidence") or []:
        url = safe_url(item.get("source_url"))
        source = (
            f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f"{escape(str(item.get('source_title') or 'Source'))}</a>"
            if url else escape(str(item.get("source_title") or "Source unavailable"))
        )
        listing_rows += (
            "<tr>"
            f"<td>{escape(str(item.get('locality_name', 'Unknown')))}</td>"
            f"<td>{escape(str(item.get('price_text', 'Not available')))}</td>"
            f"<td>{escape(str(item.get('property_type') or 'Not available'))}</td>"
            f"<td>{escape(str(item.get('area_sqft') or 'Not available'))}</td>"
            f"<td>{source}</td>"
            "</tr>"
        )

    risk_rows = ""
    for risk in report.get("risks") or []:
        risk_rows += (
            "<tr>"
            f"<td><strong>{escape(str(risk.get('title', 'Risk')))}</strong></td>"
            f"<td>{escape(str(risk.get('category', 'unknown')).title())}</td>"
            f"<td><span class='risk {escape(str(risk.get('severity', 'unknown')))}'>{escape(str(risk.get('severity', 'unknown')).upper())}</span></td>"
            f"<td>{escape(str(risk.get('potential_impact', 'Not available')))}</td>"
            f"<td>{escape(str(risk.get('verification_action', 'Independent verification required')))}</td>"
            "</tr>"
        )

    scenario_cards = ""
    for scenario in report.get("scenarios") or []:
        assumptions = "".join(
            f"<li>{escape(str(item))}</li>"
            for item in scenario.get("assumptions") or []
        )
        limitations = "".join(
            f"<li>{escape(str(item))}</li>"
            for item in scenario.get("limitations") or []
        )
        scenario_cards += (
            '<div class="scenario-card">'
            f"<h4>{escape(str(scenario.get('label') or scenario.get('name')).title())}</h4>"
            f"<strong>Assumptions</strong><ul>{assumptions}</ul>"
            f"<strong>Limitations</strong><ul>{limitations}</ul>"
            "</div>"
        )

    source_rows = ""
    for source in report.get("sources") or []:
        url = safe_url(source.get("source_url") or source.get("url"))
        link = (
            f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f"{escape(str(source.get('title') or source.get('source_name') or 'Source'))}</a>"
            if url else escape(str(source.get("title") or "Source unavailable"))
        )
        source_rows += (
            "<tr>"
            f"<td>{link}</td>"
            f"<td>{escape(str(source.get('source_name') or 'Not identified'))}</td>"
            f"<td>{escape(str(source.get('published_at') or 'Not available'))}</td>"
            "</tr>"
        )

    checklist = "".join(
        f"<li>{escape(str(item))}</li>"
        for item in report.get("due_diligence_checklist") or []
    )
    summary = escape(str(report.get("executive_summary") or "No executive summary is available."))
    disclaimer = escape(str(report.get("disclaimer") or "Research assistance only; not certified financial or legal advice."))

    css_path = __import__("pathlib").Path(__file__).resolve().parents[1] / "styles" / "report.css"
    css = css_path.read_text(encoding="utf-8") if css_path.exists() else ""

    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>{css}</style></head>
<body>
<main class="report">
  <header class="cover">
    <div><div class="brand">ESTATEIQ / RESEARCH INTELLIGENCE</div><h1>{title}</h1><p>{city}, India</p></div>
    <div class="cover-meta"><span>REPORT STATUS</span><strong>{status}</strong><span>REPORT ID</span><code>{escape(str(report.get('report_id') or 'Not available'))}</code></div>
  </header>
  <section class="snapshot">{_cards(preferences, report)}</section>
  <section class="verdict">
    <div>
      <span>EXECUTIVE INVESTMENT VERDICT</span>
      <h2>{verdict}</h2>
      <div class="investment-score">
        <div><span>RECOMMENDATION</span><strong>{investment_recommendation}</strong></div>
        <div><span>INVESTMENT CONFIDENCE</span><strong>{investment_score}%</strong></div>
      </div>
      <div class="score-track"><div class="score-fill" style="width:{investment_score}%"></div></div>
    </div>
    <p>{summary}</p>
  </section>
  <section><h3>Why this verdict was assigned</h3><ul>{reasons}</ul></section>
  <section><h3>Critical missing information</h3><ul>{missing or '<li>No additional data gaps were recorded.</li>'}</ul></section>
  <section><h3>Locality ranking</h3>
    <div class="table-wrap"><table><thead><tr><th>Locality</th><th>Overall</th><th>Budget</th><th>Infrastructure evidence</th><th>Connectivity evidence</th><th>Completeness</th></tr></thead><tbody>{ranking_rows or '<tr><td colspan="6">No ranking data available.</td></tr>'}</tbody></table></div>
  </section>
  <section><h3>Property evidence</h3>
    <div class="table-wrap"><table><thead><tr><th>Locality</th><th>Price evidence</th><th>Property type</th><th>Area</th><th>Source</th></tr></thead><tbody>{listing_rows or '<tr><td colspan="5">No verified listing evidence available.</td></tr>'}</tbody></table></div>
  </section>
  <section><h3>Risk assessment</h3>
    <div class="table-wrap"><table><thead><tr><th>Risk</th><th>Category</th><th>Severity</th><th>Potential impact</th><th>Verification</th></tr></thead><tbody>{risk_rows or '<tr><td colspan="5">No detailed risks were recorded.</td></tr>'}</tbody></table></div>
  </section>
  <section><h3>Analytical scenarios</h3><div class="scenario-grid">{scenario_cards or '<p>No scenarios available.</p>'}</div></section>
  <section><h3>Due-diligence checklist</h3><ul class="checklist">{checklist or '<li>Complete independent property and locality verification.</li>'}</ul></section>
  <section><h3>Sources and evidence register</h3>
    <div class="table-wrap"><table><thead><tr><th>Source</th><th>Publisher</th><th>Publication date</th></tr></thead><tbody>{source_rows or '<tr><td colspan="3">No source register is available.</td></tr>'}</tbody></table></div>
  </section>
  <footer><p>{disclaimer}</p><button onclick="window.print()">Print report</button></footer>
</main>
</body></html>"""

    components.html(html, height=1100, scrolling=True)
