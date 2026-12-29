"""Tools that save to the session state. The model reads the docstrings."""

from typing import Literal

from agno.run import RunContext

from app.schemas.search import AmenityKey
from app.schemas.trip import InferredFact, TripState
from app.services import trip_state


def _load(run_context: RunContext) -> TripState:
    return TripState.model_validate(run_context.session_state or {})


def _save(run_context: RunContext, state: TripState) -> None:
    if run_context.session_state is None:
        run_context.session_state = {}
    run_context.session_state.update(state.model_dump(mode="json"))


def update_trip_request(
    run_context: RunContext,
    location: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    guests: int | None = None,
    groups: list[int] | None = None,
    budget_max: float | None = None,
    budget_for: Literal["room", "group"] | None = None,
    add_must_have: list[AmenityKey] | None = None,
    add_nice_to_have: list[str] | None = None,
    add_places: list[str] | None = None,
    remove: list[str] | None = None,
    clear: list[str] | None = None,
) -> str:
    """Save changes to the visitor's trip. Pass only what the visitor said.

    Leave out anything they did not say. A length of stay such as "2 days"
    is not a date: pass no dates for it.

    Args:
        location: Town or area in Himachal.
        start_date: Check-in date as YYYY-MM-DD. Only a day the visitor named or
            agreed to. "Next month" or "maybe in May" is not a day: leave it out.
        end_date: Check-out date as YYYY-MM-DD.
        guests: Number of people, counting each child as one.
        groups: People in each group that needs its own room, only if they said how
            they split up. Two families of 4 and 3 is [4, 3]. Three couples is
            [2, 2, 2]. If a big party of 10 does not mind how they split, use [10].
        budget_max: Highest price per night in INR.
        budget_for: Only if they said what the budget covers: "room" for "per room",
            "group" for "for all of us" or "in total". "10 people, budget 4000 a
            night" does not say: leave it out.
        add_must_have: Needs we can search by. Only the listed names are accepted.
        add_nice_to_have: Wishes, such as "quiet", and any need that is not a listed
            must-have, such as "pet_friendly". Use the listed names where one fits.
        add_places: Sights or towns they plan to visit, not where they want to stay.
            Use the name a map would have, such as "HPCA Stadium" for "the
            cricket stadium" in Dharamshala.
        remove: Needs, wishes or places to drop.
        clear: Fields to empty, such as "budget_max".
    """
    changes = {
        "location": location,
        "start_date": start_date,
        "end_date": end_date,
        "guests": guests,
        "groups": groups or None,
        "budget_max": budget_max,
        "budget_for": budget_for,
    }
    try:
        state = trip_state.apply_trip_update(
            _load(run_context),
            changes,
            add_must_have or [],
            add_nice_to_have or [],
            remove or [],
            clear or [],
            add_places,
        )
    except ValueError as error:
        return f"Not saved: {error}"
    _save(run_context, state)
    missing = trip_state.missing_required(state)
    people = f" The groups add up to {sum(groups)} people." if groups else ""
    needed = ", ".join(missing) or "nothing"
    return f"Saved.{people} Still needed before searching: {needed}."


def save_stated_fact(run_context: RunContext, key: str, value: str) -> str:
    """Save something the visitor said about themselves or their group.

    Use this for anything they stated, such as children, a partner or diet.

    Args:
        key: Short snake_case name, such as "diet".
        value: What they said, such as "vegetarian".
    """
    _save(run_context, trip_state.save_stated(_load(run_context), key, value))
    return "Saved."


def save_inferred_fact(
    run_context: RunContext, key: str, value: str, evidence: str, confidence: float
) -> str:
    """Save a guess about the visitor that they did not say outright.

    Never use this for something they said, such as "we have 2 kids".

    Args:
        key: Short snake_case name, such as "likely_budget_traveller".
        value: The guess.
        evidence: The visitor's words that led to it.
        confidence: From 0 to 1.
    """
    try:
        fact = InferredFact(value=value, evidence=evidence, confidence=confidence)
    except ValueError as error:
        return f"Not saved: {error}"
    _save(run_context, trip_state.save_inferred(_load(run_context), key, fact))
    return "Noted."
