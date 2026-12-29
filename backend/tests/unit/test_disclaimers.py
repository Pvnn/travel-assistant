"""Tests for the disclaimer text. No database needed."""

from app.schemas.search import PropertyResult, SearchFilters
from app.services.disclaimers import disclaimer

ASKED = SearchFilters(
    destination="kullu", check_in="2030-01-10", check_out="2030-01-12"
)


def result(destination="Kullu", distance_km=0, **amenities):
    return PropertyResult(
        property_id=1,
        name="Hotel",
        destination=destination,
        distance_km=distance_km,
        type="hotel",
        price_band=None,
        room_name="Double",
        total_price=2000,
        is_synthetic=True,
        amenities=amenities,
    )


def test_exact_match_has_no_disclaimer():
    assert disclaimer(ASKED, result(parking="yes")) == ""


def test_no_and_unknown_are_worded_differently():
    found = result(parking="yes", heater="no", hot_water="unknown", wifi="unknown")
    assert disclaimer(ASKED, found) == "missing: heater; not confirmed: hot water, wifi"


def test_nearby_names_the_place_and_distance():
    assert disclaimer(ASKED, result("Manali", 33.4)) == (
        "nearby: Manali, about 33 km from kullu in a straight line"
    )


def test_nearby_says_when_the_distance_is_only_to_the_town():
    found = result("Manali", 33.4)
    found.distance_to = "town centre"
    assert disclaimer(ASKED, found).endswith("in a straight line to the town centre")
