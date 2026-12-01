
import json
import hashlib

from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from backend.schemas.research import (
    ResearchResult,
    EvidenceItem
)


def normalize_url(url: str | None):

    if not isinstance(url, str) or not url:
        return None

    try:
        parts = urlsplit(url.strip())

        if parts.scheme not in ("http", "https"):
            return None

        if not parts.netloc:
            return None

        # Remove fragment and trailing slash
        path = parts.path.rstrip("/")

        normalized = urlunsplit((
            parts.scheme.lower(),
            parts.netloc.lower(),
            path,
            parts.query,
            ""
        ))

        return normalized

    except ValueError:
        return None


def create_evidence_id(value: str):

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()[:16]


def aggregate_research(
    research_results: list[ResearchResult]
) -> list[EvidenceItem]:

    evidence_map = {}

    retrieved_at = datetime.now(timezone.utc)

    for research in research_results:

        if research.status != "success":
            continue

        try:
            payload = json.loads(
                research.result or ""
            )

        except (json.JSONDecodeError, TypeError):
            print(
                f"Skipping invalid JSON: {research.task_id}"
            )
            continue

        # Tavily commonly returns a dictionary
        # containing a "results" list.
        if isinstance(payload, dict):
            search_results = payload.get("results", [])
            if not isinstance(search_results, list):
                search_results = []
        elif isinstance(payload, list):
            search_results = payload
        else:
            continue

        for item in search_results:

            if not isinstance(item, dict):
                continue

            title = item.get("title")
            snippet = (
                item.get("content")
                or item.get("snippet")
                or ""
            ).strip()
            if not isinstance(snippet, str):
                continue

            source_url = normalize_url(
                item.get("url")
            )

            if not snippet:
                continue

            # URL is preferred for deduplication.
            # Without a URL, use a content fingerprint.
            if source_url:
                dedup_key = source_url
            else:
                dedup_key = create_evidence_id(
                    snippet.lower()
                )

            if dedup_key in evidence_map:

                existing = evidence_map[dedup_key]

                if research.task_id not in existing.task_ids:
                    existing.task_ids.append(
                        research.task_id
                    )

                if research.category not in existing.categories:
                    existing.categories.append(
                        research.category
                    )

                continue

            hostname = (
                urlsplit(source_url).hostname
                if source_url
                else None
            )
            source_name = item.get("source_name")
            if not isinstance(source_name, str) or not source_name.strip():
                source_name = hostname

            published_at = None
            published_value = (
                item.get("published_date")
                or item.get("published_at")
                or item.get("publishedAt")
            )
            if isinstance(published_value, str):
                try:
                    published_at = datetime.fromisoformat(
                        published_value.replace("Z", "+00:00")
                    )
                    if published_at.tzinfo is None:
                        published_at = published_at.replace(
                            tzinfo=timezone.utc
                        )
                except ValueError:
                    published_at = None

            evidence = EvidenceItem(
                evidence_id=create_evidence_id(
                    dedup_key
                ),
                task_ids=[research.task_id],
                categories=[research.category],
                title=title if isinstance(title, str) else None,
                source_url=source_url,
                source_name=source_name,
                snippet=snippet,
                relevance_score=(
                    item.get("score")
                    if isinstance(item.get("score"), (int, float))
                    else None
                ),
                retrieved_at=retrieved_at,
                published_at=published_at,
            )

            evidence_map[dedup_key] = evidence

    return list(evidence_map.values())
