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


def to_filters(trip: Trip) -> SearchFilters:
    """The agent's trip, in the names the search uses."""
    return SearchFilters(
        destination=trip.location.split(",")[0].strip(),  # "Kasol, Kullu" -> "Kasol"
        check_in=trip.start_date,
        check_out=trip.end_date,
        guests=trip.guests,
        must_have=trip.must_have,
        nice_to_have=trip.nice_to_have,
        budget_max=trip.budget_max,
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
      `price_per_night` is the average.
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

    filters = to_filters(state.trip)
    with SessionLocal() as session:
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
        largest = largest_room(session)

    if filters.guests > largest:
        return (
            f"No room holds {filters.guests} people: the largest holds {largest}. "
            "Other dates will not help. Suggest splitting into several rooms, and ask "
            "how many people the fullest room must hold. Once they answer, save that "
            "number as guests and search again. Then tell them the prices are for one "
            "room, and that we cannot check whether several rooms are free together."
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
