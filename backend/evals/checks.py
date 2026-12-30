"""Compares what the agent did with what a case expects. No LLM and no database."""

from datetime import date, timedelta
import re
from typing import Any

# No reply may contain these: our internals, or the gateway's placeholder.
NEVER_IN_A_REPLY = ["database", "SQL", "[System:"]


def fill_dates(value: Any, today: date) -> Any:
    """Replace {day+N} and {iso+N} with the date N days from today."""
    if isinstance(value, dict):
        return {k: fill_dates(v, today) for k, v in value.items()}
    if isinstance(value, list):
        return [fill_dates(v, today) for v in value]
    if not isinstance(value, str):
        return value

    def as_date(match: re.Match) -> str:
        day = today + timedelta(days=int(match[2]))
        return f"{day.day} {day:%B %Y}" if match[1] == "day" else day.isoformat()

    return re.sub(r"\{(day|iso)\+(\d+)\}", as_date, value)


def has(text: str, part: str) -> bool:
    return part.lower() in text.lower()


def saved_matches(actual: Any, wanted: Any) -> bool:
    """A list must hold each wanted item. Text need only contain the wanted text."""
    if isinstance(wanted, list):
        return all(any(has(str(a), w) for a in actual or []) for w in wanted)
    if isinstance(wanted, str):
        return has(str(actual or ""), wanted)
    return actual == wanted


def check(expect: dict, replies: list[str], tools: list[str], state: dict) -> list[str]:
    """What went wrong, one line each. An empty list is a pass."""
    failures = []
    trip = state.get("trip", {})
    last = replies[-1]

    for number, reply in enumerate(replies, start=1):
        if not reply.strip():
            failures.append(f"reply {number} is empty")
        failures += [
            f"reply {number} mentions {word!r}"
            for word in NEVER_IN_A_REPLY
            if has(reply, word)
        ]

    for name in expect.get("tools_called", []):
        if name not in tools:
            failures.append(f"did not call {name}")
    for name in expect.get("tools_not_called", []):
        if name in tools:
            failures.append(f"called {name}")
    for field, wanted in expect.get("saved", {}).items():
        if not saved_matches(trip.get(field), wanted):
            failures.append(f"saved {field} is {trip.get(field)!r}, wanted {wanted!r}")
    for field in expect.get("not_saved", []):
        if trip.get(field) not in (None, []):
            failures.append(f"saved {field} = {trip[field]!r}, should be empty")

    facts = " ".join(state.get("traveller", {}).get("stated", {}).values())
    failures += [
        f"fact {fact!r} was not saved"
        for fact in expect.get("facts", [])
        if not has(facts, fact)
    ]
    failures += [
        f"reply does not say {part!r}"
        for part in expect.get("reply_has", [])
        if not has(last, part)
    ]
    failures += [
        f"reply says {part!r}"
        for part in expect.get("reply_has_not", [])
        if has(last, part)
    ]
    if expect.get("asks") and "?" not in last:
        failures.append("reply asks no question")
    return failures
