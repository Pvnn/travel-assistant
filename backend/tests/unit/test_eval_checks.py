from datetime import date

from evals.checks import check, fill_dates

STATE = {"trip": {"location": "Manali", "guests": 2, "must_have": ["parking"]}}


def test_dates_are_counted_from_today():
    filled = fill_dates(["{day+2} or {iso+2}"], date(2026, 12, 30))

    assert filled == ["1 January 2027 or 2027-01-01"]


def test_a_good_run_has_no_failures():
    expect = {
        "tools_called": ["search_properties"],
        "saved": {"location": "manali", "guests": 2, "must_have": ["parking"]},
        "not_saved": ["start_date"],
        "asks": True,
    }

    assert check(expect, ["Which one?"], ["search_properties"], STATE) == []


def test_each_broken_expectation_is_reported():
    expect = {
        "tools_not_called": ["search_properties"],
        "saved": {"guests": 4},
        "not_saved": ["location"],
        "reply_has_not": ["booked"],
        "asks": True,
    }

    failures = check(expect, ["It is booked."], ["search_properties"], STATE)

    assert len(failures) == 5


def test_every_reply_is_checked():
    failures = check({}, ["", "From our database."], [], {})

    assert failures == ["reply 1 is empty", "reply 2 mentions 'database'"]
