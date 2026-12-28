"""Tool that searches for places to stay. The model reads the docstring."""

import json

from agno.run import RunContext

from app.config import settings
from app.db.session import SessionLocal
from app.schemas.search import SearchFilters
from app.schemas.trip import Trip, TripState
from app.services.disclaimers import disclaimer
from app.services.geocoding import find_place
from app.services.property_search import (
    is_known_destination,
    largest_room,
    towns_with_hotels,
)
from app.services.relaxation import search_with_relaxation
from app.services.trip_state import missing_required


def questions_for_a_group(trip: Trip, largest: int) -> list[str]:
    """What to ask before looking for several rooms. Empty if one room will do."""
    questions = []
    if trip.groups is None and trip.guests > largest:
        questions.append(
            f"No room holds {trip.guests} people: the largest holds {largest}. Ask how "
            "they split up, such as families or couples who each need their own room. "
            f"Save that as groups, or [{trip.guests}] if they do not mind."
        )
    if needs_several_rooms(trip, largest):
        if trip.budget_max is not None and trip.budget_for is None:
            questions.append(
                f"Ask if the budget of {trip.budget_max:.0f} per night is for each "
                "room or for the whole group. Save that as budget_for."
            )
    return questions


def needs_several_rooms(trip: Trip, largest: int) -> bool:
    return trip.guests > largest or len(trip.groups or []) > 1


def to_filters(trip: Trip, largest: int) -> SearchFilters:
    """The agent's trip, in the names the search uses."""
    several = needs_several_rooms(trip, largest)
    return SearchFilters(
        destination=trip.location.split(",")[0].strip(),  # "Kasol, Kullu" -> "Kasol"
        check_in=trip.start_date,
        check_out=trip.end_date,
        guests=trip.guests,
        groups=(trip.groups or [trip.guests]) if several else [],
        must_have=trip.must_have,
        nice_to_have=trip.nice_to_have,
        budget_max=trip.budget_max,
        budget_for=trip.budget_for or "room",
    )


def search_properties(run_context: RunContext) -> str:
    """Search for places to stay that match the visitor's saved trip.

    Call this once the destination, dates and number of guests are saved, and
    again whenever the trip changes. It reads the saved trip, so save any new
    details with `update_trip_request` first.

    It already looks in nearby towns when the destination has nothing, closest first.
    So for "anything near Kasol?", search with Kasol as the destination.

    Returns a JSON list of places, best match first. In each one:
    - `nights` is the length of the stay. `total_price` is in INR for all of it, and
      `price_per_night` is the average. Both cover all the rooms together.
    - `rooms` are all in this hotel and free together on every night. In it,
      `price_per_night` is for one room.
    - `budget_check` is already worked out. Never compare prices with the budget
      yourself.
    - `disclaimer` says how the place falls short of the request. Always tell the
      visitor about it. It is empty for an exact match.
    - `is_synthetic` true means the price and availability are demo data.
    - `searched_near`, if there, is the place we found on the map. If it is clearly
      not the one the visitor meant, ask them.
    """
    state = TripState.model_validate(run_context.session_state or {})

    missing = missing_required(state)
    if missing:
        return f"Cannot search yet. Still needed: {', '.join(missing)}"

    with SessionLocal() as session:
        largest = largest_room(session)
        questions = questions_for_a_group(state.trip, largest)
        if questions:
            return "\n".join(["Not searched yet. Ask this in one reply:", *questions])

        filters = to_filters(state.trip, largest)
        if not is_known_destination(session, filters.destination):
            place = find_place(filters.destination)
            if place is None:
                return (
                    f"We could not find {filters.destination} on the map, so nothing "
                    "was searched. Say so, and ask them to check the spelling or pick "
                    "a town where we have hotels. Never guess which is closest. Towns: "
                    f"{', '.join(towns_with_hotels(session))}."
                )
            filters = filters.model_copy(update={"origin": place})
        results = search_with_relaxation(session, filters)

    if not results and filters.groups:
        return (
            f"No single hotel in {filters.destination} or within {settings.nearby_km} "
            f"km of it can take all {filters.guests} people on these dates. Say so, "
            "and that we cannot search for a split across several hotels. Suggest "
            "other dates, a different destination or a higher budget."
        )

    if not results:
        return (
            f"No hotels found for these dates in {filters.destination} or within "
            f"{settings.nearby_km} km of it. "
            "Try other dates, a different destination or a higher budget."
        )

    # The search already applied the budget. Models get this comparison wrong.
    if filters.budget_max is None:
        budget_check = "no budget given"
    else:
        budget_check = f"within budget of {filters.budget_max:.0f} per night"
        if filters.groups and filters.budget_for == "room":
            budget_check = f"each room is {budget_check}"
        elif filters.groups:
            budget_check = f"all rooms together are {budget_check}"

    extra = {}
    if filters.origin is not None:
        extra["searched_near"] = f"{filters.origin.name}, {filters.origin.district}"

    return json.dumps(
        [
            r.model_dump(mode="json")
            | {
                "nights": filters.nights,
                "price_per_night": round(r.total_price / filters.nights),
                "budget_check": budget_check,
                "disclaimer": disclaimer(filters, r),
            }
            | extra
            for r in results[: settings.max_places]
        ]
    )
