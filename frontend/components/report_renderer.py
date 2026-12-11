from html import escape
from pathlib import Path
import re
from urllib.parse import urlparse

import streamlit.components.v1 as components


_FORBIDDEN_TEXT = re.compile(
    r"\b(?:unknown|null|none|error|traceback|no evidence found|"
    r"research failed|synthesis failed|no items reported|"
    r"automated narrative synthesis unavailable|evidence id|"
    r"source score|freshness score|relevance score|completeness score|"
    r"missing data|missing information|insufficient data)\b",
    re.IGNORECASE,
)


def safe_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value if "://" in value else f"https://{value}")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return parsed.geturl()


def _safe_text(value: object) -> str:
    text = " ".join(str(value).split())
    return "" if not text or _FORBIDDEN_TEXT.search(text) else escape(text)


def _claim_list(items: list[dict], limit: int) -> str:
    rows = []
    for item in items[:limit]:
        if not isinstance(item, dict):
            continue
        text = _safe_text(item.get("text", ""))
        if text:
            rows.append(f"<li>{text}</li>")
    return "".join(rows)


def render_report(report: dict, preferences: dict | None = None):
    preferences = preferences or report.get("investment_profile") or {}
    brief = report.get("investor_brief") or {}
    locality = _safe_text(report.get("locality", "")) or "Property research"
    city = _safe_text(report.get("city", ""))
    overview = _claim_list([brief.get("overview") or {}], 1)

    sections = []
    for heading, key, limit in (
        ("Connectivity", "connectivity", 4),
        ("Key developments", "developments", 3),
        ("Advantages", "advantages", 3),
        ("Concerns", "concerns", 2),
    ):
        rows = []
        if key == "developments":
            for item in brief.get(key, [])[:limit]:
                if not isinstance(item, dict):
                    continue
                name = _safe_text(item.get("name", ""))
                benefit = _safe_text(item.get("benefit", ""))
                status = str(item.get("status", ""))
                if name and benefit and status in {
                    "operational",
                    "under_construction",
                    "approved",
                    "proposed",
                    "announced",
                }:
                    rows.append(
                        f"<li><strong>{name}</strong> "
                        f"({escape(status.replace('_', ' ').title())}): "
                        f"{benefit}</li>"
                    )
        else:
            rows = _claim_list(brief.get(key, []), limit).split("</li>")
            rows = [row + "</li>" for row in rows if row]
        if rows:
            sections.append(
                f"<section><h2>{heading}</h2><ul>{''.join(rows)}</ul></section>"
            )

    verdict = _safe_text(brief.get("verdict", ""))
    investment_view = _claim_list([brief.get("investment_view") or {}], 1)
    takeaway = _claim_list([brief.get("final_takeaway") or {}], 1)
    closing = ""
    if verdict or investment_view:
        closing += (
            '<section class="view"><h2>Investor view</h2>'
            f"<strong>{verdict}</strong><ul>{investment_view}</ul></section>"
        )
    if takeaway:
        closing += f"<section><h2>Takeaway</h2><ul>{takeaway}</ul></section>"

    source_links = []
    for source in brief.get("sources", [])[:5]:
        if not isinstance(source, dict):
            continue
        title = _safe_text(source.get("title", ""))
        url = safe_url(source.get("source_url"))
        if title and url:
            source_links.append(
                f'<li><a href="{escape(url, quote=True)}" '
                f'target="_blank" rel="noopener noreferrer">{title}</a></li>'
            )
    source_section = (
        f"<section><h2>Sources</h2><ul>{''.join(source_links)}</ul></section>"
        if source_links else ""
    )

    profile_items = []
    for label, key in (
        ("Property", "property_type"),
        ("Budget", "budget_inr"),
        ("Horizon", "investment_horizon_years"),
    ):
        value = preferences.get(key)
        if value is not None and value != "":
            profile_items.append(
                f"<div><span>{label}</span><strong>{escape(str(value))}</strong></div>"
            )
    profile = "".join(profile_items)

    css_path = Path(__file__).resolve().parents[1] / "styles" / "report.css"
    css = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
{css}
body {{ background: #f4f7f4; }}
.brief {{ max-width: 900px; margin: auto; padding: 28px; color: #172235; }}
.brief header {{ border-bottom: 1px solid #dfe5df; padding: 18px 0; }}
.brief .brand {{ color: #246b47; font-size: 11px; letter-spacing: 1.8px; font-weight: 800; }}
.brief h1 {{ color: #173b2c; margin: 8px 0 4px; }}
.brief .profile {{ display: flex; flex-wrap: wrap; gap: 12px; padding: 16px 0; }}
.brief .profile div {{ background: white; border: 1px solid #e4e9e3; border-radius: 8px; padding: 10px 14px; }}
.brief .profile span {{ display: block; color: #697268; font-size: 10px; text-transform: uppercase; }}
.brief .view {{ background: #173b2c; color: white; border-radius: 10px; padding: 16px; }}
.brief .view h2 {{ color: white; border: 0; }}
.brief h2 {{ color: #173b2c; font-size: 17px; border-bottom: 1px solid #dfe5df; padding-bottom: 6px; }}
.brief li {{ line-height: 1.55; margin: 5px 0; }}
.brief a {{ color: #246b47; }}
</style></head>
<body><main class="brief">
  <header><div class="brand">ESTATEIQ / INVESTOR BRIEF</div>
    <h1>{locality}</h1><p>{city}</p></header>
  <section class="profile">{profile}</section>
  {f'<section><h2>Locality overview</h2><ul>{overview}</ul></section>' if overview else ''}
  {''.join(sections)}{closing}{source_section}
  <footer><p>EstateIQ | Research assistance only</p></footer>
</main></body></html>"""

    components.html(html, height=1200, scrolling=True)
