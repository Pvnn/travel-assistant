"""Typed filters -> SQL -> results

Run from backend/:
    uv run python -m app.services.property_search Manali 2027-01-10 2027-01-12 2
"""

import sys

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.db.models import (
    Amenity,
    PropertyAmenity,
)
from app.db.session import SessionLocal
from app.schemas.search import PropertyResult, SearchFilters


def build_query(filters: SearchFilters) -> Select:
    """One row for every room type that can be booked for the whole stay.

    Columns, with these labels:
        property_id, name, type, price_band, room_name, total_price, is_synthetic

    A room counts only if:
      - its property is in filters.destination (ignore upper and lower case)
      - it uses the "standard" rate plan and holds filters.guests
      - EVERY night from check_in up to, not including, check_out has units left
      - the average price per night is within filters.budget_max, if given
      - its property has every filters.must_have amenity with status "yes"
    """
    # TODO
    raise NotImplementedError


def amenity_statuses(
    session: Session, property_ids: list[int], keys: list[str]
) -> dict[tuple[int, str], str]:
    """(property_id, amenity key) -> status. A missing pair means unknown."""
    rows = session.execute(
        select(PropertyAmenity.property_id, Amenity.key, PropertyAmenity.status)
        .join(Amenity)
        .where(PropertyAmenity.property_id.in_(property_ids), Amenity.key.in_(keys))
    )
    return {(property_id, key): status for property_id, key, status in rows}


def search_properties(session: Session, filters: SearchFilters) -> list[PropertyResult]:
    """One result per property: its cheapest bookable room.

    Properties with more of the nice_to_have amenities come first, then cheaper ones.
    """
    cheapest = {}
    for row in session.execute(build_query(filters)):
        best = cheapest.get(row.property_id)
        if best is None or row.total_price < best.total_price:
            cheapest[row.property_id] = row

    wanted = filters.must_have + filters.nice_to_have
    statuses = amenity_statuses(session, list(cheapest), wanted)
    results = [
        PropertyResult(
            **row._mapping,
            amenities={
                k: statuses.get((row.property_id, k), "unknown") for k in wanted
            },
        )
        for row in cheapest.values()
    ]

    def order(result: PropertyResult):
        matches = sum(result.amenities[k] == "yes" for k in filters.nice_to_have)
        return -matches, result.total_price, result.name

    return sorted(results, key=order)


def main() -> None:
    destination, check_in, check_out, guests = sys.argv[1:5]
    filters = SearchFilters(
        destination=destination,
        check_in=check_in,
        check_out=check_out,
        guests=guests,
        must_have=sys.argv[5:],  # any further words are required amenities
    )
    with SessionLocal() as session:
        results = search_properties(session, filters)
    for r in results:
        print(f"{r.name:28} {r.room_name:12} Rs {r.total_price:>8}  {r.amenities}")
    print(f"{len(results)} properties")


if __name__ == "__main__":
    main()
