"""Tests for the search query."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Amenity,
    Availability,
    Destination,
    Property,
    PropertyAmenity,
    RoomType,
)
from app.db.session import engine
from app.schemas.search import SearchFilters
from app.services.property_search import search_properties

CHECK_IN = date(2030, 1, 10)


@pytest.fixture
def session():
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection) as session:
            session.add(
                Destination(id=9000, name="Testville", state="HP", lat=31, lng=77)
            )
            session.flush()
            yield session
        transaction.rollback()


def add_property(session, name, amenities=()):
    prop = Property(destination_id=9000, name=name, type="hotel")
    session.add(prop)
    session.flush()
    for key in amenities:
        amenity_id = session.scalar(select(Amenity.id).where(Amenity.key == key))
        session.add(
            PropertyAmenity(property_id=prop.id, amenity_id=amenity_id, status="yes")
        )
    return prop


def add_room(
    session, prop, units=(1, 1), price=1000, capacity=2, name="Double", plan="standard"
):
    """units has one entry per night from CHECK_IN. None means no row for it."""
    room = RoomType(
        property_id=prop.id,
        name=name,
        rate_plan=plan,
        capacity=capacity,
        base_price=price,
    )
    session.add(room)
    session.flush()
    for offset, left in enumerate(units):
        if left is not None:
            night = CHECK_IN + timedelta(days=offset)
            session.add(
                Availability(
                    room_type_id=room.id, date=night, price=price, units_left=left
                )
            )
    session.flush()


def search(session, nights=2, **filters):
    return search_properties(
        session,
        SearchFilters(
            destination="testville",
            check_in=CHECK_IN,
            check_out=CHECK_IN + timedelta(days=nights),
            **filters,
        ),
    )


def names(results):
    return [r.name for r in results]


def test_room_free_every_night_is_found(session):
    add_room(session, add_property(session, "Open"))
    [result] = search(session)
    assert (result.name, result.total_price, result.is_synthetic) == (
        "Open",
        2000,
        True,
    )


@pytest.mark.parametrize("units", [(1, 0), (1, None)], ids=["sold out", "no row"])
def test_one_unavailable_night_excludes_the_room(session, units):
    add_room(session, add_property(session, "Full"), units=units)
    assert search(session) == []


def test_check_out_night_is_not_needed(session):
    add_room(session, add_property(session, "Open"), units=(1, 1, 0))
    assert names(search(session)) == ["Open"]


def test_room_must_hold_all_guests(session):
    add_room(session, add_property(session, "Small"), capacity=2)
    assert search(session, guests=3) == []


def test_package_rates_are_ignored(session):
    add_room(session, add_property(session, "Package"), plan="package_nye")
    assert search(session) == []


def test_one_result_per_property_with_its_cheapest_room(session):
    prop = add_property(session, "Two rooms")
    add_room(session, prop, price=3000, name="Suite")
    add_room(session, prop, price=1000, name="Double")
    [result] = search(session)
    assert (result.room_name, result.total_price) == ("Double", 2000)


def test_budget_is_per_night(session):
    add_room(session, add_property(session, "Cheap"), price=1000)
    add_room(session, add_property(session, "Dear"), price=2000)
    assert names(search(session, budget_max=1500)) == ["Cheap"]


def test_must_have_excludes_unknown(session):
    add_room(session, add_property(session, "Parks", ["parking", "wifi"]))
    add_room(session, add_property(session, "Only wifi", ["wifi"]))
    add_room(session, add_property(session, "Unknown"))
    assert names(search(session, must_have=["parking", "wifi"])) == ["Parks"]


def test_nice_to_have_ranks_and_reports_unknown(session):
    add_room(session, add_property(session, "Cheap"), price=1000)
    add_room(session, add_property(session, "Heated", ["heater"]), price=2000)
    results = search(session, nice_to_have=["heater"])
    assert names(results) == ["Heated", "Cheap"]
    assert results[1].amenities == {"heater": "unknown"}
