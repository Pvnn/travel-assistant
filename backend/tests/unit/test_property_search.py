"""Tests for the search query."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.db.models import (
    Amenity,
    Availability,
    Destination,
    Property,
    PropertyAmenity,
    RoomType,
)
from app.schemas.search import SearchFilters
from app.services.property_search import has_hotels, search_properties

CHECK_IN = date(2030, 1, 10)


def add_property(session, name, amenities=(), destination_id=9000):
    prop = Property(destination_id=destination_id, name=name, type="hotel")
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


def add_group_hotel(session, doubles=(4, 4), families=(4, 4)):
    prop = add_property(session, "Big")
    add_room(session, prop, units=doubles, price=1000)
    add_room(session, prop, units=families, price=1600, capacity=4, name="Family Room")


def test_a_group_gets_several_rooms_with_one_total(session):
    add_group_hotel(session)
    [result] = search(session, guests=10, groups=[10])
    assert result.room_name == "1 × Double, 2 × Family Room"
    assert result.total_price == 2 * (1000 + 2 * 1600)
    assert [(r.count, r.price_per_night) for r in result.rooms] == [
        (1, 1000),
        (2, 1600),
    ]


def test_the_night_with_fewest_rooms_decides(session):
    add_group_hotel(session, doubles=(4, 0), families=(4, 2))
    assert names(search(session, guests=8, groups=[8])) == ["Big"]
    assert search(session, guests=10, groups=[10]) == []


def test_budget_for_each_room_or_for_the_group(session):
    """The cheapest rooms for 8 are 2 family rooms: 1600 each, 3200 together."""
    add_group_hotel(session)
    group = {"guests": 8, "groups": [8]}
    assert search(session, **group, budget_max=3199, budget_for="group") == []
    assert search(session, **group, budget_max=3200, budget_for="group")
    [result] = search(session, **group, budget_max=1599, budget_for="room")
    assert result.room_name == "4 × Double"


def test_results_carry_the_hotels_own_details(session):
    prop = add_property(session, "Open")
    prop.raw_facilities = ["Open Air Café"]
    prop.phones = ["01902-000000"]
    prop.email = "open@example.com"
    add_room(session, prop)
    add_room(session, add_property(session, "Unlisted"), price=2000)
    listed, unlisted = search(session)
    assert listed.facilities == ["Open Air Café"]
    assert (listed.phones, listed.email) == (["01902-000000"], "open@example.com")
    assert (unlisted.facilities, unlisted.phones, unlisted.email) == ([], [], None)


def test_distance_is_to_the_hotel_but_the_order_is_by_town(session):
    centre = session.get(Destination, 9000)
    far = add_property(session, "Far side")
    far.lat, far.lng = float(centre.lat) + 0.09, centre.lng  # about 10 km north
    add_room(session, far, price=1000)
    add_room(session, add_property(session, "Unplaced"), price=2000)
    first, second = search(session, radius_km=15)
    assert (first.name, first.distance_to) == ("Far side", "hotel")
    assert first.distance_km == pytest.approx(10, abs=0.1)
    assert (second.distance_km, second.distance_to) == (0, "town centre")


def test_a_full_town_still_has_hotels(session):
    assert not has_hotels(session, "testville")
    add_room(session, add_property(session, "Full"), units=(0, 0))
    assert has_hotels(session, "testville")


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
