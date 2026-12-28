"""Tests for what is offered when nothing matches."""

from datetime import timedelta

import pytest
from test_property_search import CHECK_IN, add_property, add_room, names

from app.config import settings
from app.db.models import Destination
from app.schemas.search import Place, SearchFilters
from app.services.relaxation import search_with_relaxation


@pytest.fixture
def places(session, monkeypatch):
    """Testville is at lat 31. One degree of latitude is about 111 km."""
    monkeypatch.setattr(settings, "nearby_km", 50)  # whatever .env says
    session.add_all(
        [
            Destination(id=9001, name="Nearville", state="HP", lat=31.3, lng=77),
            Destination(id=9002, name="Farville", state="HP", lat=32, lng=77),
        ]
    )
    session.flush()


def search(session, **filters):
    return search_with_relaxation(
        session,
        SearchFilters(
            destination="testville",
            check_in=CHECK_IN,
            check_out=CHECK_IN + timedelta(days=2),
            **filters,
        ),
    )


def test_exact_match_is_not_relaxed(session, places):
    add_room(session, add_property(session, "Parks", ["parking"]))
    add_room(session, add_property(session, "Bare"))
    add_room(session, add_property(session, "Near", ["parking"], 9001))
    assert names(search(session, must_have=["parking"])) == ["Parks"]


def test_drops_only_one_must_have_and_reports_it(session, places):
    add_room(session, add_property(session, "Parks", ["parking"]))
    add_room(session, add_property(session, "Wifi", ["wifi"]))
    add_room(session, add_property(session, "Bare"))
    results = search(session, must_have=["parking", "wifi"])
    assert {r.name: r.amenities for r in results} == {
        "Parks": {"parking": "yes", "wifi": "unknown"},
        "Wifi": {"parking": "unknown", "wifi": "yes"},
    }


def test_dropping_an_amenity_comes_before_nearby(session, places):
    add_room(session, add_property(session, "Bare"))
    add_room(session, add_property(session, "Near", ["parking"], 9001))
    assert names(search(session, must_have=["parking"])) == ["Bare"]


def test_nearby_keeps_must_haves_and_respects_the_radius(session, places):
    add_room(session, add_property(session, "Near", ["parking"], 9001))
    add_room(session, add_property(session, "Near bare", (), 9001))
    add_room(session, add_property(session, "Far", ["parking"], 9002))
    [result] = search(session, must_have=["parking"])
    assert (result.name, result.destination) == ("Near", "Nearville")
    assert result.distance_km == pytest.approx(33.4, abs=0.1)


def test_nearby_drops_a_must_have_only_as_a_last_step(session, places):
    add_room(session, add_property(session, "Near bare", (), 9001))
    [result] = search(session, must_have=["parking"])
    assert result.amenities == {"parking": "unknown"}
    add_room(session, add_property(session, "Near", ["parking"], 9001))
    assert names(search(session, must_have=["parking"])) == ["Near"]


def test_nearby_results_are_closest_first(session, places):
    session.add(Destination(id=9003, name="Closer", state="HP", lat=31.1, lng=77))
    session.flush()
    add_room(session, add_property(session, "Near cheap", (), 9001), price=1000)
    add_room(session, add_property(session, "Closer dear", (), 9003), price=5000)
    assert names(search(session)) == ["Closer dear", "Near cheap"]


def test_a_looked_up_place_finds_hotels_around_it(session, places):
    add_room(session, add_property(session, "Near", (), 9001))
    add_room(session, add_property(session, "Far", (), 9002))
    filters = SearchFilters(
        destination="Hamlet",
        check_in=CHECK_IN,
        check_out=CHECK_IN + timedelta(days=2),
        origin=Place(name="Hamlet", district="X", lat=31.2, lng=77),
    )
    [result] = search_with_relaxation(session, filters)
    assert result.name == "Near"
    assert result.distance_km == pytest.approx(11.1, abs=0.1)


def test_nearby_must_hold_the_whole_group(session, places):
    add_room(session, add_property(session, "Here"), units=(1, 1))
    add_room(session, add_property(session, "Near small", (), 9001), units=(2, 2))
    add_room(session, add_property(session, "Near big", (), 9001), units=(3, 3))
    assert names(search(session, guests=6, groups=[2, 2, 2])) == ["Near big"]


def test_property_coordinates_beat_the_destination_centre(session, places):
    prop = add_property(session, "Edge", (), 9002)
    prop.lat, prop.lng = 31.1, 77
    add_room(session, prop)
    [result] = search(session)
    assert result.distance_km == pytest.approx(11.1, abs=0.1)


def test_budget_and_guests_are_never_relaxed(session, places):
    add_room(session, add_property(session, "Dear"), price=5000, capacity=4)
    add_room(session, add_property(session, "Small", (), 9001), price=1000)
    assert search(session, budget_max=1500, guests=4) == []


def test_unknown_destination_finds_nothing(session):
    filters = SearchFilters(
        destination="Atlantis",
        check_in=CHECK_IN,
        check_out=CHECK_IN + timedelta(days=2),
    )
    assert search_with_relaxation(session, filters) == []
