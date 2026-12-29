"""Tests for the search tool and the trip rules it relies on. No LLM or database."""

import json

from agno.run import RunContext
from agno.tools.function import Function, FunctionCall
import pytest

from app.config import settings
from app.schemas.search import Place, PropertyResult, RoomPick
from app.services.geocoding import MapDown
from app.tools import search_properties as tool
from app.tools.update_trip_request import update_trip_request

TRIP = {
    "location": "Kullu",
    "start_date": "2030-01-10",
    "end_date": "2030-01-12",
    "guests": 2,
    "must_have": ["parking"],
    "nice_to_have": ["quiet"],
    "budget_max": 3000,
}


def context(**changes):
    return RunContext(
        run_id="t", session_id="t", session_state={"trip": TRIP | changes}
    )


@pytest.fixture
def searched(monkeypatch):
    """Replace the search. Holds the filters it got and the results to give."""
    calls = {"filters": None, "results": [], "lowest": [], "near_misses": []}

    def fake(session, filters):
        calls["filters"] = filters
        return calls["results"]

    monkeypatch.setattr(tool, "search_with_relaxation", fake)
    monkeypatch.setattr(tool, "near_misses", lambda *args: calls["near_misses"])
    monkeypatch.setattr(tool, "lowest_prices", lambda *args: calls["lowest"])
    monkeypatch.setattr(tool, "has_hotels", lambda session, name: True)
    monkeypatch.setattr(tool, "largest_room", lambda session: 4)
    monkeypatch.setattr(tool, "is_known_destination", lambda session, name: True)
    return calls


def test_every_trip_detail_reaches_the_search(searched):
    tool.search_properties(context())
    assert searched["filters"].model_dump(mode="json") == {
        "destination": "Kullu",
        "check_in": "2030-01-10",
        "check_out": "2030-01-12",
        "guests": 2,
        "groups": [],
        "must_have": ["parking"],
        "nice_to_have": ["quiet"],
        "budget_max": "3000.0",
        "budget_for": "room",
        "radius_km": None,
        "origin": None,
    }


@pytest.mark.parametrize("field", ["location", "start_date", "end_date", "guests"])
def test_does_not_search_until_the_trip_is_complete(searched, field):
    reply = tool.search_properties(context(**{field: None}))
    assert field in reply
    assert searched["filters"] is None


def place_found(name="Hut"):
    return PropertyResult(
        property_id=1,
        name=name,
        destination="Manali",
        distance_km=33.456,
        town_km=34,
        type="hut",
        price_band=None,
        room_name="Double",
        rooms=[RoomPick(name="Double", count=1, price_per_night=3000)],
        total_price=6000,
        is_synthetic=True,
        amenities={"parking": "yes", "quiet": "unknown"},
        facilities=["Kitchenette"],
        phones=["01902-000000"],
        email="hut@example.com",
    )


def test_only_the_best_places_are_returned(searched, monkeypatch):
    monkeypatch.setattr(settings, "max_places", 2)
    searched["results"] = [place_found(name) for name in ("A", "B", "C")]
    places = json.loads(tool.search_properties(context()))
    assert [place["name"] for place in places] == ["A", "B"]


def test_results_carry_a_disclaimer_about_the_original_request(searched):
    searched["results"] = [place_found()]
    [place] = json.loads(tool.search_properties(context()))
    assert place["name"] == "Hut"
    assert (place["nights"], place["price_per_night"]) == (2, 3000)
    assert "searched_near" not in place
    assert (place["distance_km"], place["distance_to"]) == (33.5, "hotel")
    assert "town_km" not in place
    assert place["facilities"] == ["Kitchenette"]
    assert place["phones"] == ["01902-000000"]
    assert place["budget_check"] == "within budget of 3000 per night"
    assert "nearby: Manali" in place["disclaimer"]
    assert "not confirmed: quiet" in place["disclaimer"]


@pytest.mark.parametrize(
    ("trip", "asks_split", "asks_budget"),
    [
        ({"guests": 6}, True, True),
        ({"guests": 6, "budget_max": None}, True, False),
        ({"guests": 6, "groups": [6]}, False, True),
        ({"guests": 6, "budget_for": "room"}, True, False),
        ({"guests": 4, "groups": [2, 2]}, False, True),
    ],
)
def test_asks_about_a_group_before_searching(searched, trip, asks_split, asks_budget):
    reply = tool.search_properties(context(**trip))
    assert reply.startswith("Not searched yet")
    assert ("how they split up" in reply) == asks_split
    assert ("for the whole group" in reply) == asks_budget
    assert searched["filters"] is None


@pytest.mark.parametrize("trip", [{"guests": 4}, {"guests": 4, "groups": [4]}])
def test_one_room_needs_no_questions(searched, trip):
    tool.search_properties(context(**trip))
    assert searched["filters"].groups == []


@pytest.mark.parametrize(
    ("budget_for", "check"),
    [
        ("room", "each room is within budget of 3000 per night"),
        ("group", "all rooms together are within budget of 3000 per night"),
    ],
)
def test_a_group_search_says_what_the_budget_covers(searched, budget_for, check):
    searched["results"] = [place_found()]
    trip = {"guests": 6, "groups": [4, 2], "budget_for": budget_for}
    [place] = json.loads(tool.search_properties(context(**trip)))
    assert searched["filters"].groups == [4, 2]
    assert place["budget_check"] == check


def test_a_group_no_hotel_can_take_is_told_so(searched):
    trip = {"guests": 30, "groups": [30], "budget_for": "room"}
    reply = tool.search_properties(context(**trip))
    assert reply.startswith("No single hotel in Kullu")


def test_an_unknown_place_is_looked_up_on_the_map(searched, monkeypatch):
    kasol = Place(name="Kasol", district="Kullu", lat=32.01, lng=77.32)
    monkeypatch.setattr(tool, "is_known_destination", lambda session, name: False)
    monkeypatch.setattr(tool, "find_place", lambda name: kasol)
    searched["results"] = [place_found()]
    [place] = json.loads(tool.search_properties(context(location="Kasol, Kullu")))
    assert searched["filters"].destination == "Kasol"
    assert searched["filters"].origin == kasol
    assert place["searched_near"] == "Kasol, Kullu"


def test_hotels_are_measured_to_the_places_they_want_to_see(searched, monkeypatch):
    here = Place(name="Kullu", district="Kullu", lat=31.96, lng=77.11)
    sight = Place(name="Solang", district="Kullu", lat=32.3, lng=77.1)
    monkeypatch.setattr(
        tool, "town_centre", lambda session, name: here if name == "Kullu" else None
    )
    monkeypatch.setattr(
        tool, "find_sight", lambda name, near: sight if name == "Solang" else None
    )
    searched["results"] = [place_found()]
    reply = tool.search_properties(context(places_to_see=["Solang", "Taj Mahal"]))
    note, places = reply.split("\n", 1)
    assert "not measured: Taj Mahal" in note
    [place] = json.loads(places)
    assert list(place["km_to_places"]) == ["Solang, Kullu"]
    assert "lat" not in place


def test_a_map_that_is_down_does_not_stop_the_search(searched, monkeypatch):
    def down(name, near):
        raise MapDown

    monkeypatch.setattr(tool, "find_sight", down)
    monkeypatch.setattr(tool, "town_centre", lambda session, name: None)
    searched["results"] = [place_found()]
    reply = tool.search_properties(context(places_to_see=["Solang"]))
    assert "map is not answering" in reply and "Hut" in reply


def test_a_place_not_on_the_map_is_not_called_unavailable(searched, monkeypatch):
    monkeypatch.setattr(tool, "is_known_destination", lambda session, name: False)
    monkeypatch.setattr(tool, "find_place", lambda name: None)
    monkeypatch.setattr(tool, "towns_with_hotels", lambda session: ["Manali"])
    reply = tool.search_properties(context(location="Asdfgh"))
    assert "could not find Asdfgh" in reply and "Manali" in reply
    assert searched["filters"] is None


def test_nothing_found_is_a_sentence_not_an_empty_list(searched):
    assert tool.search_properties(context()).startswith("No hotels found")


def test_no_hotels_in_a_town_is_not_called_full(searched, monkeypatch):
    monkeypatch.setattr(tool, "has_hotels", lambda session, name: False)
    reply = tool.search_properties(context())
    assert reply.startswith("We have no hotels in Kullu itself, on any dates.")
    assert "Suggest a different destination." in reply  # and not other dates

    searched["results"] = [place_found()]
    note, places = tool.search_properties(context()).split("\n")
    assert note.startswith("We have no hotels in Kullu itself")
    assert json.loads(places)[0]["name"] == "Hut"


@pytest.mark.parametrize(
    ("trip", "check"),
    [
        ({"budget_max": 2600}, "OVER the budget of 2600 by 400 per night"),
        (
            {"budget_max": 2600, "groups": [1, 1], "budget_for": "group"},
            "OVER the budget of 2600 by 400 per night for all the rooms",
        ),
    ],
)
def test_near_misses_say_how_far_over_budget_they_are(searched, trip, check):
    searched["near_misses"] = [place_found()]
    reply, places = tool.search_properties(context(**trip)).split("\n")
    assert reply.startswith("Nothing fits the budget")
    [place] = json.loads(places)
    assert place["budget_check"] == check
    assert place["facilities"] == ["Kitchenette"]


@pytest.mark.parametrize(
    ("trip", "price"),
    [
        ({}, "3000 per night in Manali"),
        ({"groups": [1, 1], "budget_for": "room"}, "3000 per night per room in"),
        ({"groups": [1, 1], "budget_for": "group"}, "3000 per night for all the rooms"),
    ],
)
def test_the_lowest_price_is_given_without_the_hotel(searched, trip, price):
    searched["lowest"] = [place_found()]
    reply = tool.search_properties(context(budget_max=1000, **trip))
    assert "close to the budget of 1000" in reply
    assert f"The lowest price for this trip is {price}" in reply
    assert "not confirmed: quiet; demo price" in reply
    assert "Hut" not in reply
    assert "Kitchenette" not in reply and "hut@example.com" not in reply


def test_a_higher_budget_is_suggested_only_if_it_would_help(searched):
    assert "budget is not the reason" in tool.search_properties(context())
    assert "budget" not in tool.search_properties(context(budget_max=None))


@pytest.mark.parametrize(
    ("need", "status"), [("wifi", "success"), ("pet_friendly", "failure")]
)
def test_only_known_amenities_can_be_must_haves(need, status):
    function = Function.from_callable(update_trip_request)
    function._run_context = context()
    call = FunctionCall(function=function, arguments={"add_must_have": [need]})
    assert call.execute().status == status
