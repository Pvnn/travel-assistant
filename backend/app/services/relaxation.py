"""No match -> loosen one requirement at a time.

Run from backend/:
    uv run python -m app.services.relaxation Kullu 2027-01-10 2027-01-12 2 parking
"""

import math

from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import SessionLocal
from app.schemas.search import PropertyResult, SearchFilters
from app.services.disclaimers import disclaimer
from app.services.property_search import filters_from_args, search_properties


def without_must_have(filters: SearchFilters, key: str) -> SearchFilters:
    """Move one amenity to nice_to_have, so results still report its status."""
    return filters.model_copy(
        update={
            "must_have": [k for k in filters.must_have if k != key],
            "nice_to_have": [key, *filters.nice_to_have],
        }
    )


def areas(filters: SearchFilters) -> list[SearchFilters]:
    """The destination itself, then everything within settings.nearby_km of it.

    A destination that had to be looked up has no hotels of its own.
    """
    nearby = filters.model_copy(update={"radius_km": settings.nearby_km})
    return [nearby] if filters.origin else [filters, nearby]


def search_area(session: Session, area: SearchFilters) -> list[PropertyResult]:
    """Exact matches in one area, or else those that lack one must-have."""
    results = search_properties(session, area)
    if not results:
        # A property found here lacks exactly one amenity, so it cannot appear twice.
        for key in dict.fromkeys(area.must_have):
            results += search_properties(session, without_must_have(area, key))
    return results


def search_with_relaxation(
    session: Session, filters: SearchFilters
) -> list[PropertyResult]:
    """Exact matches, or else the alternatives from the first step that has any.

    1. Drop one must-have amenity, trying each in turn.
    2. Keep every amenity, but look within settings.nearby_km of the destination.
    3. Look nearby and drop one must-have amenity.

    Dates, guests and budget are never relaxed. nice_to_have needs no step because
    it only affects the order. For hotels just over the budget, see near_misses.
    """
    for area in areas(filters):
        results = search_area(session, area)
        if results:
            return results
    return []


def budget_needed(filters: SearchFilters, result: PropertyResult) -> int:
    """The nightly budget that covers this result: its dearest room, or all rooms."""
    if filters.budget_for == "group":
        return math.ceil(result.total_price / filters.nights)
    return max(room.price_per_night for room in result.rooms)


def over_budget_by(filters: SearchFilters, result: PropertyResult) -> int:
    return math.ceil(budget_needed(filters, result) - filters.budget_max)


def near_misses(session: Session, filters: SearchFilters) -> list[PropertyResult]:
    """Hotels a little over budget that meet every other need, closest price first.

    Only for when search_with_relaxation finds nothing. Looks in the destination,
    then nearby. No must-have is dropped, so a hotel is never both too dear and
    missing something.
    """
    if filters.budget_max is None:
        return []
    limit = filters.budget_max * (100 + settings.near_miss_percent) / 100
    for area in areas(filters.model_copy(update={"budget_max": limit})):
        results = search_properties(session, area)
        if results:
            results.sort(key=lambda result: over_budget_by(filters, result))
            return results[: settings.max_near_misses]
    return []


def lowest_prices(session: Session, filters: SearchFilters) -> list[PropertyResult]:
    """What needs the smallest budget: in the destination, then nearby if lower still.

    Empty if nothing is free at any price. Searching again with budget_needed as the
    budget always finds something.
    """
    found = []
    budget = None
    for area in areas(filters):
        lowest = None
        # Each search picks the lowest total, which may use a few dear rooms. Going
        # on below its budget also finds more rooms that each cost less.
        while results := search_area(
            session, area.model_copy(update={"budget_max": budget})
        ):
            lowest = min(results, key=lambda r: budget_needed(filters, r))
            budget = budget_needed(filters, lowest) - 1
        if lowest is not None:
            found.append(lowest)
    return found


def main() -> None:
    filters = filters_from_args()
    with SessionLocal() as session:
        results = search_with_relaxation(session, filters)
    for r in results:
        note = disclaimer(filters, r) or "exact match"
        print(f"{r.name:28} {r.room_name:12} Rs {r.total_price:>8}  {note}")
    print(f"{len(results)} properties")


if __name__ == "__main__":
    main()
