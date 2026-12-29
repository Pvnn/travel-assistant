"""Load destinations, amenities, hotels, cafes and attractions into Postgres"""

import json
from pathlib import Path
import re
from typing import get_args

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import (
    Amenity,
    Attraction,
    Base,
    CafeRestaurant,
    Destination,
    Property,
    PropertyAmenity,
    PropertyAttraction,
    PropertyCafe,
)
from app.db.session import SessionLocal
from app.schemas.search import AmenityKey
from ingestion.paths import DATA, EXTRACTED, SCRAPED


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def clean_phones(phones: list[str]) -> list[str]:
    """Drop fragments such as "98" left over from the source page."""
    return [p for p in phones if sum(c.isdigit() for c in p) >= 5]


def upsert(
    session: Session, model: type[Base], rows: list[dict], conflict_columns: list[str]
) -> None:
    """Insert the rows. Where one already exists, update it instead."""
    stmt = insert(model).values(rows)
    updates = {}
    for column in rows[0]:
        if column not in conflict_columns:
            updates[column] = stmt.excluded[column]
    stmt = stmt.on_conflict_do_update(index_elements=conflict_columns, set_=updates)
    session.execute(stmt)


def replace_amenities(session: Session, property_id: int, rows: list[dict]) -> None:
    """Make this property's amenity rows match `rows` exactly.

    An upsert alone is not enough: an amenity dropped from the JSON must also
    disappear from the table.
    """
    stmt = delete(PropertyAmenity).where(PropertyAmenity.property_id == property_id)
    session.execute(stmt)
    if rows:
        stmt = insert(PropertyAmenity).values(rows)
        session.execute(stmt)


# Attractions whose text names no town, or a wider area first: id -> town.
ATTRACTION_TOWN = {
    6: "Kaza",  # Kye Monastery
    12: "Manali",  # "Solang Valley Kullu Manali"
}


def find_destination(text: str, destination_ids: dict[str, int]) -> int | None:
    """The id of the destination named earliest in the text, or None."""
    found = [
        (match.start(), destination_id)
        for name, destination_id in destination_ids.items()
        # \b: whole words only, so "Bir" does not match inside another word.
        if (match := re.search(rf"\b{name}\b", text, re.IGNORECASE))
    ]
    return min(found)[1] if found else None


def replace_links(
    session: Session,
    link_model: type[Base],
    column: str,
    places: list[dict],
    id_key: str,
    place_ids: dict[int, int],
    property_ids: dict[int, int],
) -> None:
    """Link each cafe or attraction to the hotels the source site lists for it."""
    session.execute(delete(link_model))
    links = [
        {"property_id": property_ids[h["hotel_id"]], column: place_ids[place[id_key]]}
        for place in places
        for h in place["nearby_hotels"]
        if h["hotel_id"] in property_ids  # we only loaded some of the hotels
    ]
    if links:
        session.execute(insert(link_model).values(links))


def load_places(session: Session, property_ids: dict[int, int]) -> None:
    destination_ids = {d.name: d.id for d in session.scalars(select(Destination))}

    cafes = read_json(SCRAPED / "cafes_restaurants.json")
    rows = [
        {
            "external_id": c["cafe_id"],
            "destination_id": find_destination(c["city"], destination_ids),
            "name": c["name"],
            "facilities": c["facilities"],
            "email": c["email"],
            "phones": clean_phones(c["phones"]),
            "source_url": c["url"],
        }
        for c in cafes
    ]
    upsert(session, CafeRestaurant, rows, ["external_id"])
    cafe_ids = {c.external_id: c.id for c in session.scalars(select(CafeRestaurant))}
    replace_links(
        session, PropertyCafe, "cafe_id", cafes, "cafe_id", cafe_ids, property_ids
    )

    attractions = read_json(SCRAPED / "attractions.json")
    rows = [
        {
            "external_id": a["attraction_id"],
            "destination_id": find_destination(
                ATTRACTION_TOWN.get(a["attraction_id"])
                or f"{a['name']} {a['location']}",
                destination_ids,
            ),
            "name": a["name"],
            "description": a["description"],
            "source_url": a["url"],
        }
        for a in attractions
    ]
    upsert(session, Attraction, rows, ["external_id"])
    attraction_ids = {a.external_id: a.id for a in session.scalars(select(Attraction))}
    replace_links(
        session,
        PropertyAttraction,
        "attraction_id",
        attractions,
        "attraction_id",
        attraction_ids,
        property_ids,
    )


def load(session: Session) -> None:
    hotels = [read_json(p) for p in sorted(EXTRACTED.glob("*.json"))]

    destinations = read_json(DATA / "seed" / "destinations.json")
    upsert(session, Destination, destinations, ["name", "state"])

    amenities = [
        {"key": key, "label": key.replace("_", " ").capitalize()}
        for key in get_args(AmenityKey)
    ]
    upsert(session, Amenity, amenities, ["key"])

    # The database chose the ids, so read them back to fill the foreign keys.
    destination_ids = {
        (d.name, d.state): d.id for d in session.scalars(select(Destination))
    }
    amenity_ids = {a.key: a.id for a in session.scalars(select(Amenity))}

    # Checked by hand. A hotel we could not place for sure is not in the file.
    locations = {
        spot["external_id"]: spot
        for spot in read_json(DATA / "seed" / "hotel_locations.json")
    }

    # Columns that are named the same in the JSON and in the table.
    same_name = [
        "external_id", "name", "type", "price_band", "categories", "address",
        "email", "distances", "raw_facilities", "source_url",
    ]  # fmt: skip
    properties = [
        {column: h[column] for column in same_name}
        | {
            "destination_id": destination_ids[h["city"], h["state"]],
            "phones": clean_phones(h["phones"]),
            "lat": locations.get(h["external_id"], {}).get("lat"),
            "lng": locations.get(h["external_id"], {}).get("lng"),
        }
        for h in hotels
    ]
    upsert(session, Property, properties, ["external_id"])

    property_ids = {p.external_id: p.id for p in session.scalars(select(Property))}
    for hotel in hotels:
        property_id = property_ids[hotel["external_id"]]
        rows = [
            {
                "property_id": property_id,
                "amenity_id": amenity_ids[a["key"]],
                "status": a["status"],
                "evidence": a["evidence"],
                "source_url": hotel["source_url"],
            }
            for a in hotel["amenities"]
        ]
        replace_amenities(session, property_id, rows)

    load_places(session, property_ids)


def main() -> None:
    # One transaction: if any step fails, nothing is saved.
    with SessionLocal.begin() as session:
        load(session)
        for model in (
            Destination,
            Amenity,
            Property,
            PropertyAmenity,
            CafeRestaurant,
            Attraction,
            PropertyCafe,
            PropertyAttraction,
        ):
            count = session.scalar(select(func.count()).select_from(model))
            print(f"{model.__tablename__}: {count}")


if __name__ == "__main__":
    main()
