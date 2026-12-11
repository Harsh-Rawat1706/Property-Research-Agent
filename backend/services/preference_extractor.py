import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from backend.config.llm import llm
from backend.schemas.preferences import PreferenceExtraction


# Convert normal LLM into structured-output LLM
structured_llm = llm.with_structured_output(
    PreferenceExtraction
)

_BUDGET_PATTERN = re.compile(
    r"(?:(?:₹|INR|Rs\.?)\s*)?"
    r"(?P<amount>\d[\d,]*(?:\.\d+)?)\s*"
    r"(?P<unit>lakhs?|lacs?|crores?|cr)\b",
    re.IGNORECASE,
)
_BUDGET_CONTEXT = re.compile(
    r"\b(?:budget|invest(?:ment)?|spend|purchase|buy|maximum|up to|worth)\b",
    re.IGNORECASE,
)
_NO_LOCALITY_PREFERENCE = re.compile(
    r"\bno\s+(?:(?:specific|preferred)\s+)?localit(?:y|ies)\b"
    r"|\b(?:do not|don't|dont)\s+have\s+"
    r"(?:(?:a|any)\s+)?(?:(?:specific|preferred)\s+)?localit(?:y|ies)\b"
    r"|\bno\s+localit(?:y|ies)\s+preference\b",
    re.IGNORECASE,
)


def parse_budget_inr(user_query: str) -> int | None:
    """Parse an explicit numeric lakh/crore budget without guessing."""
    matches = list(_BUDGET_PATTERN.finditer(user_query))
    for match in reversed(matches):
        prefix = user_query[max(0, match.start() - 60):match.start()]
        if not _BUDGET_CONTEXT.search(prefix):
            continue

        try:
            amount = Decimal(match.group("amount").replace(",", ""))
        except InvalidOperation:
            continue

        unit = match.group("unit").lower()
        multiplier = (
            Decimal(10_000_000)
            if unit.startswith("crore") or unit == "cr"
            else Decimal(100_000)
        )
        budget = int(
            (amount * multiplier).to_integral_value(
                rounding=ROUND_HALF_UP
            )
        )
        if budget > 0:
            return budget
    return None


def extract_preferences(user_query: str):

    system_instruction = """
    You are an investment preference extraction assistant
    for an Indian real estate research application.

    Extract investment preferences from the user's message.

    Rules:
    1. Convert all budgets into Indian Rupees.
    2. 1 lakh = 100000 INR.
    3. 1 crore = 10000000 INR.
    4. Extract only information explicitly provided
       or clearly implied by the user.
    5. Never invent missing preferences.
    6. If a field is unavailable, return null.
    7. Property type must match the allowed schema values.
    8. If the user explicitly says they have no locality preference,
       return an empty list for preferred_localities.
    """

    result = structured_llm.invoke([
        ("system", system_instruction),
        ("human", user_query)
    ])

    if isinstance(result, dict):
        result = PreferenceExtraction.model_validate(result)
    if not isinstance(result, PreferenceExtraction):
        raise TypeError(
            "Structured preference extraction returned an invalid result."
        )

    parsed_budget = parse_budget_inr(user_query)
    if parsed_budget is not None and result.budget_inr != parsed_budget:
        result = result.model_copy(update={"budget_inr": parsed_budget})

    if _NO_LOCALITY_PREFERENCE.search(user_query):
        result = result.model_copy(update={"preferred_localities": []})

    return result
