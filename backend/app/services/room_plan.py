"""Pick the cheapest rooms in one hotel that hold everyone. No database."""

from collections.abc import Sequence
from functools import cache
from typing import NamedTuple


class RoomOffer(NamedTuple):
    capacity: int
    free: int  # rooms of this type free on every night of the stay
    price: int  # one room, whole stay


def pick_rooms(
    groups: Sequence[int], offers: Sequence[RoomOffer], largest: int
) -> tuple[int, ...] | None:
    """How many rooms to take of each offer, or None if the groups do not fit.

    Groups never share a room. A group of up to `largest` people gets one room.
    Only a bigger group is spread over several. Equal prices: fewest rooms win.
    """
    beds = sum(offer.capacity * offer.free for offer in offers)
    if beds < sum(groups) or sum(offer.free for offer in offers) < len(groups):
        return None

    @cache
    def cheapest(group: int, people: int, free: tuple[int, ...]):
        """(price, rooms, counts) for `people` of this group and all later groups."""
        if people <= 0:
            group += 1
            if group == len(groups):
                return 0, 0, (0,) * len(offers)
            people = groups[group]

        one_room = groups[group] <= largest
        options = []
        for i, offer in enumerate(offers):
            if free[i] == 0 or (one_room and offer.capacity < people):
                continue
            left = free[:i] + (free[i] - 1,) + free[i + 1 :]
            rest = cheapest(group, people - offer.capacity, left)
            if rest is not None:
                price, rooms, counts = rest
                counts = counts[:i] + (counts[i] + 1,) + counts[i + 1 :]
                options.append((price + offer.price, rooms + 1, counts))
        return min(options, default=None)

    best = cheapest(0, groups[0], tuple(offer.free for offer in offers))
    return best and best[2]
