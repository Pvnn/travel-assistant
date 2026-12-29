"""Tests for looking up a place. No network calls."""

import httpx
import pytest

from app.schemas.search import Place
from app.services import geocoding


def match(name, category="place", state="Himachal Pradesh", kind="village"):
    return {
        "name": name,
        "category": category,
        "type": kind,
        "lat": "32.01",
        "lon": "77.31",
        "address": {"state": state, "state_district": "Kullu"},
    }


@pytest.fixture
def online(monkeypatch):
    """Replace the network. Holds the matches to answer with and counts the calls."""
    calls = {"count": 0, "matches": [], "status": 200}

    def fake(url, **options):
        calls["count"] += 1
        calls["params"] = options["params"]
        request = httpx.Request("GET", url)
        return httpx.Response(calls["status"], json=calls["matches"], request=request)

    monkeypatch.setattr(geocoding.httpx, "get", fake)
    monkeypatch.setattr(geocoding.time, "sleep", lambda seconds: None)
    for lookup in (geocoding._look_up, geocoding._look_up_sight):
        lookup.cache_clear()
    yield calls
    for lookup in (geocoding._look_up, geocoding._look_up_sight):
        lookup.cache_clear()


def test_takes_the_first_town_in_himachal(online):
    online["matches"] = [
        match("Kasol Road", category="highway"),
        match("Kasol", state="Punjab"),
        match("Kasol"),
    ]
    place = geocoding.find_place("Kasol")
    assert (place.name, place.district, place.lat) == ("Kasol", "Kullu", 32.01)


def test_no_match_is_none(online):
    assert geocoding.find_place("asdfgh") is None


def test_answers_are_kept(online):
    online["matches"] = [match("Kasol")]
    geocoding.find_place("Kasol")
    geocoding.find_place("kasol")
    assert online["count"] == 1


def test_a_failure_is_none_and_is_tried_again(online):
    online["status"] = 503
    assert geocoding.find_place("Kasol") is None
    online.update(status=200, matches=[match("Kasol")])
    assert geocoding.find_place("Kasol").name == "Kasol"


MANALI = Place(name="Manali", district="Kullu", lat=32.2, lng=77.2)


def test_a_sight_is_not_a_road_or_a_hotel(online):
    online["matches"] = [
        match("Hadimba Road", "highway", kind="residential"),
        match("Hadimba Cottages", "tourism", kind="hotel"),
        match("Hadimba Devi Temple", "amenity", kind="place_of_worship"),
    ]
    found = geocoding.find_sight("Hadimba Temple", MANALI)
    assert found.name == "Hadimba Devi Temple"


def test_a_sight_is_only_looked_for_around_the_trip(online):
    assert geocoding.find_sight("Cricket stadium", MANALI) is None
    assert online["params"]["bounded"] == 1
    box = [float(edge) for edge in online["params"]["viewbox"].split(",")]
    assert box == pytest.approx([76.7, 32.7, 77.7, 31.7])


def test_a_map_that_is_down_is_not_a_missing_sight(online):
    online["status"] = 503
    with pytest.raises(geocoding.MapDown):
        geocoding.find_sight("Solang Valley", MANALI)
