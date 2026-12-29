"""Tool that searches for places to stay. The model reads the docstring."""

import json
import math

from agno.run import RunContext
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import SessionLocal
from app.schemas.search import Place, PropertyResult, SearchFilters
from app.schemas.trip import Trip, TripState
from app.services.compare import compare
from app.services.disclaimers import disclaimer
from app.services.geocoding import MapDown, find_place, find_sight
from app.services.property_search import (
    has_hotels,
    is_known_destination,
    largest_room,
    town_centre,
    towns_with_hotels,
)
from app.services.relaxation import (
    budget_needed,
    lowest_prices,
    near_misses,
    over_budget_by,
    search_with_relaxation,
)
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


def within_budget(filters: SearchFilters) -> str:
    """The search already applied the budget. Models get this comparison wrong."""
    if filters.budget_max is None:
        return "no budget given"
    check = f"within budget of {filters.budget_max:.0f} per night"
    if not filters.groups:
        return check
    if filters.budget_for == "room":
        return f"each room is {check}"
    return f"all rooms together are {check}"


def budget_covers(filters: SearchFilters) -> str:
    if not filters.groups:
        return ""
    return " per room" if filters.budget_for == "room" else " for all the rooms"


def over_budget(filters: SearchFilters, result: PropertyResult) -> str:
    return (
        f"OVER the budget of {filters.budget_max:.0f} by "
        f"{over_budget_by(filters, result)} per night{budget_covers(filters)}"
    )


def lowest_price(filters: SearchFilters, result: PropertyResult) -> str:
    """A price and its town. The hotel is left out, as it is far over the budget."""
    text = (
        f"{budget_needed(filters, result)} per night{budget_covers(filters)} "
        f"in {result.destination}"
    )
    notes = [disclaimer(filters, result), "demo price" if result.is_synthetic else ""]
    notes = "; ".join(note for note in notes if note)
    return f"{text} ({notes})" if notes else text


def to_place(filters: SearchFilters, result: PropertyResult, budget_check: str) -> dict:
    """One hotel, as the model sees it."""
    place = result.model_dump(mode="json", exclude={"town_km", "lat", "lng"}) | {
        "distance_km": round(result.distance_km, 1),
        "nights": filters.nights,
        "price_per_night": math.ceil(result.total_price / filters.nights),
        "budget_check": budget_check,
        "disclaimer": disclaimer(filters, result),
    }
    if filters.origin is not None:
        place["searched_near"] = f"{filters.origin.name}, {filters.origin.district}"
    return place


def find_sights(
    session: Session, filters: SearchFilters, names: list[str]
) -> tuple[list[Place], str]:
    """Where the places they want to see are, and what to say about the others."""
    near = filters.origin or town_centre(session, filters.destination)
    found, lost = [], []
    for name in names:
        try:
            # Ours first: the map often finds a road or a hostel for a town's name.
            place = town_centre(session, name) or find_sight(name, near)
        except MapDown:
            return found, (
                "The map is not answering, so some places were not measured. Tell the "
                "visitor, and never say those places were not found.\n"
            )
        if place is None:
            lost.append(name)
        elif place not in found:
            found.append(place)
    if not lost:
        return found, ""
    return found, (
        f"Not found on the map near {near.name}, so not measured: {', '.join(lost)}. "
        "If you know its official name, replace it with that and search once more. "
        "Otherwise tell the visitor.\n"
    )


def nothing_in_budget(
    session: Session, filters: SearchFilters, no_hotels: str, sights: list[Place]
) -> str:
    """The reply when the search finds nothing: near misses, or the true reason."""
    misses = near_misses(session, filters)
    if misses:
        places = [
            to_place(filters, r, over_budget(filters, r)) | extra
            for r, extra in zip(misses, compare(misses, sights))
        ]
        return (
            f"{no_hotels}Nothing fits the budget. These are a little over it and meet "
            "every other need. For each, say it is over budget and by how much. Then "
            "ask if they want to raise the budget so you can search again. Do not save "
            f"a new one until they agree.\n{json.dumps(places)}"
        )

    # Other dates cannot help in a town where we have no hotels.
    advice = "Suggest a different destination"
    if not no_hotels:
        advice += " or other dates"
    where = f"in {filters.destination} or within {settings.nearby_km} km of it"

    if filters.budget_max is not None:
        lowest = lowest_prices(session, filters)
        if lowest:
            prices = ", or ".join(lowest_price(filters, r) for r in lowest)
            return (
                f"{no_hotels}Nothing {where} is close to the budget of "
                f"{filters.budget_max:.0f} per night. The price is the only reason. "
                f"The lowest price for this trip is {prices}. Tell the visitor that "
                "price, its town and anything in the brackets, but name no hotel. It "
                f"is also the minimum budget. {advice}, or a higher budget."
            )
        advice += ". The budget is not the reason, so do not suggest a higher one"

    if filters.groups:
        return (
            f"{no_hotels}No single hotel {where} can take all {filters.guests} people "
            "on these dates. Say so, and that we cannot search for a split across "
            f"several hotels. {advice}."
        )
    return f"{no_hotels}No hotels found for these dates {where}. {advice}."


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
    - `distance_km` is a straight line from the centre of the place searched for to
      this hotel. If `distance_to` is "town centre", we do not know where the hotel
      is, so it is only to the centre of its town.
    - `km_to_places` is a straight line from the hotel to each place they want to see.
      If it says "from the centre of" a town, always say that too.
      The name is what we found on the map. If it is clearly not the place they
      meant, ask them.
    - `stands_out` is what this hotel is best at among those listed here. It is
      already worked out: never decide yourself which is cheapest or nearest. If it
      says "tied", say they are equal and name no winner.
    - `facility_count` is how many of our 12 main facilities it has.
    - `facilities` is the hotel's own list. Use it to say what a hotel has or how
      hotels differ. Anything not on it is "not listed", never a no. If it is empty,
      we have no list for that hotel.
    - `phones` and `email` are the hotel's own. Give them only when the visitor asks
      to book or contact the hotel. Do not offer them.
    - `is_synthetic` true means the price and availability are demo data.
    - `searched_near`, if there, is the place we found on the map. If it is clearly
      not the one the visitor meant, ask them.

    If we have no hotels in the destination on any dates, the reply says so first.
    If nothing fits the budget, the reply says why, or lists hotels just over it.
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

        no_hotels = ""
        if not has_hotels(session, filters.destination):
            no_hotels = (
                f"We have no hotels in {filters.destination} itself, on any dates. "
                'Tell the visitor that, without "on those dates": other dates will not '
                "change it. Never call it full or unavailable.\n"
            )
        sights, lost = find_sights(session, filters, state.trip.places_to_see)
        notes = no_hotels + lost
        results = search_with_relaxation(session, filters)[: settings.max_places]
        if not results:
            return nothing_in_budget(session, filters, notes, sights)

    budget_check = within_budget(filters)
    places = [
        to_place(filters, r, budget_check) | extra
        for r, extra in zip(results, compare(results, sights))
    ]
    return notes + json.dumps(places)
