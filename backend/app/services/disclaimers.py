"""What was asked for, minus what was found -> text.

Built in code, so the LLM never decides what to admit to the visitor.
"""

from app.schemas.search import PropertyResult, SearchFilters


def disclaimer(asked: SearchFilters, result: PropertyResult) -> str:
    """How this result falls short of the request, or "" if it does not.

    `asked` must be the visitor's own filters, not a relaxed copy of them.
    """
    parts = []
    if result.destination.lower() != asked.destination.lower():
        parts.append(
            f"nearby: {result.destination}, about {result.distance_km:.0f} km "
            f"from {asked.destination} in a straight line"
            + (" to the town centre" if result.distance_to == "town centre" else "")
        )
    # "no" is a fact from the hotel's page. "unknown" means the page never said.
    for status, label in (("no", "missing"), ("unknown", "not confirmed")):
        keys = [k for k, v in result.amenities.items() if v == status]
        if keys:
            parts.append(f"{label}: {', '.join(keys).replace('_', ' ')}")
    return "; ".join(parts)
