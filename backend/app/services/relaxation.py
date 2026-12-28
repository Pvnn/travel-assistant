"""No match -> loosen one requirement at a time.

Run from backend/:
    uv run python -m app.services.relaxation Kullu 2027-01-10 2027-01-12 2 parking
"""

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


def search_with_relaxation(
    session: Session, filters: SearchFilters
) -> list[PropertyResult]:
    """Exact matches, or else the alternatives from the first step that has any.

    1. Drop one must-have amenity, trying each in turn.
    2. Keep every amenity, but look within settings.nearby_km of the destination.
    3. Look nearby and drop one must-have amenity.

    A destination that had to be looked up has no hotels of its own, so the search
    starts at step 2.

    Dates, guests and budget are never relaxed. nice_to_have needs no step because
    it only affects the order.
    """
    nearby = filters.model_copy(update={"radius_km": settings.nearby_km})
    for area in [nearby] if filters.origin else [filters, nearby]:
        results = search_properties(session, area)
        if results:
            return results

        # A property found here lacks exactly one amenity, so it cannot appear twice.
        for key in dict.fromkeys(area.must_have):
            results += search_properties(session, without_must_have(area, key))
        if results:
            return results
    return []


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
