from datetime import date, timedelta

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
