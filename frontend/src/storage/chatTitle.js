// A chat's title, made from the trip the agent has saved for it.

const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");

// "2026-12-23" is split by hand: new Date() reads it as UTC, which can show
// the day before.
function dayAndMonth(isoDate) {
  const [, month, day] = isoDate.split("-").map(Number);
  return { day, month: MONTHS[month - 1] };
}

/** "23–25 Dec", "30 Dec–2 Jan", one date on its own, or null. */
function dateRange(start, end) {
  if (!start && !end) return null;
  const first = dayAndMonth(start ?? end);
  const last = dayAndMonth(end ?? start);
  const lastText = `${last.day} ${last.month}`;
  if (!start || !end) return lastText;
  return first.month === last.month
    ? `${first.day}–${lastText}`
    : `${first.day} ${first.month}–${lastText}`;
}

/** Null until the trip has a location. */
export function titleFromTrip(trip) {
  if (!trip?.location) return null;
  const { location, start_date, end_date, guests } = trip;
  return [
    location,
    dateRange(start_date, end_date),
    guests && `${guests} ${guests === 1 ? "guest" : "guests"}`,
  ]
    .filter(Boolean)
    .join(" · ");
}
