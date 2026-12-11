import json
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from backend.config.llm import llm
from backend.schemas.evidence_quality import EvidenceQuality
from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.report import (
    BriefDevelopment,
    BriefSource,
    EvidenceClaim,
    InvestorBrief,
    ResearchReport,
)
from backend.schemas.research import EvidenceItem, ResearchPlan


logger = logging.getLogger(__name__)
brief_llm = llm.with_structured_output(
    InvestorBrief,
    method="json_schema",
)

MAX_EVIDENCE_AGE = timedelta(days=365 * 5)
MAX_BRIEF_EVIDENCE = 24
_STOP_WORDS = {
    "about", "after", "also", "and", "are", "area", "available",
    "based", "could", "from", "have", "into", "near", "nearby",
    "only", "other", "some", "than", "that", "their", "there",
    "these", "this", "those", "through", "under", "very", "which",
    "with", "would",
}
_FORBIDDEN_TEXT = re.compile(
    r"\b(?:insufficient data|missing data|missing information|"
    r"automated narrative synthesis unavailable|synthesis failed|"
    r"research failed|no items reported|no evidence found|unknown|"
    r"null|none|error|traceback|evidence id|source score|freshness score|"
    r"relevance score|completeness score)\b",
    re.IGNORECASE,
)
_STATUS_TERMS = {
    "operational": ("operational", "in operation", "opened", "in service"),
    "under_construction": (
        "under construction",
        "construction is underway",
        "construction has begun",
    ),
    "approved": ("approved", "approval granted"),
    "proposed": ("proposed", "proposal"),
    "announced": ("announced", "announcement"),
}
_CITY_ALIASES = {
    "new delhi": ("new delhi", "delhi"),
    "delhi": ("delhi", "new delhi"),
    "gurugram": ("gurugram", "gurgaon"),
    "gurgaon": ("gurgaon", "gurugram"),
    "bengaluru": ("bengaluru", "bangalore"),
    "bangalore": ("bangalore", "bengaluru"),
}
_NCR_CITIES = {
    "delhi",
    "new delhi",
    "gurugram",
    "gurgaon",
    "noida",
    "greater noida",
    "faridabad",
    "ghaziabad",
}


def _normalized(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_text = f" {_normalized(text)} "
    normalized_phrase = _normalized(phrase)
    return bool(normalized_phrase) and f" {normalized_phrase} " in normalized_text


def _city_aliases(city: str) -> tuple[str, ...]:
    return _CITY_ALIASES.get(city.casefold().strip(), (city,))


def _matches_geographic_scope(
    item: EvidenceItem,
    locality: str,
    city: str,
    task_matches_scope: bool = False,
) -> bool:
    source_text = " ".join(
        part
        for part in (item.title or "", item.snippet)
        if part
    )
    locality_tokens = _normalized(locality).split()
    normalized_source = set(_normalized(source_text).split())
    if not locality_tokens or not set(locality_tokens).issubset(normalized_source):
        return False
    if not any(
        _contains_phrase(source_text, alias)
        for alias in _city_aliases(city)
    ) and not task_matches_scope:
        return False

    if city.casefold().strip() in {"delhi", "new delhi"} and any(
        _contains_phrase(source_text, other_city)
        for other_city in _NCR_CITIES - {"delhi", "new delhi"}
    ):
        return False
    return True


def filter_investor_evidence(
    locality: str,
    city: str,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    research_plan: ResearchPlan | None = None,
) -> list[EvidenceItem]:
    quality_by_id = {
        item.evidence_id: item
        for item in quality_reports
    }
    scoped_task_ids = {
        task.task_id
        for task in research_plan.tasks
        if _normalized(task.locality) == _normalized(locality)
        and any(
            _normalized(task.city) == _normalized(alias)
            for alias in _city_aliases(city)
        )
    } if research_plan is not None else set()
    if research_plan is not None and not scoped_task_ids:
        return []

    candidates = []
    seen_sources = set()
    now = datetime.now(timezone.utc)
    for item in evidence_items:
        quality = quality_by_id.get(item.evidence_id)
        if quality is None or quality.quality_level == "low":
            continue
        if not item.source_url:
            continue
        try:
            parts = urlsplit(str(item.source_url))
        except ValueError:
            continue
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            continue
        if item.published_at is not None:
            published_at = item.published_at
            if published_at.tzinfo is None:
                published_at = published_at.replace(tzinfo=timezone.utc)
            if published_at > now or now - published_at > MAX_EVIDENCE_AGE:
                continue
        task_matches_scope = bool(
            scoped_task_ids.intersection(item.task_ids)
        )
        if scoped_task_ids and not task_matches_scope:
            continue
        if not _matches_geographic_scope(
            item,
            locality,
            city,
            task_matches_scope=task_matches_scope,
        ):
            continue

        key = str(item.source_url).casefold().rstrip("/")
        if key in seen_sources:
            continue
        seen_sources.add(key)
        candidates.append((item, quality))

    source_priority = {
        "government": 0,
        "news": 1,
        "commercial": 2,
        "unknown": 3,
    }
    quality_priority = {"high": 0, "medium": 1, "low": 2}
    candidates.sort(key=lambda pair: (
        source_priority.get(pair[1].source_type, 3),
        quality_priority.get(pair[1].quality_level, 3),
        -pair[1].freshness_score,
        -pair[1].relevance_score,
        -pair[1].completeness_score,
    ))
    return [item for item, _ in candidates[:MAX_BRIEF_EVIDENCE]]


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", text.casefold())
        if len(token) > 2 and token not in _STOP_WORDS
    }


def _claim_is_supported(
    text: str,
    evidence_ids: list[str],
    evidence: dict[str, EvidenceItem],
) -> bool:
    cited = [
        evidence[evidence_id]
        for evidence_id in evidence_ids
        if evidence_id in evidence
    ]
    if not cited or _FORBIDDEN_TEXT.search(text):
        return False
    words = _tokens(text)
    source_words = set().union(*(
        _tokens(" ".join((item.title or "", item.snippet)))
        for item in cited
    ))
    if not words or len(words & source_words) < min(2, len(words)):
        return False
    claim_numbers = set(re.findall(r"\d+(?:[,.]\d+)*%?", text))
    source_text = " ".join(item.snippet for item in cited)
    source_numbers = set(re.findall(r"\d+(?:[,.]\d+)*%?", source_text))
    return claim_numbers.issubset(source_numbers)


def _clean_claim(
    claim: EvidenceClaim | None,
    evidence: dict[str, EvidenceItem],
    max_words: int,
) -> EvidenceClaim | None:
    if claim is None:
        return None
    text = " ".join(claim.text.split()[:max_words]).strip()
    evidence_ids = list(dict.fromkeys(
        evidence_id
        for evidence_id in claim.evidence_ids
        if evidence_id in evidence
    ))
    if not _claim_is_supported(text, evidence_ids, evidence):
        return None
    return EvidenceClaim(
        text=text,
        evidence_ids=evidence_ids,
        confidence=claim.confidence,
        limitations=[],
    )


def _positive_status(text: str, status: str) -> bool:
    lowered = text.casefold()
    negative = re.compile(
        r"\b(?:not|never|no longer|yet to be|not yet|not currently|"
        r"has not|have not|hasn't|haven't)\s+(?:been\s+)?"
    )
    for phrase in _STATUS_TERMS[status]:
        start = 0
        while True:
            index = lowered.find(phrase, start)
            if index < 0:
                break
            if not negative.search(lowered[max(0, index - 36):index]):
                return True
            start = index + len(phrase)
    return False


def _clean_development(
    development: BriefDevelopment,
    evidence: dict[str, EvidenceItem],
) -> BriefDevelopment | None:
    evidence_ids = list(dict.fromkeys(
        evidence_id
        for evidence_id in development.evidence_ids
        if evidence_id in evidence
        and "infrastructure" in evidence[evidence_id].categories
    ))
    if not evidence_ids:
        return None
    source_text = " ".join(
        " ".join((evidence[evidence_id].title or "", evidence[evidence_id].snippet))
        for evidence_id in evidence_ids
    )
    if not _claim_is_supported(development.name, evidence_ids, evidence):
        return None
    if not _positive_status(source_text, development.status):
        return None
    if not _claim_is_supported(development.benefit, evidence_ids, evidence):
        return None
    if _FORBIDDEN_TEXT.search(development.name + " " + development.benefit):
        return None
    return development.model_copy(update={"evidence_ids": evidence_ids})


def _quality_fallback(
    evidence_items: list[EvidenceItem],
) -> InvestorBrief:
    overview = None
    connectivity = []
    for item in evidence_items:
        text = re.split(r"(?<=[.!?])\s+", item.snippet.strip(), maxsplit=1)[0]
        claim = EvidenceClaim(
            text=" ".join(text.split()[:24]),
            evidence_ids=[item.evidence_id],
            confidence="low",
        )
        if "property_market" in item.categories and overview is None:
            overview = claim
        elif "connectivity" in item.categories and len(connectivity) < 4:
            connectivity.append(claim)

    used_ids = {
        evidence_id
        for claim in ([overview] if overview else []) + connectivity
        for evidence_id in claim.evidence_ids
    }
    sources = []
    for item in evidence_items:
        if item.evidence_id not in used_ids or not item.source_url:
            continue
        title = item.source_name or (urlsplit(str(item.source_url)).hostname or "Local source")
        if _FORBIDDEN_TEXT.search(title):
            continue
        sources.append(BriefSource(
            title=title[:48],
            source_url=str(item.source_url),
            evidence_id=item.evidence_id,
        ))
        if len(sources) == 5:
            break
    return InvestorBrief(
        overview=overview,
        connectivity=connectivity,
        sources=sources,
    )


def _validate_brief(
    brief: InvestorBrief,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    report: ResearchReport,
) -> InvestorBrief:
    evidence = {item.evidence_id: item for item in evidence_items}
    overview = _clean_claim(brief.overview, evidence, 70)
    connectivity = [
        claim
        for item in brief.connectivity[:4]
        if (claim := _clean_claim(item, evidence, 16)) is not None
        and all(
            "connectivity" in evidence[evidence_id].categories
            for evidence_id in claim.evidence_ids
        )
    ]
    advantages = [
        claim
        for item in brief.advantages[:3]
        if (claim := _clean_claim(item, evidence, 16)) is not None
    ]
    concerns = [
        claim
        for item in brief.concerns[:2]
        if (claim := _clean_claim(item, evidence, 16)) is not None
    ]
    developments = [
        project
        for item in brief.developments[:3]
        if (project := _clean_development(item, evidence)) is not None
    ]
    investment_view = _clean_claim(brief.investment_view, evidence, 36)
    final_takeaway = _clean_claim(brief.final_takeaway, evidence, 44)

    severe_concern = any(
        risk.severity == "high"
        and risk.evidence_ids
        and all(evidence_id in evidence for evidence_id in risk.evidence_ids)
        and _claim_is_supported(
            f"{risk.title} {risk.evidence} {risk.potential_impact}",
            risk.evidence_ids,
            evidence,
        )
        for risk in report.risks
    )
    positive_count = len(advantages) + len(connectivity)
    if severe_concern:
        verdict = "NOT RECOMMENDED"
    elif positive_count >= 2 and not concerns:
        verdict = "PROMISING LOCATION"
    elif positive_count and concerns:
        verdict = "COMPARE CAREFULLY"
    elif positive_count:
        verdict = "WORTH EXPLORING"
    else:
        verdict = None

    cited_ids = set()
    for claim in (
        [overview, investment_view, final_takeaway]
        + connectivity
        + advantages
        + concerns
    ):
        if claim:
            cited_ids.update(claim.evidence_ids)
    for development in developments:
        cited_ids.update(development.evidence_ids)

    quality_by_id = {
        item.evidence_id: item
        for item in quality_reports
    }
    source_order = sorted(
        (
            evidence[evidence_id]
            for evidence_id in cited_ids
            if evidence_id in evidence
        ),
        key=lambda item: (
            {"government": 0, "news": 1, "commercial": 2}.get(
                quality_by_id[item.evidence_id].source_type,
                3,
            ),
            -quality_by_id[item.evidence_id].freshness_score,
        ),
    )
    sources = []
    seen_urls = set()
    for item in source_order:
        url = str(item.source_url) if item.source_url else ""
        if not url or url in seen_urls:
            continue
        title = item.source_name or (urlsplit(url).hostname or "Local source")
        if _FORBIDDEN_TEXT.search(title):
            continue
        sources.append(BriefSource(
            title=title[:48],
            source_url=url,
            evidence_id=item.evidence_id,
        ))
        seen_urls.add(url)
        if len(sources) == 5:
            break

    return InvestorBrief(
        overview=overview,
        connectivity=connectivity,
        developments=developments,
        advantages=advantages,
        concerns=concerns,
        verdict=verdict,
        investment_view=investment_view,
        final_takeaway=final_takeaway,
        sources=sources,
    )


def prepare_investor_brief(
    report: ResearchReport,
    locality: str,
    city: str,
    evidence_items: list[EvidenceItem],
    quality_reports: list[EvidenceQuality],
    preferences: InvestmentPreferences | None = None,
    research_plan: ResearchPlan | None = None,
) -> InvestorBrief:
    selected_evidence = filter_investor_evidence(
        locality,
        city,
        evidence_items,
        quality_reports,
        research_plan,
    )
    if not selected_evidence:
        return InvestorBrief()

    context = [
        {
            "evidence_id": item.evidence_id,
            "categories": item.categories,
            "title": item.title,
            "publisher": item.source_name,
            "published_at": (
                item.published_at.isoformat()
                if item.published_at is not None
                else None
            ),
            "text": item.snippet[:500],
        }
        for item in selected_evidence
    ]
    profile = (
        preferences.model_dump(mode="json")
        if preferences is not None
        else {}
    )
    system_prompt = """
You are an experienced Indian real-estate analyst preparing a short locality
brief for an ordinary investor. Use only the supplied, locality-matched,
source-linked evidence. Do not invent facilities, distances, travel times,
project status, completion dates, prices, appreciation, yields, or returns.

Write an overview of about 50-70 words. Give at most four short connectivity
points, three advantages, two genuine concerns, and three infrastructure
projects. Every statement must cite the exact supporting evidence_ids.
Infrastructure status must match the source text; omit unclear or conflicting
projects instead of calling them verified. State a practical benefit only
when the evidence describes it. Do not produce a verdict unless the evidence
supports one. Do not include source scores, internal states, error messages,
or missing-data language. Leave sources empty; they are attached separately.
"""
    user_prompt = (
        f"Locality: {locality}\nCity: {city}\n"
        f"Investment profile: {profile}\n"
        "Evidence:\n"
        f"{json.dumps(context, ensure_ascii=False, separators=(',', ':'))}"
    )
    try:
        result = brief_llm.invoke([
            ("system", system_prompt),
            ("human", user_prompt),
        ])
        if isinstance(result, dict):
            result = InvestorBrief.model_validate(result)
        if not isinstance(result, InvestorBrief):
            raise TypeError("Structured investor brief returned an invalid result.")
    except Exception:
        logger.exception("Investor brief synthesis failed; using supported source extracts.")
        result = _quality_fallback(selected_evidence)

    validated = _validate_brief(
        result,
        selected_evidence,
        quality_reports,
        report,
    )
    if not any((
        validated.overview,
        validated.connectivity,
        validated.developments,
        validated.advantages,
        validated.concerns,
        validated.investment_view,
        validated.final_takeaway,
    )):
        fallback = _validate_brief(
            _quality_fallback(selected_evidence),
            selected_evidence,
            quality_reports,
            report,
        )
        return fallback
    return validated
