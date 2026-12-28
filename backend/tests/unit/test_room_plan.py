"""Tests for picking rooms. No database needed."""

from itertools import product

import pytest

from app.services.room_plan import RoomOffer, pick_rooms

LARGEST = 4


def pick(groups, double=(4, 1000), family=(4, 1600)):
    """How many doubles and family rooms. Each kind is (free, price)."""
    offers = [RoomOffer(2, *double), RoomOffer(4, *family)]
    return pick_rooms(groups, offers, LARGEST)


@pytest.mark.parametrize(
    ("groups", "expected"),
    [
        ([10], (1, 2)),  # one party that may split up
        ([4, 4, 3], (0, 3)),
        ([2, 2, 2], (3, 0)),
        ([3, 3], (0, 2)),  # not a double and a family room, though 6 would fit
        ([6, 2], (2, 1)),  # the 6 are over the largest room, so they split
    ],
)
def test_cheapest_rooms_that_keep_groups_apart(groups, expected):
    assert pick(groups) == expected


def test_a_dearer_mix_is_used_when_the_cheap_rooms_run_out():
    assert pick([10], family=(1, 1600)) == (3, 1)


def test_the_last_room_is_not_counted_twice():
    assert pick([4, 4], family=(1, 1600)) is None


def test_a_group_that_fits_one_room_is_never_split():
    assert pick([4], family=(0, 1600)) is None


def test_small_groups_do_not_take_the_only_big_room():
    assert pick([2, 4], double=(1, 5000), family=(1, 1600)) == (1, 1)


def test_equal_prices_use_fewer_rooms():
    assert pick([8], double=(4, 1000), family=(4, 2000)) == (0, 2)


def test_agrees_with_trying_every_combination():
    """For one party that may split, the answer is easy to check by brute force."""
    for people, doubles, families in product(range(5, 25), range(5), range(5)):
        fits = [
            (d * 1000 + f * 1600, d + f, (d, f))
            for d in range(doubles + 1)
            for f in range(families + 1)
            if d * 2 + f * 4 >= people
        ]
        expected = min(fits)[2] if fits else None
        assert pick([people], (doubles, 1000), (families, 1600)) == expected
