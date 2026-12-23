"""Generate demo room types and nightly availability. Every row is synthetic.

Run from backend/:  uv run python -m ingestion.synthetic_availability
"""

from datetime import date, timedelta
from decimal import Decimal
from itertools import batched
import random

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Availability, Property, RoomType
from app.db.session import SessionLocal
from ingestion.load_domain import upsert

DAYS = 180
# Price of a double room per night, in rupees, by price band.
BASE_PRICE = {"budget": 1500, "mid": 3000, "premium": 5500}


def room_types_for(prop: Property) -> list[dict]:
    """Every property has a double. Two in three also have a family room."""
    base = BASE_PRICE[prop.price_band or "mid"]
    rooms = [("Double", 2, base)]
    if prop.external_id % 3 != 0:
        rooms.append(("Family Room", 4, base * 8 // 5))
    return [
        {
            "property_id": prop.id,
            "name": name,
            "rate_plan": "standard",
            "capacity": capacity,
            "base_price": price,
        }
        for name, capacity, price in rooms
    ]


def nights_for(room: RoomType, start: date) -> list[dict]:
    """One row per night, with weekend and holiday price rises and sold-out nights."""
    rows = []
    for offset in range(DAYS):
        day = start + timedelta(days=offset)
        # Seeded by room and date, so a date keeps its numbers on any later run.
        rng = random.Random(f"{room.property_id}-{room.name}-{day}")
        holiday = (day.month, day.day) >= (12, 24) or (day.month, day.day) <= (1, 1)
        price = room.base_price
        if day.weekday() in (4, 5):  # Friday and Saturday nights
            price *= Decimal("1.2")
        if holiday:
            price *= Decimal("1.4")
        sold_out = rng.random() < (0.3 if holiday else 0.1)
        rows.append(
            {
                "room_type_id": room.id,
                "date": day,
                "price": price.quantize(Decimal("1")),
                "units_left": 0 if sold_out else rng.randint(1, 4),
                "is_synthetic": True,
            }
        )
    return rows


def generate(session: Session) -> None:
    rooms = [
        room
        for prop in session.scalars(select(Property).order_by(Property.external_id))
        for room in room_types_for(prop)
    ]
    upsert(session, RoomType, rooms, ["property_id", "name", "rate_plan"])

    nights = []
    for room in session.scalars(select(RoomType)):
        nights += nights_for(room, date.today())

    # Postgres limits the values in one statement, so send the rows in batches.
    for batch in batched(nights, 5000):
        upsert(session, Availability, list(batch), ["room_type_id", "date"])


def main() -> None:
    with SessionLocal.begin() as session:
        generate(session)
        for model in (RoomType, Availability):
            count = session.scalar(select(func.count()).select_from(model))
            print(f"{model.__tablename__}: {count}")


if __name__ == "__main__":
    main()
