from datetime import date, timedelta

import pytest

from app.schemas.trip import Trip, TripState
from app.services.trip_state import apply_trip_update

# Future dates, so the tests don't expire.
START = date.today() + timedelta(days=30)
END = START + timedelta(days=2)


def update(state, changes=None, must=(), nice=(), remove=(), clear=()):
    """Call apply_trip_update, passing only what a test cares about."""
    return apply_trip_update(
        state, changes or {}, list(must), list(nice), list(remove), list(clear)
    )


def saved_trip() -> TripState:
    """A visitor who has already said where, when and how many."""
    return TripState(
        trip=Trip(location="Manali", start_date=START, end_date=END, guests=2)
    )


def test_adding_parking_keeps_the_rest():
    before = saved_trip()

    after = update(before, must=["parking"])

    assert after.trip.location == before.trip.location
    assert after.trip.start_date == before.trip.start_date
    assert after.trip.end_date == before.trip.end_date
    assert after.trip.guests == before.trip.guests
    assert "parking" in after.trip.must_have


# DONE(you): a test for a wish that moves from nice-to-have to must-have.


def test_move_nice_to_must():

    before = saved_trip()
    before.trip.nice_to_have = ["wifi"]
    after = update(before, must=["wifi"])

    assert "wifi" in after.trip.must_have
    assert "wifi" not in after.trip.nice_to_have


# TODO(you): a test for input that should be refused.
def test_start_date_in_past_raises():
    before = saved_trip()
    past_date = date.today() - timedelta(days=1)
    try:
        update(before, changes={"start_date": past_date.isoformat()})
        assert False, "Expected ValueError for start_date in the past"
    except ValueError as e:
        assert str(e) == "start_date is in the past"


def test_groups_set_the_number_of_guests():
    trip = update(saved_trip(), {"groups": [4, 4, 3]}).trip
    assert (trip.guests, trip.groups) == (11, [4, 4, 3])


def test_groups_that_do_not_add_up_are_refused():
    with pytest.raises(ValueError, match="add up to 8 people, not 10"):
        update(saved_trip(), {"groups": [4, 4], "guests": 10})


def test_only_a_new_number_of_guests_clears_the_groups():
    before = update(saved_trip(), {"groups": [4, 4]})
    assert update(before, {"guests": 8}).trip.groups == [4, 4]
    assert update(before, {"guests": 9}).trip.groups is None
    assert update(before, clear=["guests"]).trip.groups is None


def test_clearing_the_budget_clears_what_it_was_for():
    before = update(saved_trip(), {"budget_max": 3000, "budget_for": "group"})
    assert update(before, clear=["budget_max"]).trip.budget_for is None


def add_places(state, *places, remove=()):
    return apply_trip_update(state, {}, [], [], list(remove), [], list(places))


def test_places_to_see_are_added_once_and_can_be_removed():
    state = add_places(saved_trip(), "Solang Valley", "Hadimba Temple")
    state = add_places(state, "solang valley", remove=["hadimba temple"])
    assert state.trip.places_to_see == ["solang valley"]


def test_too_many_places_to_see_are_refused():
    with pytest.raises(ValueError, match="places to see"):
        add_places(saved_trip(), *"abcdef")
