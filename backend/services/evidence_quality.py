
from datetime import datetime, timezone
from urllib.parse import urlsplit

from backend.schemas.research import EvidenceItem
from backend.schemas.evidence_quality import EvidenceQuality


def classify_source(url: str | None) -> str:

    if not url:
        return "unknown"

    hostname = (urlsplit(url).hostname or "").lower()

    # Basic Indian government domain classification
    if (
        hostname.endswith(".gov.in")
        or hostname.endswith(".nic.in")
        or hostname == "gov.in"
        or hostname == "nic.in"
    ):
        return "government"

    # Illustrative domain classification only
    news_domains = {
        "reuters.com",
        "thehindu.com",
        "indianexpress.com",
        "hindustantimes.com"
    }

    if any(
        hostname == domain
        or hostname.endswith("." + domain)
        for domain in news_domains
    ):
        return "news"

    return "commercial"


def evaluate_evidence(
    evidence: EvidenceItem
) -> EvidenceQuality:

    warnings = []

    url = (
        str(evidence.source_url)
        if evidence.source_url
        else None
    )

    source_type = classify_source(url)

    # 1. Source metadata score
    source_scores = {
        "government": 40,
        "news": 30,
        "commercial": 20,
        "unknown": 0
    }

    source_score = source_scores[source_type]

    if not url:
        warnings.append("Source URL unavailable")

    # 2. Freshness score
    freshness_score = 0

    if evidence.published_at is not None:

        published = evidence.published_at

        if published.tzinfo is None:
            published = published.replace(
                tzinfo=timezone.utc
            )

        age_days = (
            datetime.now(timezone.utc) - published
        ).days

        if age_days < 0:
            warnings.append("Publication date is in the future")

        elif age_days <= 180:
            freshness_score = 25

        elif age_days <= 365:
            freshness_score = 18

        else:
            freshness_score = 10

    else:
        warnings.append("Publication date unavailable")

    # 3. Content completeness score
    word_count = len(evidence.snippet.split())

    if word_count >= 100:
        completeness_score = 25

    elif word_count >= 40:
        completeness_score = 18

    elif word_count >= 15:
        completeness_score = 10

    else:
        completeness_score = 0
        warnings.append("Insufficient content")

    if evidence.relevance_score is None:
        relevance_score = 0
        warnings.append("Search relevance score unavailable")
    else:
        relevance_score = round(
            min(1.0, max(0.0, evidence.relevance_score)) * 10
        )

    total_score = (
        source_score
        + freshness_score
        + relevance_score
        + completeness_score
    )

    if total_score >= 75:
        quality_level = "high"

    elif total_score >= 45:
        quality_level = "medium"

    else:
        quality_level = "low"

    return EvidenceQuality(
        evidence_id=evidence.evidence_id,
        source_type=source_type,
        source_score=source_score,
        freshness_score=freshness_score,
        relevance_score=relevance_score,
        completeness_score=completeness_score,
        total_score=total_score,
        quality_level=quality_level,
        warnings=warnings
    )
