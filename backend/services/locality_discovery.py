import json
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from typing import Any

from backend.config.llm import llm
from backend.schemas.locality import (
    LocalityCandidate,
    LocalityDiscoveryResult,
)
from backend.schemas.preferences import InvestmentPreferences
from backend.tools.research_tools import (
    console_safe_text,
    run_tavily_search,
)


structured_llm = llm.with_structured_output(
    LocalityDiscoveryResult,
    method="json_schema",
)

LOCALITY_ALIASES = {
    "patel nagar west": {"west patel nagar"},
    "dwarka sector 23b": {
        "sector 23b dwarka",
        "sector 23b in dwarka",
    },
    "dwarka sector 15": {
        "sector 15 dwarka",
        "sector 15 in dwarka",
    },
    "dwarka mor": {"dwarka more"},
}

GENERIC_LOCALITY_NAMES = {
    "delhi",
    "new delhi",
    "delhi ncr",
    "delhi ncr overall",
    "national capital region",
    "no specific locality identified",
    "unknown",
    "none",
    "all major residential localities",
}

RESIDENTIAL_TERMS = (
    "apartment",
    "apartments",
    "flat",
    "flats",
    "bhk",
    "residential",
    "housing",
    "house for sale",
    "property for sale",
    "property listing",
    "sale listing",
    "homes for sale",
)

COMPANY_PROFILE_TERMS = (
    "about us",
    "company profile",
    "corporate profile",
    "company overview",
    "our company",
    "leadership team",
    "headquartered",
)

DELHI_AREA_CITIES = (
    "ghaziabad",
    "gurugram",
    "gurgaon",
    "noida",
    "greater noida",
    "faridabad",
    "sanand",
    "ludhiana",
)

MAX_EXTRACTION_BATCH_SOURCES = 4
MAX_SOURCE_CONTENT_CHARS = 700
MAX_SOURCE_TITLE_CHARS = 250
MAX_EXTRACTION_PROMPT_BYTES = 4_500
MAX_EXTRACTION_SPLIT_DEPTH = 3
SINGLE_SOURCE_CONTENT_FALLBACK_CHARS = 250


def normalize_text(text: str) -> str:
    text = str(text).lower().replace("\u202f", " ").replace("\xa0", " ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_locality_name(locality: str) -> str:
    return normalize_text(locality)


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_text = normalize_text(text)
    normalized_phrase = normalize_text(phrase)
    return bool(normalized_phrase) and (
        f" {normalized_phrase} " in f" {normalized_text} "
    )


def _contains_any_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    return any(_contains_phrase(text, phrase) for phrase in phrases)


def _locality_variants(locality: str) -> set[str]:
    normalized = normalize_locality_name(locality)
    variants = {normalized}
    for canonical, aliases in LOCALITY_ALIASES.items():
        if normalized == canonical or normalized in aliases:
            variants.add(canonical)
            variants.update(aliases)
    return {variant for variant in variants if variant}


def _city_variants(city: str) -> set[str]:
    normalized = normalize_text(city)
    if normalized in {
        "delhi",
        "new delhi",
        "delhi india",
        "new delhi india",
        "nct of delhi",
        "national capital territory of delhi",
    }:
        return {
            "delhi",
            "new delhi",
            "nct of delhi",
            "national capital territory of delhi",
        }
    return {normalized, f"{normalized} india"}


def _mentions_city(text: str, city: str) -> bool:
    normalized_city = normalize_text(city)
    if normalized_city in {
        "delhi",
        "new delhi",
        "delhi india",
        "new delhi india",
        "nct of delhi",
        "national capital territory of delhi",
    }:
        normalized_text = normalize_text(text)
        if "delhi ncr" in normalized_text:
            normalized_text = normalized_text.replace("delhi ncr", "")
        return any(
            _contains_phrase(normalized_text, variant)
            for variant in _city_variants(city)
        )
    return any(
        _contains_phrase(text, variant)
        for variant in _city_variants(city)
    )


def _contains_other_city(text: str, city: str) -> bool:
    if normalize_text(city) in {
        "delhi",
        "new delhi",
        "delhi india",
        "new delhi india",
        "nct of delhi",
        "national capital territory of delhi",
    }:
        return _contains_any_phrase(text, DELHI_AREA_CITIES)
    return False


def _has_residential_information(text: str) -> bool:
    return _contains_any_phrase(text, RESIDENTIAL_TERMS)


def _split_segments(text: str) -> list[str]:
    return [
        segment.strip()
        for segment in re.split(
            r"(?:\r?\n)+|(?<=[.!?])\s+|[;|]+",
            text,
        )
        if segment.strip()
    ]


def normalize_url(url: str) -> str:
    try:
        parts = urlsplit(str(url).strip())
        if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
            return ""

        query = urlencode(
            sorted(
                (key, value)
                for key, value in parse_qsl(
                    parts.query,
                    keep_blank_values=True,
                )
                if not key.lower().startswith("utm_")
                and key.lower() not in {"fbclid", "gclid"}
            )
        )
        return urlunsplit((
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/") or "/",
            query,
            "",
        ))
    except (TypeError, ValueError):
        return ""


def build_locality_search_queries(
    preferences: InvestmentPreferences,
    city: str,
) -> list[tuple[str, str, str]]:
    budget = f"INR {preferences.budget_inr:,}"
    property_type = preferences.property_type.replace("_", " ")
    geography = (
        f"inside {city}, India; exclude nearby cities and "
        "do not use generic Delhi NCR results"
        if normalize_text(city) in {"delhi", "new delhi"}
        else f"inside {city}, India; exclude nearby cities"
    )
    property_phrase = (
        "residential apartments"
        if preferences.property_type == "apartment"
        else f"residential {property_type} properties"
    )
    affordable_property_phrase = (
        "1 BHK or 2 BHK apartments"
        if preferences.property_type == "apartment"
        else f"{property_type} properties"
    )

    if preferences.property_type == "apartment":
        listing_queries = [
            (
                "one_bhk_listings",
                f"1 BHK apartments for sale in {city}, India. "
                f"Find current listings with exact locality and asking price. "
                f"Geography: {geography}.",
                "general",
            ),
            (
                "two_bhk_listings",
                f"2 BHK apartments for sale in {city}, India. "
                f"Find current listings with exact locality and asking price. "
                f"Geography: {geography}.",
                "general",
            ),
        ]
    else:
        listing_queries = [
            (
                "property_listings",
                f"Residential {property_type} properties for sale in "
                f"{city}, India, with exact locality and asking price. "
                f"Geography: {geography}.",
                "general",
            ),
        ]

    return listing_queries + [
        (
            "locality_listings",
            f"Locality-specific {property_phrase} sale listings in "
            f"{city}, India. Identify the exact neighbourhood for each "
            f"listing and include the property type and asking price. "
            f"Buyer budget: {budget}. Geography: {geography}.",
            "general",
        ),
        (
            "price_trends",
            f"Locality-wise {property_phrase} prices and price trends "
            f"in {city}, India. Require specific locality names and "
            f"property information; exclude generic India or Delhi NCR "
            f"market summaries. Geography: {geography}.",
            "finance",
        ),
        (
            "affordable_localities",
            f"Residential localities in {city}, India with "
            f"{affordable_property_phrase} listed near or below {budget}. "
            f"Require locality-"
            f"specific listing evidence and exact asking prices. "
            f"Geography: {geography}.",
            "general",
        ),
    ]


def build_locality_search_query(
    preferences: InvestmentPreferences,
    city: str,
) -> str:
    """Keep the former single-query helper available to existing callers."""
    return build_locality_search_queries(preferences, city)[0][1]


def build_candidate_listing_query(
    candidate: LocalityCandidate,
    preferences: InvestmentPreferences,
) -> str:
    property_type = preferences.property_type.replace("_", " ")
    property_description = (
        "1 BHK and 2 BHK apartment"
        if preferences.property_type == "apartment"
        else f"residential {property_type} property"
    )
    return (
        f"{property_description} sale listings in "
        f"{candidate.locality_name}, {candidate.city}, India. "
        f"Return only listings explicitly located in this locality, "
        f"with the exact property asking price and source URL. "
        f"Buyer budget: INR {preferences.budget_inr:,}. "
        "Do not include nearby cities or general company profiles."
    )


def _as_result_data(search_results: Any) -> Any:
    if isinstance(search_results, str):
        if not search_results.strip():
            return {}
        try:
            return json.loads(search_results)
        except json.JSONDecodeError as error:
            print(f"[Warning] Invalid Tavily JSON response: {error}")
            return {}
    return search_results


def _merge_text(existing: str, incoming: str) -> str:
    values = [value.strip() for value in (existing, incoming) if value.strip()]
    return "\n".join(dict.fromkeys(values))


def extract_retrieved_sources(
    search_results: Any,
) -> dict[str, dict[str, str]]:
    data = _as_result_data(search_results)
    if isinstance(data, dict):
        if data.get("error"):
            print(
                "[Warning] Tavily returned an error:",
                console_safe_text(data["error"]),
            )
            return {}
        results = data.get("results", [])
    elif isinstance(data, list):
        results = data
    else:
        return {}

    if not isinstance(results, list):
        return {}

    sources: dict[str, dict[str, str]] = {}
    for item in results:
        if not isinstance(item, dict):
            continue

        raw_url = item.get("url")
        key = normalize_url(raw_url) if isinstance(raw_url, str) else ""
        if not key:
            continue

        source = {
            "url": raw_url.strip(),
            "title": item.get("title", "")
            if isinstance(item.get("title"), str) else "",
            "content": item.get("content", "")
            if isinstance(item.get("content"), str) else "",
            "raw_content": item.get("raw_content", "")
            if isinstance(item.get("raw_content"), str) else "",
        }
        if key in sources:
            for field in ("title", "content", "raw_content"):
                sources[key][field] = _merge_text(
                    sources[key][field],
                    source[field],
                )
        else:
            sources[key] = source

    return sources


def extract_retrieved_urls(search_results: Any) -> set[str]:
    return set(extract_retrieved_sources(search_results))


def _source_title(source: dict[str, Any] | str) -> str:
    return source.get("title", "") if isinstance(source, dict) else ""


def _source_segments(source: dict[str, Any] | str) -> list[str]:
    if isinstance(source, str):
        title, content, raw_content = "", source, ""
    else:
        title = str(source.get("title", ""))
        content = str(source.get("content", ""))
        raw_content = str(source.get("raw_content", ""))
    return (
        _split_segments(title)
        + _split_segments(content)
        + _split_segments(raw_content)
    )


def _source_text(source: dict[str, Any] | str) -> str:
    if isinstance(source, str):
        return source
    return " ".join(
        str(source.get(field, ""))
        for field in ("title", "content", "raw_content")
    )


def source_mentions_locality(source_text: str, locality: str) -> bool:
    return any(
        _contains_phrase(source_text, variant)
        for variant in _locality_variants(locality)
    )


def is_valid_locality_city(
    locality: str,
    requested_city: str,
    candidate_city: str,
) -> bool:
    if normalize_locality_name(locality) in GENERIC_LOCALITY_NAMES:
        return False
    if not any(
        normalize_text(candidate_city) == variant
        for variant in _city_variants(requested_city)
    ):
        return False
    if (
        normalize_text(requested_city) in {"delhi", "new delhi"}
        and "dwarka expressway" in normalize_locality_name(locality)
    ):
        return False
    return True


def is_relevant_source(
    source: dict[str, Any] | str,
    city: str,
) -> bool:
    title = _source_title(source)
    source_text = _source_text(source)
    normalized_all = normalize_text(source_text)
    url = source.get("url", "") if isinstance(source, dict) else ""
    normalized_url = normalize_text(url)

    has_specific_listing_detail = _contains_any_phrase(
        source_text,
        (
            "bhk",
            "for sale",
            "asking price",
            "listed at",
            "listing price",
            "inr",
            "lakh",
            "crore",
        ),
    )
    is_company_profile = (
        _contains_any_phrase(source_text, COMPANY_PROFILE_TERMS)
        or "/about" in urlsplit(str(url)).path.lower()
        or "company profile" in normalized_url
    )
    if is_company_profile and not has_specific_listing_detail:
        return False

    if len(normalized_all) < 20:
        return False

    title_mentions_city = _mentions_city(title, city)
    for segment in _source_segments(source):
        context = f"{title} {segment}"
        city_matches = (
            _mentions_city(segment, city)
            or title_mentions_city
        )
        if (
            city_matches
            and _has_residential_information(context)
            and not _contains_other_city(segment, city)
        ):
            return True
    return False


def _source_supports_locality(
    source: dict[str, Any] | str,
    locality: str,
    city: str,
) -> bool:
    title = _source_title(source)
    title_has_city = _mentions_city(title, city)

    if not is_relevant_source(source, city):
        return False

    for segment in _source_segments(source):
        if not source_mentions_locality(segment, locality):
            continue
        if _contains_other_city(segment, city):
            continue
        if not (_mentions_city(segment, city) or title_has_city):
            continue

        title_supports_candidate = (
            source_mentions_locality(title, locality)
            and _has_residential_information(title)
        )
        if not (
            _has_residential_information(segment)
            or title_supports_candidate
        ):
            continue
        if (
            normalize_text(city) in {"delhi", "new delhi"}
            and "dwarka expressway" in normalize_text(
                f"{title} {segment}"
            )
        ):
            continue
        return True
    return False


def validate_candidates(
    candidates: list[LocalityCandidate],
    city: str,
    retrieved_sources: dict[str, dict[str, Any] | str],
) -> list[LocalityCandidate]:
    valid_candidates = []
    seen: set[str] = set()

    for candidate in candidates:
        name = candidate.locality_name.strip()
        key = normalize_locality_name(name)
        if not is_valid_locality_city(name, city, candidate.city):
            print(f"[Rejected] Invalid locality or city: {name} | {candidate.city}")
            continue
        if key in seen:
            print(f"[Rejected] Duplicate locality: {name}")
            continue

        valid_urls = []
        seen_urls = set()
        for url in candidate.evidence_urls:
            if not isinstance(url, str):
                continue
            normalized_url = normalize_url(url)
            source = retrieved_sources.get(normalized_url)
            if source is None or not _source_supports_locality(
                source,
                name,
                city,
            ):
                print(
                    f"[Rejected] Source does not support "
                    f"{name}: {url}"
                )
                continue

            source_url = (
                source.get("url", url)
                if isinstance(source, dict)
                else url
            )
            if source_url not in seen_urls:
                valid_urls.append(source_url)
                seen_urls.add(source_url)

        if not valid_urls:
            print(f"[Rejected] No supporting sources for {name}")
            continue

        accepted = candidate.model_copy(update={
            "city": city,
            "reason": (
                "Retrieved source content explicitly connects this "
                "locality to residential property information. "
                "Affordability was not assessed."
            ),
            "evidence_urls": valid_urls,
        })
        valid_candidates.append(accepted)
        seen.add(key)
        print(f"[Accepted] {name}")

    return valid_candidates


def _add_sources(
    target: dict[str, dict[str, Any]],
    incoming: dict[str, dict[str, str]],
    category: str,
    city: str,
) -> None:
    for key, source in incoming.items():
        if not is_relevant_source(source, city):
            continue
        if key not in target:
            target[key] = {
                **source,
                "categories": [category],
            }
            continue

        existing = target[key]
        for field in ("title", "content", "raw_content"):
            existing[field] = _merge_text(
                existing.get(field, ""),
                source.get(field, ""),
            )
        if category not in existing["categories"]:
            existing["categories"].append(category)


def _search_sources(
    query: str,
    category: str,
    topic: str,
    city: str,
) -> dict[str, dict[str, Any]]:
    try:
        response = run_tavily_search(
            query,
            max_results=5,
            search_depth="advanced",
            topic=topic,
            country="india",
            include_raw_content="text",
        )
    except Exception as error:
        print(
            f"[Warning] Tavily {category} search failed:",
            console_safe_text(error),
        )
        return {}

    sources: dict[str, dict[str, Any]] = {}
    _add_sources(
        sources,
        extract_retrieved_sources(response),
        category,
        city,
    )
    return sources


def _prompt_for_extraction(
    preferences: InvestmentPreferences,
    city: str,
    sources: dict[str, dict[str, Any]],
) -> str:
    prompt_sources = []
    for source in sources.values():
        content = source.get("content") or source.get("raw_content") or ""
        prompt_sources.append({
            "url": source.get("url", ""),
            "title": source.get("title", "")[:MAX_SOURCE_TITLE_CHARS],
            "content": content[:MAX_SOURCE_CONTENT_CHARS],
        })

    return f"""
You are extracting residential locality candidates from search evidence.

Requested city: {city}
Property type: {preferences.property_type}

Return only locality names explicitly connected to residential property
information in the supplied source itself. The source must support the
requested city and locality together. Do not infer city membership from
"Delhi NCR", nearby-city references, or the user's request alone.
Never use a company's profile as property evidence. Do not invent prices,
make affordability claims, or include price claims in the reason. Extract
only candidates supported by an individual supplied source.
Copy each cited URL exactly from the source. Do not cite one source for a
locality described by another. Return an empty candidates list if evidence
is insufficient, and return no more than five candidates.

Sources:
{json.dumps(prompt_sources, ensure_ascii=False)}
"""


def _is_request_too_large(error: Exception) -> bool:
    status_code = getattr(error, "status_code", None)
    if status_code == 413:
        return True

    response = getattr(error, "response", None)
    if getattr(response, "status_code", None) == 413:
        return True

    message = str(error).lower()
    explicit_size_error = (
        "request too large",
        "request is too large",
        "token-per-minute",
        "tpm limit",
        "requested:",
    )
    return "413" in message or any(
        phrase in message for phrase in explicit_size_error
    )


def _invoke_extraction_batch(
    preferences: InvestmentPreferences,
    city: str,
    sources: dict[str, dict[str, Any]],
    split_depth: int = 0,
) -> list[LocalityCandidate]:
    prompt = _prompt_for_extraction(preferences, city, sources)
    prompt_size = len(prompt.encode("utf-8"))

    if prompt_size > MAX_EXTRACTION_PROMPT_BYTES:
        if len(sources) > 1 and split_depth < MAX_EXTRACTION_SPLIT_DEPTH:
            print(
                "[Info] Splitting locality batch before invocation "
                f"({prompt_size} prompt bytes)."
            )
            return _split_and_invoke_batch(
                preferences,
                city,
                sources,
                split_depth,
            )

        if len(sources) == 1 and split_depth < MAX_EXTRACTION_SPLIT_DEPTH:
            key, source = next(iter(sources.items()))
            compact_source = {
                **source,
                "title": source.get("title", "")[:120],
                "content": (
                    source.get("content")
                    or source.get("raw_content")
                    or ""
                )[:SINGLE_SOURCE_CONTENT_FALLBACK_CHARS],
                "raw_content": "",
            }
            compact_sources = {key: compact_source}
            compact_prompt = _prompt_for_extraction(
                preferences,
                city,
                compact_sources,
            )
            if len(compact_prompt.encode("utf-8")) <= MAX_EXTRACTION_PROMPT_BYTES:
                return _invoke_extraction_batch(
                    preferences,
                    city,
                    compact_sources,
                    MAX_EXTRACTION_SPLIT_DEPTH,
                )

        print(
            "[Warning] Locality extraction prompt exceeds the "
            f"{MAX_EXTRACTION_PROMPT_BYTES}-byte safety limit."
        )
        return []

    try:
        result = structured_llm.invoke(prompt)
        if isinstance(result, dict):
            result = LocalityDiscoveryResult.model_validate(result)
        if not isinstance(result, LocalityDiscoveryResult):
            raise TypeError(
                "Structured locality extraction returned an invalid type."
            )
        return result.candidates
    except Exception as error:
        if (
            _is_request_too_large(error)
            and len(sources) > 1
            and split_depth < MAX_EXTRACTION_SPLIT_DEPTH
        ):
            print(
                "[Warning] Groq rejected a locality batch as too large; "
                "retrying smaller batches."
            )
            return _split_and_invoke_batch(
                preferences,
                city,
                sources,
                split_depth,
            )

        print(f"[Error] Locality extraction failed for {city}: {error}")
        return []


def _split_and_invoke_batch(
    preferences: InvestmentPreferences,
    city: str,
    sources: dict[str, dict[str, Any]],
    split_depth: int,
) -> list[LocalityCandidate]:
    source_items = list(sources.items())
    midpoint = len(source_items) // 2
    if midpoint == 0:
        return []

    candidates = []
    for source_batch in (
        source_items[:midpoint],
        source_items[midpoint:],
    ):
        if not source_batch:
            continue
        candidates.extend(
            _invoke_extraction_batch(
                preferences,
                city,
                dict(source_batch),
                split_depth + 1,
            )
        )
    return candidates


def _merge_extracted_candidates(
    candidates: list[LocalityCandidate],
) -> list[LocalityCandidate]:
    merged: dict[tuple[str, str], LocalityCandidate] = {}
    for candidate in candidates:
        key = (
            normalize_text(candidate.city),
            normalize_locality_name(candidate.locality_name),
        )
        existing = merged.get(key)
        if existing is None:
            merged[key] = candidate
            continue

        merged[key] = existing.model_copy(update={
            "evidence_urls": list(dict.fromkeys(
                existing.evidence_urls + candidate.evidence_urls
            )),
        })
    return list(merged.values())


def _extract_candidates(
    preferences: InvestmentPreferences,
    city: str,
    sources: dict[str, dict[str, Any]],
) -> list[LocalityCandidate]:
    relevant_sources = [
        (key, source)
        for key, source in sources.items()
        if is_relevant_source(source, city)
    ]
    if not relevant_sources:
        return []

    deterministic = _extract_localities_from_sources(
        relevant_sources,
        city,
    )
    if deterministic:
        return deterministic

    extracted = []
    for index in range(0, len(relevant_sources), MAX_EXTRACTION_BATCH_SOURCES):
        source_batch = dict(
            relevant_sources[
                index:index + MAX_EXTRACTION_BATCH_SOURCES
            ]
        )
        extracted.extend(
            _invoke_extraction_batch(
                preferences,
                city,
                source_batch,
            )
        )

    return _merge_extracted_candidates(extracted)


def _extract_localities_from_sources(
    sources: list[tuple[str, dict[str, Any]]],
    city: str,
) -> list[LocalityCandidate]:
    candidates = []
    city_variants = sorted(_city_variants(city), key=len, reverse=True)
    city_pattern = re.compile(
        r"(?:,|\s)\s*("
        + "|".join(re.escape(variant) for variant in city_variants)
        + r")\b",
        re.IGNORECASE,
    )
    locality_anchor = re.compile(r"\b(?:in|at|near)\s+", re.IGNORECASE)
    excluded_terms = {
        "apartment",
        "apartments",
        "flat",
        "flats",
        "property",
        "properties",
        "residential",
        "listing",
        "listings",
        "sale",
        "for",
    }

    for _, source in sources:
        source_url = source.get("url")
        if not isinstance(source_url, str):
            continue

        title_has_city = _mentions_city(_source_title(source), city)
        for segment in _source_segments(source):
            if (
                not _has_residential_information(
                    f"{_source_title(source)} {segment}"
                )
                or not _mentions_city(segment, city)
                or _contains_other_city(segment, city)
            ):
                continue

            city_match = city_pattern.search(segment)
            if city_match is None:
                continue
            prefix = segment[:city_match.start()].rstrip(" ,")
            anchors = list(locality_anchor.finditer(prefix))
            if not anchors:
                continue

            locality = prefix[anchors[-1].end():].strip(" ,")
            locality = re.sub(
                r"^(?:(?:the\s+)?locality\s+(?:of\s+|[:\-]\s*)"
                r"|neighborhood\s+(?:of\s+|[:\-]\s*))",
                "",
                locality,
                flags=re.IGNORECASE,
            ).strip()
            normalized = normalize_locality_name(locality)
            words = normalized.replace(",", " ").split()
            if (
                not normalized
                or len(words) > 6
                or excluded_terms.intersection(words)
                or not (title_has_city or _mentions_city(segment, city))
            ):
                continue

            for canonical, aliases in LOCALITY_ALIASES.items():
                if normalized in {
                    normalize_locality_name(canonical),
                    *(normalize_locality_name(alias) for alias in aliases),
                }:
                    locality = canonical.title()
                    break

            candidates.append(LocalityCandidate(
                locality_name=locality,
                city=city,
                reason=(
                    "Locality name extracted from retrieved residential "
                    "property evidence; affordability was not assessed."
                ),
                evidence_urls=[source_url],
            ))

    return _merge_extracted_candidates(candidates)


def discover_localities(
    preferences: InvestmentPreferences,
) -> LocalityDiscoveryResult:
    print("\n[Service] Discovering residential localities...")
    all_candidates: list[LocalityCandidate] = []

    for city in preferences.preferred_cities:
        print(f"\n[Search] Researching localities in {city}...")
        sources: dict[str, dict[str, Any]] = {}

        for category, query, topic in build_locality_search_queries(
            preferences,
            city,
        ):
            query_sources = _search_sources(
                query,
                category,
                topic,
                city,
            )
            _add_sources(
                sources,
                query_sources,
                category,
                city,
            )

        if not sources:
            print(f"[Warning] No relevant residential sources for {city}")
            continue

        raw_candidates = _extract_candidates(
            preferences,
            city,
            sources,
        )
        if not raw_candidates:
            print(f"[Info] No locality candidates supported for {city}")
            continue

        candidates = validate_candidates(
            raw_candidates,
            city,
            sources,
        )

        for candidate in candidates:
            listing_sources = _search_sources(
                build_candidate_listing_query(candidate, preferences),
                "candidate_listing",
                "general",
                city,
            )
            _add_sources(
                sources,
                listing_sources,
                "candidate_listing",
                city,
            )

            evidence_urls = list(candidate.evidence_urls)
            for key, source in listing_sources.items():
                if _source_supports_locality(
                    source,
                    candidate.locality_name,
                    city,
                ):
                    evidence_urls.append(source["url"])

            enriched = candidate.model_copy(update={
                "evidence_urls": list(dict.fromkeys(evidence_urls)),
            })
            all_candidates.extend(
                validate_candidates(
                    [enriched],
                    city,
                    sources,
                )
            )

    unique_candidates: dict[tuple[str, str], LocalityCandidate] = {}
    for candidate in all_candidates:
        key = (
            normalize_text(candidate.city),
            normalize_locality_name(candidate.locality_name),
        )
        if key not in unique_candidates:
            unique_candidates[key] = candidate
        else:
            existing = unique_candidates[key]
            existing.evidence_urls = list(dict.fromkeys(
                existing.evidence_urls + candidate.evidence_urls
            ))

    final_candidates = list(unique_candidates.values())
    print(f"\n[Completed] Total valid localities: {len(final_candidates)}")
    return LocalityDiscoveryResult(
        city=", ".join(preferences.preferred_cities),
        candidates=final_candidates,
    )


def verify_requested_localities(
    preferences: InvestmentPreferences,
) -> tuple[list[LocalityCandidate], list[str]]:
    """Verify each requested locality against residential sources in its city."""
    verified_candidates: list[LocalityCandidate] = []
    unverified_localities: list[str] = []

    for locality in preferences.preferred_localities:
        matched_cities = 0

        for city in preferences.preferred_cities:
            candidate = LocalityCandidate(
                locality_name=locality,
                city=city,
                reason="Locality supplied by the user.",
                evidence_urls=[],
            )
            sources = _search_sources(
                build_candidate_listing_query(candidate, preferences),
                "requested_locality",
                "general",
                city,
            )
            candidate.evidence_urls = [
                source["url"]
                for source in sources.values()
                if isinstance(source.get("url"), str)
            ]
            accepted = validate_candidates(
                [candidate],
                city,
                sources,
            )
            if accepted:
                verified_candidates.extend(accepted)
                matched_cities += 1

        if not matched_cities:
            unverified_localities.append(locality)

    return _merge_extracted_candidates(verified_candidates), unverified_localities
