"""What sets the hotels in one search apart. Worked out here, never by the model."""

from math import asin, cos, radians, sin, sqrt

from app.schemas.search import Place, PropertyResult

EARTH_RADIUS_KM = 6371


def km_between(a: PropertyResult | Place, b: Place) -> float:
    """Straight-line km between two points."""
    lat_a, lng_a, lat_b, lng_b = map(radians, (a.lat, a.lng, b.lat, b.lng))
    half = (
        sin((lat_b - lat_a) / 2) ** 2
        + cos(lat_a) * cos(lat_b) * sin((lng_b - lng_a) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * asin(sqrt(half))


def label(place: Place) -> str:
    return f"{place.name}, {place.district}"


def start(result: PropertyResult) -> str:
    """Said with each distance that is not from the hotel itself."""
    if result.distance_to == "hotel":
        return ""
    return f" from the centre of {result.destination}, not from the hotel"


def compare(results: list[PropertyResult], sights: list[Place]) -> list[dict]:
    """For each result: km to each sight, and what it is best at.

    Hotels that tie share the title, and it says so. One hotel alone gets none.
    """
    km = [{label(s): round(km_between(r, s), 1) for s in sights} for r in results]
    stands_out: list[list[str]] = [[] for _ in results]

    def give(title: str, scores: dict[int, float]) -> None:
        """Give the title to the lowest score."""
        best = [i for i, score in scores.items() if score == min(scores.values())]
        if len(results) > 1:
            for i in best:
                stands_out[i].append(f"tied for {title}" if len(best) > 1 else title)

    give("cheapest", {i: r.total_price for i, r in enumerate(results)})
    give("most facilities", {i: -r.facility_count for i, r in enumerate(results)})
    # A distance from the town centre is too rough to call a hotel the nearest.
    placed = [i for i, r in enumerate(results) if r.distance_to == "hotel"]
    if placed:
        for sight in map(label, sights):
            give(f"nearest to {sight}", {i: km[i][sight] for i in placed})
        if len(sights) > 1:
            total = {i: round(sum(km[i].values()), 1) for i in placed}
            give("nearest to all their places together", total)

    return [
        {
            "km_to_places": {sight: f"{d} km{start(r)}" for sight, d in k.items()},
            "stands_out": titles,
        }
        for r, k, titles in zip(results, km, stands_out)
    ]
