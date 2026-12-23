"""Load destinations, amenities and hotels into Postgres"""

import json
from pathlib import Path
from typing import get_args

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import Amenity, Base, Destination, Property, PropertyAmenity
from app.db.session import SessionLocal
from ingestion.extract.hotels import AmenityKey

DATA = Path(__file__).resolve().parents[1] / "data"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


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


def load(session: Session) -> None:
    hotels = [read_json(p) for p in sorted((DATA / "extracted").glob("*.json"))]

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

    # Columns that are named the same in the JSON and in the table.
    same_name = [
        "external_id", "name", "type", "price_band", "categories", "address",
        "email", "phones", "distances", "raw_facilities", "source_url",
    ]  # fmt: skip
    properties = [
        {column: h[column] for column in same_name}
        | {"destination_id": destination_ids[h["city"], h["state"]]}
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


def main() -> None:
    # One transaction: if any step fails, nothing is saved.
    with SessionLocal.begin() as session:
        load(session)
        for model in (Destination, Amenity, Property, PropertyAmenity):
            count = session.scalar(select(func.count()).select_from(model))
            print(f"{model.__tablename__}: {count}")


if __name__ == "__main__":
    main()
