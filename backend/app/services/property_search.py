"""Typed filters -> SQL -> results

Run from backend/:
    uv run python -m app.services.property_search Manali 2027-01-10 2027-01-12 2
"""

from collections import defaultdict
import math
import sys

from sqlalchemy import Select, case, func, literal, select
from sqlalchemy.orm import Session, aliased

from app.db.models import (
    Amenity,
    Availability,
    Destination,
    Property,
    PropertyAmenity,
    RoomType,
)
from app.db.session import SessionLocal
from app.schemas.search import Place, PropertyResult, RoomPick, SearchFilters
from app.services.room_plan import RoomOffer, pick_rooms

EARTH_RADIUS_KM = 6371


def distance_km(from_lat, from_lng, to_lat, to_lng):
    """Straight-line km between two points."""
    lat, lng = func.radians(to_lat), func.radians(to_lng)
    origin_lat, origin_lng = func.radians(from_lat), func.radians(from_lng)
    cosine = func.cos(origin_lat) * func.cos(lat) * func.cos(
        lng - origin_lng
    ) + func.sin(origin_lat) * func.sin(lat)
    # Rounding can push this just above 1, which acos rejects.
    return EARTH_RADIUS_KM * func.acos(func.least(1, cosine))


def build_query(filters: SearchFilters) -> Select:
    """One row for every room type that can be booked for the whole stay.

    Columns, with these labels:
        property_id, name, destination, distance_km, distance_to, lat, lng,
        town_km, facility_count, type, price_band,
        facilities, phones, email, room_name, capacity, units_free, total_price,
        is_synthetic

    A room counts only if:
      - its property is in filters.destination (ignore upper and lower case),
        or within filters.radius_km of it, if given
      - it uses the "standard" rate plan
      - EVERY night from check_in up to, not including, check_out has units left
      - the average price per night is within filters.budget_max, if that is a
        budget for each room
      - its property has every filters.must_have amenity with status "yes"

    Whether the rooms hold everyone is checked later, by pick_rooms.
    """
    origin = aliased(Destination)  # the place asked for, if we have it
    if filters.origin is None:
        start = origin.lat, origin.lng
    else:
        start = literal(filters.origin.lat), literal(filters.origin.lng)
    town_km = distance_km(*start, Destination.lat, Destination.lng)
    lat = func.coalesce(Property.lat, Destination.lat)
    lng = func.coalesce(Property.lng, Destination.lng)
    distance = distance_km(*start, lat, lng)
    facility_count = (
        select(func.count())
        .where(
            PropertyAmenity.property_id == Property.id, PropertyAmenity.status == "yes"
        )
        .scalar_subquery()
    )
    query = (
        select(
            Property.id.label("property_id"),
            Property.name,
            Destination.name.label("destination"),
            distance.label("distance_km"),
            case((Property.lat.is_(None), "town centre"), else_="hotel").label(
                "distance_to"
            ),
            lat.label("lat"),
            lng.label("lng"),
            town_km.label("town_km"),
            facility_count.label("facility_count"),
            Property.type,
            Property.price_band,
            Property.raw_facilities.label("facilities"),
            Property.phones,
            Property.email,
            RoomType.name.label("room_name"),
            RoomType.capacity,
            # Rooms free on every night, so all of them can be booked together.
            func.min(Availability.units_left).label("units_free"),
            func.sum(Availability.price).label("total_price"),
            func.bool_or(Availability.is_synthetic).label("is_synthetic"),
        )
        .select_from(Property)
        .join(Destination)
        .join(RoomType)
        .join(Availability)
        .where(
            RoomType.rate_plan == "standard",
            Availability.date >= filters.check_in,
            Availability.date < filters.check_out,
        )
        .group_by(Property.id, RoomType.id, Destination.id)
        .having(
            func.count() == filters.nights,
            func.min(Availability.units_left) > 0,
        )
    )

    if filters.origin is None:
        same_name = func.lower(origin.name) == filters.destination.lower()
        query = query.join(origin, same_name).group_by(origin.id)
        if filters.radius_km is None:
            query = query.where(Destination.id == origin.id)
    if filters.radius_km is not None:
        query = query.where(distance <= filters.radius_km)

    if filters.budget_max is not None and filters.budget_for == "room":
        query = query.having(func.avg(Availability.price) <= filters.budget_max)

    for key in filters.must_have:
        has_amenity = (
            select(PropertyAmenity.property_id)
            .join(Amenity)
            .where(Amenity.key == key, PropertyAmenity.status == "yes")
        )
        query = query.where(Property.id.in_(has_amenity))

    return query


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


def cheapest_stay(filters: SearchFilters, rows: list, largest: int) -> dict | None:
    """The cheapest rooms of one property that hold everyone, as result fields."""
    offers = [RoomOffer(r.capacity, r.units_free, r.total_price) for r in rows]
    counts = pick_rooms(filters.groups or [filters.guests], offers, largest)
    if counts is None:
        return None

    picked = [(row, count) for row, count in zip(rows, counts) if count]
    total = sum(row.total_price * count for row, count in picked)
    if filters.budget_max is not None and filters.budget_for == "group":
        if total / filters.nights > filters.budget_max:
            return None

    if filters.groups:
        room_name = ", ".join(f"{count} × {row.room_name}" for row, count in picked)
    else:
        room_name = picked[0][0].room_name
    return {
        **rows[0]._mapping,
        "room_name": room_name,
        "rooms": [
            RoomPick(
                name=row.room_name,
                count=count,
                # Rounded up, so a budget of this much always covers the room.
                price_per_night=math.ceil(row.total_price / filters.nights),
            )
            for row, count in picked
        ],
        "total_price": total,
        "is_synthetic": any(row.is_synthetic for row, _ in picked),
    }


def search_properties(session: Session, filters: SearchFilters) -> list[PropertyResult]:
    """One result per property: its cheapest bookable room, or rooms for a group.

    Properties with more of the nice_to_have amenities come first, then cheaper ones.
    In a nearby search, closer towns come before cheaper ones.
    """
    rows_of = defaultdict(list)
    for row in session.execute(build_query(filters)):
        rows_of[row.property_id].append(row)

    # Without groups, everyone has to fit in one room.
    largest = largest_room(session) if filters.groups else filters.guests
    stays = {}
    for property_id, rows in rows_of.items():
        stay = cheapest_stay(filters, rows, largest)
        if stay is not None:
            stays[property_id] = stay

    wanted = filters.must_have + filters.nice_to_have
    statuses = amenity_statuses(session, list(stays), wanted)
    results = [
        PropertyResult(
            **stay,
            amenities={k: statuses.get((property_id, k), "unknown") for k in wanted},
        )
        for property_id, stay in stays.items()
    ]

    def order(result: PropertyResult):
        matches = sum(result.amenities[k] == "yes" for k in filters.nice_to_have)
        distance = 0 if filters.radius_km is None else round(result.town_km)
        return -matches, distance, result.total_price, result.name

    return sorted(results, key=order)


def is_known_destination(session: Session, name: str) -> bool:
    query = select(Destination.id).where(func.lower(Destination.name) == name.lower())
    return session.scalar(query.limit(1)) is not None


def town_centre(session: Session, name: str) -> Place | None:
    query = select(Destination).where(func.lower(Destination.name) == name.lower())
    town = session.scalar(query.limit(1))
    if town is None:
        return None
    return Place(name=town.name, district=town.district, lat=town.lat, lng=town.lng)


def has_hotels(session: Session, name: str) -> bool:
    """Whether we have any hotel in this town, free or not."""
    query = select(Property.id).join(Destination)
    query = query.where(func.lower(Destination.name) == name.lower())
    return session.scalar(query.limit(1)) is not None


def towns_with_hotels(session: Session) -> list[str]:
    query = (
        select(Destination.name).join(Property).distinct().order_by(Destination.name)
    )
    return list(session.scalars(query))


def largest_room(session: Session) -> int:
    """The most guests any single room holds."""
    query = select(func.max(RoomType.capacity)).where(RoomType.rate_plan == "standard")
    return session.scalar(query) or 0


def filters_from_args() -> SearchFilters:
    destination, check_in, check_out, guests = sys.argv[1:5]
    return SearchFilters(
        destination=destination,
        check_in=check_in,
        check_out=check_out,
        guests=guests,
        must_have=sys.argv[5:],  # any further words are required amenities
    )


def main() -> None:
    filters = filters_from_args()
    with SessionLocal() as session:
        results = search_properties(session, filters)
    for r in results:
        print(f"{r.name:28} {r.room_name:12} Rs {r.total_price:>8}  {r.amenities}")
    print(f"{len(results)} properties")


if __name__ == "__main__":
    main()
