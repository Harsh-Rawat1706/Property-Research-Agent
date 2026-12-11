
import json
import re
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from backend.config.llm import llm

from backend.schemas.preferences import InvestmentPreferences
from backend.schemas.locality import LocalityCandidate

from backend.schemas.price_validation import (
    PriceEvidence,
    LocalityPriceValidation,
    PriceValidationReport
)

from backend.tools.research_tools import (
    console_safe_text,
    run_tavily_search,
)


LOCALITY_ALIASES = {
    "dwarka sector 23b": {
        "sector 23b dwarka",
        "sector 23b in dwarka",
    },
    "sector 23b dwarka": {
        "dwarka sector 23b",
        "sector 23b in dwarka",
    },
    "sector 23b in dwarka": {
        "dwarka sector 23b",
        "sector 23b dwarka",
    },
    "dwarka sector 15": {
        "sector 15 dwarka",
        "sector 15 in dwarka",
    },
    "sector 15 dwarka": {
        "dwarka sector 15",
        "sector 15 in dwarka",
    },
    "sector 15 in dwarka": {
        "dwarka sector 15",
        "sector 15 dwarka",
    },
    "patel nagar west": {"west patel nagar"},
    "west patel nagar": {"patel nagar west"},
    "dwarka mor": {"dwarka more"},
    "dwarka more": {"dwarka mor"},
}


# --------------------------------------------------
# 1. Structured extraction schema
# --------------------------------------------------

class PriceExtractionResult(BaseModel):

    evidence: list[PriceEvidence] = Field(
        default_factory=list
    )


structured_llm = llm.with_structured_output(
    PriceExtractionResult,
    method="json_schema"
)


# --------------------------------------------------
# 2. Normalize locality names
# --------------------------------------------------

def normalize_locality_name(locality: str) -> str:
    """
    Remove parenthetical descriptions and normalize
    locality names.

    Example:
    Dwarka Mor (including Sectors 8,15,16 and Palam)
    becomes:
    dwarka mor
    """

    locality = re.sub(
        r"\([^)]*\)",
        "",
        locality
    )

    locality = locality.lower().strip()

    locality = re.sub(
        r"[^a-z0-9\s]",
        " ",
        locality
    )

    locality = re.sub(
        r"\s+",
        " ",
        locality
    )

    return locality.strip()


# --------------------------------------------------
# 3. Normalize text for source matching
# --------------------------------------------------

def normalize_text(text: str) -> str:

    text = text.lower()

    text = re.sub(
        r"[^a-z0-9\s]",
        " ",
        text
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# --------------------------------------------------
# 4. Build targeted price search query
# --------------------------------------------------

def build_price_search_query(
    locality: str,
    city: str,
    preferences: InvestmentPreferences
) -> str:

    locality = normalize_locality_name(locality)

    budget_lakh = preferences.budget_inr / 100000
    property_type = preferences.property_type
    property_terms = {
        "apartment": "apartment or flat",
        "independent_house": "independent house, villa, or bungalow",
        "plot": "residential plot or land parcel",
        "commercial": "commercial property such as office, shop, or showroom",
    }
    detail_requirements = (
        "BHK configuration and built-up area in square feet"
        if property_type == "apartment"
        else "property area in the source's stated land or floor-area units"
    )

    return f"""
    Find actual {property_terms[property_type]} sale listings in
    {locality}, {city}, India.

    Buyer requirements:

    - Property type: {property_type}
    - Maximum purchase budget: INR {budget_lakh:.1f} lakh

    Search specifically for:

    1. Individual sale listings of the requested property type only.
    2. Explicit total asking price in INR.
    3. {detail_requirements}.
    4. Exact locality and city.
    5. Listing publication or update date.
    6. Direct property listing URLs.

    Prioritize actual property listings over:

    - Other property types.
    - Generic property price trends.
    - Rental listings.
    - City-wide market reports.

    Geographic restrictions:

    - Only return properties physically located in {city}.
    - Do not treat Gurgaon listings as Delhi listings.
    - Do not treat Noida listings as Delhi listings.
    - Do not include nearby cities.

    Do not invent prices.
    Do not assume property sizes.
    """


# --------------------------------------------------
# 5. Extract Tavily search results
# --------------------------------------------------

def extract_tavily_results(
    search_results: str
) -> list[dict]:

    try:

        data = json.loads(search_results)

        if isinstance(data, dict):

            if data.get("error"):
                print(
                    f"[Warning] Tavily price search error: "
                    f"{console_safe_text(data['error'])}"
                )
                return []

            results = data.get("results", [])

            return [
                item
                for item in results
                if isinstance(item, dict)
            ] if isinstance(results, list) else []

        if isinstance(data, list):

            return [
                item
                for item in data
                if isinstance(item, dict)
            ]

        return []

    except (json.JSONDecodeError, TypeError) as e:

        print(
            f"[Warning] Could not parse Tavily results: {e}"
        )

        return []


# --------------------------------------------------
# 6. Debug raw search results
# --------------------------------------------------

def print_search_results(
    search_results: list[dict]
) -> None:

    print("\n[DEBUG] Raw price search results:")

    for index, item in enumerate(search_results, start=1):

        if not isinstance(item, dict):
            continue

        print(f"\n--- Result {index} ---")

        print("Title:", console_safe_text(item.get("title")))
        print("URL:", console_safe_text(item.get("url")))
        print("Content:", console_safe_text(item.get("content")))


# --------------------------------------------------
# 7. Check geographic mismatch
# --------------------------------------------------

def source_matches_city(
    source_text: str,
    city: str
) -> bool:

    text = normalize_text(source_text)
    city = normalize_text(city)

    if city in {"delhi", "new delhi"}:

        if "delhi ncr" in text:
            return False

        if not any(
            re.search(
                rf"\b{normalize_text(city_name)}\b",
                text,
            )
            for city_name in ("delhi", "new delhi")
        ):
            return False

        out_of_city_phrases = (
            "ghaziabad",
            "gurugram",
            "gurgaon",
            "noida",
            "greater noida",
            "faridabad",
            "sanand",
            "ludhiana",
        )

        for phrase in out_of_city_phrases:
            if normalize_text(phrase) in text:
                return False

        return True

    return bool(city) and city in text


# --------------------------------------------------
# 8. Check whether locality exists in source
# --------------------------------------------------

def source_mentions_locality(source_text: str, locality: str) -> bool:
    normalized_source = normalize_text(source_text)
    normalized_locality = normalize_locality_name(locality)

    if not normalized_locality:
        return False

    variants = {normalized_locality}
    for canonical, aliases in LOCALITY_ALIASES.items():
        if normalized_locality == canonical or normalized_locality in aliases:
            variants.add(canonical)
            variants.update(aliases)

    if normalized_locality == "dwarka":
        if re.search(
            r"\bdwarka\s+(?:mor|more|sector\s+\d+[a-z0-9]*|"
            r"expressway|extension)\b",
            normalized_source,
        ):
            return False

    for variant in variants:
        if re.search(
            rf"(?<!\w){re.escape(variant)}(?!\w)",
            normalized_source,
        ):
            return True

    return False


def _price_source_segments(source_content: str) -> list[str]:
    source_content = re.sub(
        r"<br\s*/?>",
        "\n",
        source_content,
        flags=re.IGNORECASE,
    )
    initial_blocks = re.split(
        r"(?:\r?\n)+|(?<=[!?])\s+|(?<=[.!?])\s+(?=[A-Z₹])|[;|•]+",
        source_content,
    )
    listing_blocks = []
    for block in initial_blocks:
        block = block.strip()
        if not block:
            continue
        listing_starts = list(re.finditer(
            r"(?<!^)\b\d{1,2}\s*[- ]?\s*BHK\b",
            block,
            re.IGNORECASE,
        ))
        if not listing_starts:
            listing_blocks.append(block)
            continue

        start = 0
        for match in listing_starts:
            if match.start() > start:
                listing_blocks.append(block[start:match.start()].strip())
            start = match.start()
        listing_blocks.append(block[start:].strip())

    return [block for block in listing_blocks if block]


def _has_listing_context(text: str) -> bool:
    normalized = normalize_text(text)
    listing_terms = (
        "for sale",
        "sale listing",
        "property listing",
        "apartment listing",
        "asking price",
        "listed at",
        "listing price",
    )
    return any(
        f" {normalize_text(term)} " in f" {normalized} "
        for term in listing_terms
    )


def _parse_explicit_price_inr(price_text: str) -> int | None:
    match = _PRICE_PATTERN.search(price_text)
    if match is None:
        return None

    currency, number_text, unit = match.groups()
    has_currency = bool(currency)
    if (
        not unit
        and not has_currency
        and "," not in number_text
    ):
        return None

    suffix = price_text[match.end():match.end() + 24]
    if _is_price_per_sqft(price_text, match.start(), match.end()):
        return None
    if re.match(r"\s*(?:sq\.?\s*ft|sqft|square\s+feet)\b", suffix, re.I):
        return None

    multipliers = {
        "crore": 10_000_000,
        "crores": 10_000_000,
        "cr": 10_000_000,
        "lakh": 100_000,
        "lakhs": 100_000,
        "lac": 100_000,
        "lacs": 100_000,
        "l": 100_000,
        "k": 1_000,
    }
    return round(
        float(number_text.replace(",", ""))
        * multipliers.get((unit or "").lower(), 1)
    )


_PRICE_PATTERN = re.compile(
    r"(?<![\w.])((?:₹|INR\b|Rs\.?\s*)?)\s*"
    r"(\d[\d,]*(?:\.\d+)?)\s*"
    r"(crores?|cr\b|lakhs?|lacs?|lac\b|l\b|k\b)?",
    re.IGNORECASE,
)


def _is_price_per_sqft(
    text: str,
    start: int,
    end: int,
) -> bool:
    nearby = text[max(0, start - 24):min(len(text), end + 36)]
    return bool(re.search(
        r"(?:per\s*(?:sq\.?\s*ft|sqft|square\s+feet|square\s+foot)"
        r"|/\s*(?:sq\.?\s*ft|sqft|square\s+feet|square\s+foot)"
        r"|\bpsf\b)",
        nearby,
        re.IGNORECASE,
    ))


def _extract_price_mentions(text: str) -> list[dict[str, Any]]:
    mentions = []
    for match in _PRICE_PATTERN.finditer(text):
        currency, number_text, unit = match.groups()
        if not unit and not currency and "," not in number_text:
            continue

        suffix = text[match.end():match.end() + 24]
        if re.match(
            r"\s*(?:sq\.?\s*ft|sqft|square\s+feet|square\s+foot)\b",
            suffix,
            re.IGNORECASE,
        ):
            continue

        raw_text = match.group(0).strip()
        is_per_sqft = _is_price_per_sqft(
            text,
            match.start(),
            match.end(),
        )
        price_inr = None if is_per_sqft else _parse_explicit_price_inr(
            raw_text
        )
        if not is_per_sqft and price_inr is None:
            continue

        mentions.append({
            "text": raw_text,
            "price_inr": price_inr,
            "start": match.start(),
            "end": match.end(),
            "price_basis": (
                "price_per_sqft" if is_per_sqft else "listing_price"
            ),
        })
    return mentions


def _has_average_context(text: str) -> bool:
    normalized = normalize_text(text)
    return any(term in normalized for term in (
        "average",
        "avg",
        "median",
        "market range",
        "price range",
        "price trend",
        "price trends",
    ))


def _has_range_context(text: str, mentions: list[dict[str, Any]]) -> bool:
    if len([
        mention
        for mention in mentions
        if mention["price_basis"] == "listing_price"
    ]) > 1:
        return True

    normalized = normalize_text(text)
    return bool(re.search(
        r"\b(?:range|ranging|between|from)\b",
        normalized,
    ))


def _extract_bedrooms(text: str) -> int | None:
    match = re.search(
        r"(?<!\d)(\d{1,2})\s*(?:[- ]?\s*bhk|bedrooms?)\b",
        text,
        re.IGNORECASE,
    )
    return int(match.group(1)) if match else None


def _extract_property_type(text: str) -> str | None:
    normalized = normalize_text(text)
    if re.search(
        r"\b(?:commercial property|commercial space|office space|"
        r"shop for sale|showroom|warehouse)\b",
        normalized,
    ):
        return "commercial"
    if re.search(
        r"\b(?:residential plot|plot for sale|land parcel|"
        r"plot of land|plots for sale)\b",
        normalized,
    ):
        return "plot"
    if re.search(
        r"\b(?:independent house|independent houses|villa|villas|"
        r"bungalow|bungalows|row house|row houses)\b",
        normalized,
    ):
        return "independent_house"
    if re.search(r"\b(?:apartments?|flats?|bhk)\b", normalized):
        return "apartment"
    return None


def normalize_property_type(property_type: str | None) -> str | None:
    if not property_type:
        return None
    normalized = normalize_text(property_type)
    if normalized in {"flat", "apartment"}:
        return "apartment"
    if normalized in {"house", "independent house", "villa", "bungalow"}:
        return "independent_house"
    if normalized in {"land", "plot", "residential plot"}:
        return "plot"
    if normalized in {
        "commercial",
        "commercial property",
        "office",
        "shop",
        "showroom",
    }:
        return "commercial"
    return None


def _extract_area_sqft(text: str) -> float | None:
    match = re.search(
        r"(?<!\w)(\d[\d,]*(?:\.\d+)?)\s*"
        r"(?:sq\.?\s*ft|sqft|square\s+feet|square\s+foot)\b",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    return float(match.group(1).replace(",", ""))


def _extract_area_text(text: str) -> str | None:
    match = re.search(
        r"\b\d[\d,]*(?:\.\d+)?\s*"
        r"(?:sq\.?\s*ft|sqft|square\s+feet|square\s+foot|"
        r"sq\.?\s*yd|square\s+yards?|acres?|hectares?|"
        r"sq\.?\s*m|square\s+met(?:er|re)s?)\b",
        text,
        re.IGNORECASE,
    )
    return match.group(0).strip() if match else None


def _has_ambiguous_locality_context(
    context: str,
    locality: str,
    city: str,
) -> bool:
    normalized_context = normalize_text(context)
    normalized_locality = normalize_locality_name(locality)
    locality_variants = {normalized_locality}
    for canonical, aliases in LOCALITY_ALIASES.items():
        if normalized_locality == canonical or normalized_locality in aliases:
            locality_variants.add(canonical)
            locality_variants.update(aliases)
    locality_match = next(
        (
            match
            for variant in sorted(locality_variants, key=len, reverse=True)
            if (
                match := re.search(
                    rf"(?<!\w){re.escape(variant)}(?!\w)",
                    normalized_context,
                )
            ) is not None
        ),
        None,
    )
    if locality_match is None:
        return True

    city_match = re.search(
        r"\b(?:new\s+)?delhi\b",
        normalized_context,
    ) if normalize_text(city) in {"delhi", "new delhi"} else re.search(
        rf"(?<!\w){re.escape(normalize_text(city))}(?!\w)",
        normalized_context,
    )
    if city_match is None or city_match.start() < locality_match.end():
        return True

    between = normalized_context[
        locality_match.end():city_match.start()
    ].strip()
    if between not in {"", "in"}:
        return True

    prefix = normalized_context[:locality_match.start()]
    return bool(re.search(r"\b(?:and|or)\s*$", prefix))


def _candidate_source_contexts(
    source: dict,
    locality: str,
    city: str,
    property_type: str = "apartment",
) -> list[tuple[str, str]]:
    content = source.get("content", "")
    if not isinstance(content, str):
        content = ""

    segments = _price_source_segments(content)
    contexts = []
    for segment in segments:
        context = segment
        if not source_mentions_locality(context, locality):
            continue
        if _has_ambiguous_locality_context(context, locality, city):
            continue
        if not source_matches_city(context, city):
            continue
        if _extract_property_type(context) != property_type:
            continue
        contexts.append((segment, context))
    return contexts


def _deterministic_price_extraction(
    locality: str,
    city: str,
    search_results: list[dict],
    property_type: str = "apartment",
) -> tuple[list[PriceEvidence], list[dict[str, str]]]:
    evidence = []
    ambiguous_contexts = []
    normalized_locality = normalize_locality_name(locality)

    for source in search_results:
        if not isinstance(source, dict):
            continue
        source_url = source.get("url")
        if not isinstance(source_url, str) or not source_url.strip():
            continue
        title = source.get("title")
        title = title if isinstance(title, str) else ""

        for quote, context in _candidate_source_contexts(
            source,
            normalized_locality,
            city,
            property_type,
        ):
            bedrooms = (
                _extract_bedrooms(context)
                if property_type == "apartment"
                else None
            )
            detected_property_type = _extract_property_type(context)
            area_sqft = _extract_area_sqft(context)
            area_text = _extract_area_text(context)
            mentions = _extract_price_mentions(context)
            if not mentions:
                if re.search(
                    r"(?:₹|INR\b|Rs\.?|\b(?:lakhs?|lacs?|crores?|cr)\b)",
                    context,
                    re.IGNORECASE,
                ):
                    ambiguous_contexts.append({
                        "source_title": title,
                        "source_url": source_url,
                        "evidence_text": quote,
                    })
                continue

            if (
                detected_property_type != property_type
                or (property_type == "apartment" and bedrooms is None)
            ):
                continue

            if _has_range_context(context, mentions):
                continue

            is_average = _has_average_context(context)
            if not is_average and not _has_listing_context(context):
                continue

            for mention in mentions:
                basis = mention["price_basis"]
                if is_average and basis == "listing_price":
                    basis = "average_price"

                evidence.append(PriceEvidence(
                    locality_name=locality,
                    price_text=mention["text"],
                    price_basis=basis,
                    price_inr=(
                        None
                        if basis == "price_per_sqft"
                        else mention["price_inr"]
                    ),
                    property_type=detected_property_type,
                    bedrooms=bedrooms,
                    area_sqft=area_sqft,
                    area_text=area_text,
                    source_title=title,
                    source_url=source_url,
                    evidence_text=quote,
                ))

    return evidence, ambiguous_contexts


def _fallback_extract_ambiguous_prices(
    locality: str,
    city: str,
    ambiguous_contexts: list[dict[str, str]],
    property_type: str = "apartment",
) -> tuple[list[PriceEvidence], str | None]:
    if not ambiguous_contexts:
        return [], None

    prompt = f"""
Extract explicitly stated {property_type} listing prices from these source
passages only. This is a fallback for ambiguous formatting.

Requested locality: {locality}
Requested city: {city}

Rules:
- Require locality, city, requested property type, and price in the same listing.
- Require BHK only for apartments; do not require BHK for other types.
- Return only verbatim evidence and exact supplied source URLs.
- Never infer or calculate prices.
- Do not return price-per-square-foot amounts as total prices.
- Identify average prices as average_price, not listing_price.
- Never return a different property type as a substitute.
- Return an empty evidence list if uncertain.

Source passages:
{json.dumps(ambiguous_contexts[:3], ensure_ascii=False)}
"""
    try:
        result = structured_llm.invoke(prompt)
        if isinstance(result, dict):
            result = PriceExtractionResult.model_validate(result)
        if not isinstance(result, PriceExtractionResult):
            raise TypeError("Price fallback returned an invalid response.")
        return result.evidence, None
    except Exception as error:
        message = str(error)
        if getattr(error, "status_code", None) == 429 or "429" in message:
            return [], f"Groq fallback rate limited: {message}"
        return [], f"Groq fallback extraction failed: {message}"


def _extract_price_evidence_with_status(
    locality: str,
    city: str,
    search_results: list[dict],
    property_type: str = "apartment",
) -> tuple[list[PriceEvidence], str | None]:
    if not search_results:
        return [], None

    deterministic, ambiguous = _deterministic_price_extraction(
        locality,
        city,
        search_results,
        property_type,
    )
    fallback, extraction_error = _fallback_extract_ambiguous_prices(
        locality,
        city,
        ambiguous,
        property_type,
    )
    return deterministic + fallback, extraction_error
# --------------------------------------------------
# 9. Extract price evidence using LLM
# --------------------------------------------------

def extract_price_evidence(
    locality: str,
    city: str,
    search_results: list[dict],
    property_type: str = "apartment",
) -> list[PriceEvidence]:
    evidence, extraction_error = _extract_price_evidence_with_status(
        locality,
        city,
        search_results,
        property_type,
    )
    if extraction_error:
        print(f"[Warning] {extraction_error}")
    return evidence


# --------------------------------------------------
# 10. Verify extracted price evidence
# --------------------------------------------------

def validate_price_evidence(
    evidence_items: list[PriceEvidence],
    search_results: list[dict],
    locality: str,
    city: str,
    property_type: str = "apartment",
) -> list[PriceEvidence]:

    source_map = {}

    for item in search_results:

        if not isinstance(item, dict):
            continue

        url = item.get("url")

        if isinstance(url, str) and url:
            source_map[url] = item

    valid_evidence = []

    locality = normalize_locality_name(locality)

    for evidence in evidence_items:

        source = source_map.get(evidence.source_url)

        # Verify exact URL
        if source is None:

            print(
                f"[Rejected] Unverified source: "
                f"{evidence.source_url}"
            )

            continue

        source_title = (
            source.get("title", "")
            if isinstance(source.get("title"), str)
            else ""
        )

        source_content = (
            source.get("content", "")
            if isinstance(source.get("content"), str)
            else ""
        )

        normalized_quote = normalize_text(evidence.evidence_text)
        if not normalized_quote:
            continue

        matching_segments = [
            segment
            for segment in _price_source_segments(source_content)
            if normalized_quote in normalize_text(segment)
        ]
        if (
            normalized_quote in normalize_text(source_title)
            and not matching_segments
        ):
            matching_segments = [source_title]

        has_supported_context = False
        for segment in matching_segments:
            source_contexts = _candidate_source_contexts(
                {
                    "title": source_title,
                    "content": segment if segment != source_title else "",
                },
                locality,
                city,
                property_type,
            )
            for supported_quote, context in source_contexts:
                if normalize_text(segment) not in normalize_text(supported_quote):
                    continue
                if not source_mentions_locality(context, locality):
                    continue
                if not source_matches_city(context, city):
                    continue

                bedrooms = _extract_bedrooms(context)
                source_property_type = _extract_property_type(context)
                if source_property_type != property_type:
                    continue
                if property_type == "apartment" and (
                    bedrooms is None
                    or evidence.bedrooms is None
                    or bedrooms != evidence.bedrooms
                ):
                    continue
                if property_type != "apartment" and evidence.bedrooms is not None:
                    continue
                if (
                    evidence.property_type
                    and normalize_property_type(evidence.property_type)
                    != property_type
                ):
                    continue
                if evidence.area_sqft is not None and (
                    _extract_area_sqft(context) != evidence.area_sqft
                ):
                    continue
                if evidence.area_text and normalize_text(
                    evidence.area_text
                ) not in normalize_text(context):
                    continue

                mentions = _extract_price_mentions(context)
                normalized_price_text = normalize_text(evidence.price_text)
                matching_price = next(
                    (
                        mention
                        for mention in mentions
                        if normalize_text(mention["text"])
                        == normalized_price_text
                    ),
                    None,
                )
                if matching_price is None:
                    continue

                if evidence.price_basis == "listing_price":
                    if (
                        not _has_listing_context(context)
                        or (
                            property_type == "apartment"
                            and bedrooms is None
                        )
                        or matching_price["price_basis"] != "listing_price"
                        or matching_price["price_inr"] != evidence.price_inr
                    ):
                        continue
                elif evidence.price_basis == "average_price":
                    if (
                        not _has_average_context(context)
                        or (
                            property_type == "apartment"
                            and bedrooms is None
                        )
                        or evidence.price_inr is None
                        or matching_price["price_inr"] != evidence.price_inr
                    ):
                        continue
                elif evidence.price_basis == "price_per_sqft":
                    if (
                        matching_price["price_basis"] != "price_per_sqft"
                        or evidence.price_inr is not None
                    ):
                        continue
                    evidence.price_inr = None
                else:
                    continue

                has_supported_context = True
                break

            if has_supported_context:
                break

        if not has_supported_context:
            print(
                f"[Rejected] Quote lacks a matching locality, city, "
                f"property, and price context: {evidence.source_url}"
            )
            continue

        valid_evidence.append(evidence)

    return valid_evidence


# --------------------------------------------------
# 11. Deduplicate and detect conflicting prices
# --------------------------------------------------

def deduplicate_price_evidence(
    evidence_items: list[PriceEvidence]
) -> tuple[list[PriceEvidence], bool]:

    unique_evidence = {}

    prices_by_url = {}

    for item in evidence_items:

        key = (
            item.source_url,
            item.price_basis,
            item.price_inr,
            normalize_text(item.price_text)
        )

        if key not in unique_evidence:
            unique_evidence[key] = item

        if item.price_basis == "listing_price":

            prices_by_url.setdefault(
                item.source_url,
                set()
            )

            prices_by_url[item.source_url].add(
                item.price_inr
            )

    # Detect multiple conflicting prices from same URL
    has_conflicts = any(
        len(prices) > 1
        for prices in prices_by_url.values()
    )

    return (
        list(unique_evidence.values()),
        has_conflicts
    )


def _is_complete_listing_evidence(
    evidence: PriceEvidence,
    locality: str,
    city: str,
    property_type: str = "apartment",
) -> bool:
    if (
        evidence.price_basis != "listing_price"
        or evidence.price_inr is None
        or (
            property_type == "apartment"
            and evidence.bedrooms is None
        )
        or normalize_property_type(evidence.property_type) != property_type
        or not evidence.source_title.strip()
        or not evidence.evidence_text.strip()
        or not source_mentions_locality(
            evidence.locality_name,
            locality,
        )
    ):
        return False

    try:
        parsed_url = urlsplit(evidence.source_url)
    except ValueError:
        return False
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        return False

    contexts = _candidate_source_contexts(
        {
            "title": evidence.source_title,
            "content": evidence.evidence_text,
        },
        locality,
        city,
        property_type,
    )
    for _, context in contexts:
        source_property_type = _extract_property_type(context)
        if (
            not _has_listing_context(context)
            or not source_mentions_locality(context, locality)
            or not source_matches_city(context, city)
            or source_property_type != property_type
            or (
                property_type == "apartment"
                and _extract_bedrooms(context) != evidence.bedrooms
            )
        ):
            continue

        normalized_price_text = normalize_text(evidence.price_text)
        if normalized_price_text not in normalize_text(evidence.evidence_text):
            continue
        mentions = _extract_price_mentions(context)
        if _has_range_context(context, mentions):
            continue
        if not any(
            normalize_text(mention["text"]) == normalized_price_text
            and mention["price_basis"] == "listing_price"
            and mention["price_inr"] == evidence.price_inr
            for mention in mentions
        ):
            continue

        if evidence.area_sqft is not None and (
            _extract_area_sqft(context) != evidence.area_sqft
        ):
            continue
        if evidence.area_text and normalize_text(
            evidence.area_text
        ) not in normalize_text(context):
            continue
        return True

    return False


# --------------------------------------------------
# 12. Deterministic budget classification
# --------------------------------------------------

def classify_locality(
    locality: str,
    city: str,
    budget_inr: int,
    evidence_items: list[PriceEvidence],
    has_conflicts: bool = False,
    extraction_error: str | None = None,
    search_error: str | None = None,
    property_type: str = "apartment",
) -> LocalityPriceValidation:
    property_label = property_type.replace("_", " ")

    if has_conflicts:

        status = "INSUFFICIENT_DATA"

        assessment = (
            "Conflicting total prices were extracted "
            "from the same source URL. Independent "
            "verification is required before budget "
            "compatibility can be established."
        )

    else:

        listing_prices = [
            item.price_inr
            for item in evidence_items
            if _is_complete_listing_evidence(
                item,
                locality,
                city,
                property_type,
            )
        ]

        if not listing_prices:

            status = "INSUFFICIENT_DATA"

            if extraction_error:
                assessment = (
                    "Price extraction was incomplete because the optional "
                    f"fallback failed: {extraction_error}"
                )
            elif search_error:
                assessment = (
                    "Price search or response processing failed; no price "
                    f"evidence was processed: {search_error}"
                )
            else:
                assessment = (
                    f"No verified total {property_label} listing price "
                    "was available. Budget compatibility cannot "
                    "be established."
                )

        elif any(
            price <= budget_inr
            for price in listing_prices
        ):

            status = "WITHIN_BUDGET"

            assessment = (
                f"At least one sourced {property_label} listing "
                "has an asking price within the user's budget. "
                "Availability and purchase feasibility "
                "are not guaranteed."
            )

        elif extraction_error or search_error:

            status = "INSUFFICIENT_DATA"

            assessment = (
                "Some verified listings exceed the budget, but additional "
                "price evidence was not fully processed. A reliable overall "
                "budget classification cannot be made."
            )

        else:

            status = "ABOVE_BUDGET"

            assessment = (
                f"All verified {property_label} listing prices "
                "found in this research exceed the user's "
                "budget. This does not prove that no cheaper "
                "property exists in the locality."
            )

    return LocalityPriceValidation(
        locality_name=locality,
        city=city,
        budget_inr=budget_inr,
        status=status,
        evidence=evidence_items,
        assessment=assessment,
        extraction_error=extraction_error,
        search_error=search_error,
    )


# --------------------------------------------------
# 13. Main price validation service
# --------------------------------------------------

def validate_locality_prices(
    preferences: InvestmentPreferences,
    candidates: list[LocalityCandidate]
) -> PriceValidationReport:

    print("\n[Service] Validating property prices...")

    validation_results = []

    for candidate in candidates:

        locality = candidate.locality_name
        city = candidate.city

        normalized_locality = normalize_locality_name(
            locality
        )

        print(
            f"\n[Research] Checking prices for "
            f"{normalized_locality}..."
        )

        # Step 1: Build targeted search query
        query = build_price_search_query(
            normalized_locality,
            city,
            preferences
        )

        # Step 2: Search using Tavily
        search_error = None
        try:
            raw_results = run_tavily_search(query)
        except Exception as error:
            search_error = str(error)
            print(
                f"[Warning] Price search failed for "
                f"{normalized_locality}: {error}"
            )
            raw_results = ""

        search_results = extract_tavily_results(
            raw_results
        )
        if raw_results and not search_results:
            try:
                raw_data = json.loads(raw_results)
                if isinstance(raw_data, dict) and raw_data.get("error"):
                    search_error = str(raw_data["error"])
            except (json.JSONDecodeError, TypeError):
                search_error = "Tavily returned invalid JSON."

        # Step 3: Debug raw search results
        print_search_results(search_results)

        if not search_results:

            print(
                f"[Warning] No price results for "
                f"{normalized_locality}"
            )

            evidence_items = []
            has_conflicts = False
            extraction_error = None

        else:

            # Step 4: Use deterministic parsing first; LLM is only a fallback.
            extracted, extraction_error = _extract_price_evidence_with_status(
                normalized_locality,
                city,
                search_results,
                preferences.property_type,
            )

            # Step 5: Validate extracted evidence
            verified = validate_price_evidence(
                evidence_items=extracted,
                search_results=search_results,
                locality=normalized_locality,
                city=city,
                property_type=preferences.property_type,
            )

            # Step 6: Deduplicate and detect conflicts
            evidence_items, has_conflicts = (
                deduplicate_price_evidence(verified)
            )

        # Step 7: Classify using Python
        validation = classify_locality(
            locality=normalized_locality,
            city=city,
            budget_inr=preferences.budget_inr,
            evidence_items=evidence_items,
            has_conflicts=has_conflicts,
            extraction_error=extraction_error,
            search_error=search_error,
            property_type=preferences.property_type,
        )

        validation_results.append(validation)

        print(
            f"[Result] {normalized_locality}: "
            f"{validation.status}"
        )

    # Step 8: Return final report
    return PriceValidationReport(
        city=", ".join(preferences.preferred_cities),
        total_localities=len(validation_results),
        results=validation_results
    )
