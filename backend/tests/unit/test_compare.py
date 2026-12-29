"""Tests for what sets hotels apart. No database needed."""

import pytest

from app.schemas.search import Place, PropertyResult
from app.services.compare import compare, km_between

NORTH = Place(name="North", district="Kullu", lat=32.1, lng=77)
SOUTH = Place(name="South", district="Kullu", lat=31.9, lng=77)


def hotel(price=1000, facilities=0, lat=32.0, distance_to="hotel"):
    return PropertyResult(
        property_id=1,
        name="Hotel",
        destination="Kullu",
        distance_km=0,
        distance_to=distance_to,
        lat=lat,
        lng=77,
        type="hotel",
        price_band=None,
        room_name="Double",
        total_price=price,
        is_synthetic=True,
        facility_count=facilities,
        amenities={},
    )


def titles(results, sights=()):
    return [found["stands_out"] for found in compare(results, list(sights))]


def test_distance():
    assert km_between(NORTH, SOUTH) == pytest.approx(22.2, abs=0.1)


def test_each_title_goes_to_the_best_hotel():
    results = [hotel(1000, 2, lat=31.95), hotel(2000, 5, lat=32.09)]
    assert titles(results, [NORTH]) == [
        ["cheapest"],
        ["most facilities", "nearest to North, Kullu"],
    ]


def test_a_tie_is_shared_and_says_so():
    first, second, third = titles([hotel(1000), hotel(1000), hotel(2000)])
    assert first == second == ["tied for cheapest", "tied for most facilities"]
    assert third == ["tied for most facilities"]


def test_one_hotel_has_nothing_to_stand_out_from():
    assert titles([hotel()], [NORTH]) == [[]]


def test_nearest_to_all_places_together():
    results = [hotel(lat=32.05), hotel(lat=32.2)]
    nearest = "nearest to all their places together"
    assert nearest in titles(results, [NORTH, SOUTH])[0]


def test_a_hotel_we_cannot_place_is_never_called_nearest():
    results = [hotel(1, 1, 32.1, "town centre"), hotel(2, 0, 31.95)]
    [first, second] = compare(results, [NORTH])
    assert first["km_to_places"] == {
        "North, Kullu": "0.0 km from the centre of Kullu, not from the hotel"
    }
    assert second["km_to_places"] == {"North, Kullu": "16.7 km"}
    assert first["stands_out"] == ["cheapest", "most facilities"]
    assert second["stands_out"] == ["nearest to North, Kullu"]
