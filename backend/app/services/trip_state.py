"""Rules for changing the trip state. No Agno imports."""

from datetime import date

from app.config import settings
from app.schemas.trip import InferredFact, Trip, TripState

REQUIRED = ("location", "start_date", "end_date", "guests")
LISTS = ("must_have", "nice_to_have", "places_to_see")


def apply_trip_update(
    state: TripState,
    changes: dict,
    add_must_have: list[str],
    add_nice_to_have: list[str],
    remove: list[str],
    clear: list[str],
    add_places: list[str] | None = None,
) -> TripState:
    """Return a new state with only these changes. Raises ValueError if invalid."""
    trip = state.trip.model_dump()

    # Checked here, not in the model: a saved trip whose date has since passed
    # must still load.
    new_start = changes.get("start_date")
    if new_start and date.fromisoformat(new_start) < date.today():
        raise ValueError("start_date is in the past")

    # None means "not mentioned", so the old value stays.
    trip.update({key: value for key, value in changes.items() if value is not None})

    # The groups decide the number of guests, so the two can never disagree.
    groups, guests = changes.get("groups"), changes.get("guests")
    if groups:
        if guests and guests != sum(groups):
            raise ValueError(f"groups add up to {sum(groups)} people, not {guests}")
        trip["guests"] = sum(groups)
    elif trip["groups"] and trip["guests"] != sum(trip["groups"]):
        trip["groups"] = None

    # The trip moved to on or after the old end date: ask for a new one.
    if new_start and not changes.get("end_date") and trip["end_date"]:
        if trip["end_date"] <= date.fromisoformat(new_start):
            trip["end_date"] = None

    # Emptying a value has to be asked for by name.
    for field in clear:
        if field in trip and field not in LISTS:
            trip[field] = None
    if "guests" in clear:
        trip["groups"] = None
    if "budget_max" in clear:
        trip["budget_for"] = None

    new_must = {item.strip().lower() for item in add_must_have}
    new_nice = {item.strip().lower() for item in add_nice_to_have}
    gone = {item.strip().lower() for item in remove}
    # A wish lives in one list only, and the latest message decides which.
    trip["must_have"] = sorted((set(trip["must_have"]) | new_must) - new_nice - gone)
    trip["nice_to_have"] = sorted(
        (set(trip["nice_to_have"]) | new_nice) - new_must - gone
    )

    # Kept in their order and spelling, as they are looked up on a map by name.
    places = {p.strip().lower(): p.strip() for p in trip["places_to_see"]}
    places |= {p.strip().lower(): p.strip() for p in add_places or []}
    trip["places_to_see"] = [p for key, p in places.items() if key not in gone]
    if len(trip["places_to_see"]) > settings.max_sights:
        raise ValueError(
            f"a trip holds {settings.max_sights} places to see. Ask which matter most"
        )

    # model_validate runs the field limits and the date check again.
    return state.model_copy(update={"trip": Trip.model_validate(trip)})


def save_stated(state: TripState, key: str, value: str) -> TripState:
    new = state.model_copy(deep=True)
    new.traveller.stated[key] = value
    new.traveller.inferred.pop(key, None)  # what they said beats a guess
    return new


def save_inferred(state: TripState, key: str, fact: InferredFact) -> TripState:
    new = state.model_copy(deep=True)
    if key not in new.traveller.stated:
        new.traveller.inferred[key] = fact
    return new


def missing_required(state: TripState) -> list[str]:
    return [field for field in REQUIRED if getattr(state.trip, field) is None]
