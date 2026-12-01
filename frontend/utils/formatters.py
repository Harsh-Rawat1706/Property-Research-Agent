from datetime import datetime


def format_inr(value: int | float) -> str:
    try:
        value = int(value)
    except (TypeError, ValueError):
        return "Not available"
    if value >= 10_000_000:
        return f"₹{value / 10_000_000:.2f} crore"
    if value >= 100_000:
        return f"₹{value / 100_000:.2f} lakh"
    return f"₹{value:,}"


def format_date(value: str | None) -> str:
    if not value:
        return "Not available"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.strftime("%d %b %Y, %I:%M %p")
    except (TypeError, ValueError):
        return str(value)
