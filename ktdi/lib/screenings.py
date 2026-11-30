"""Movie night's schedule, for /nowplaying schedule: reading "saturdays at 8pm" or "6 dec 8pm", and working out when
the next screening is. No Discord code, and nothing here changes anything: the next screening is always worked out
from the rule, so asking can't move it.

Recurring schedules are reminders.Schedule (the D&D reminders' parser and summer-time handling), kept in the timezone
they were set in, so 8pm stays 8pm there when the clocks change. A one-off, or a screening moved with reschedule, is
a single moment ("extra"); a skipped or moved regular screening's date is left out ("skipped").
"""

import re
from datetime import date, datetime, time, timedelta, tzinfo

from ktdi.lib import reminders
from ktdi.lib.reminders import DAY_WORDS, FORTNIGHTLY_RE, TIME_RE, ScheduleError

RECURRING_WORDS = {"every", "each", "weekly", "daily", "everyday"}
WEEKDAYS = {word: days[0] for word, days in DAY_WORDS.items() if len(days) == 1}  # "sat" -> 5
FILLER = {"on", "this", "next", "coming", "at", "the"}
ONCE_EXAMPLES = "`saturday 8pm`, `6 dec 8pm`, `tomorrow 19:30`"
RECURRING_EXAMPLES = "`saturdays at 8pm`, `every other friday 7:30pm`, `fridays 8pm from 12 dec`"
LOOK_AHEAD = 60  # Regular screenings looked through for one that isn't skipped


def is_recurring(text: str) -> bool:
    """"saturdays 8pm", "every friday", "fortnightly sunday" repeat; "saturday 8pm" and "6 dec 8pm" are one-offs."""
    lowered = text.lower()
    if FORTNIGHTLY_RE.search(lowered):
        return True
    words = re.findall(r"[a-z]+", lowered)
    return any(word in RECURRING_WORDS or (word not in DAY_WORDS and word.endswith("s") and word[:-1] in DAY_WORDS)
               for word in words)


def parse_once(text: str, now: datetime, tz: tzinfo) -> datetime:
    """A single screening, as a moment: "saturday 8pm" (the coming one), "6 dec 8pm", "tomorrow 19:30", or just "8pm"
    (today, or tomorrow if that's gone). Raises ScheduleError if it can't be read or it's in the past."""
    lowered = " ".join(text.lower().replace(",", " ").split())
    match = TIME_RE.search(lowered)
    if not match:
        raise ScheduleError(f"Add a time, e.g. {ONCE_EXAMPLES}.")
    hour, minute = reminders._clock(match)
    words = [word for word in lowered[:match.start()].split() if word not in FILLER]
    local_now = now.astimezone(tz)
    today = local_now.date()
    if not words:
        day = today
        if datetime.combine(day, time(hour, minute), tzinfo=tz) <= local_now:
            day += timedelta(days=1)
    elif len(words) == 1 and words[0] in WEEKDAYS:
        day = today + timedelta(days=(WEEKDAYS[words[0]] - today.weekday()) % 7)
        if datetime.combine(day, time(hour, minute), tzinfo=tz) <= local_now:
            day += timedelta(days=7)  # "saturday 8pm" said on Saturday at 9pm: next Saturday
    else:
        day = reminders.parse_date(" ".join(words), today)
    moment = datetime.combine(day, time(hour, minute), tzinfo=tz)
    if moment <= local_now:
        raise ScheduleError(f"{moment:%a %d %b at %H:%M} has already gone.")
    return moment.astimezone(now.tzinfo)


def parse_recurring(text: str, now: datetime, tz: tzinfo) -> tuple[reminders.Schedule, date]:
    """"saturdays at 8pm [from 12 dec]": the rule, and the date that anchors a fortnightly one (its first screening)."""
    schedule_text, start_text = reminders.split_start(text)
    schedule = reminders.parse_schedule(schedule_text)
    if start_text:  # "from 12 dec": that week's an "on" week
        start = reminders.parse_date(start_text, now.astimezone(tz).date())
        return schedule, reminders.first_on_or_after(schedule, start, now, tz)[1]
    first = reminders.next_occurrence(schedule, now, tz)  # Otherwise the first is the next one, and counts from there
    return schedule, first.astimezone(tz).date()


def next_screening(after: datetime, tz: tzinfo, schedule: reminders.Schedule | None = None, anchor: date | None = None,
                   extra: datetime | None = None, skipped: frozenset[date] = frozenset()) -> datetime | None:
    """The first screening strictly after `after`: the regular ones (minus skipped dates) and the extra one, whichever
    comes first. None if there isn't one (a one-off that's been and gone)."""
    found = [extra] if extra and extra > after else []
    if schedule:
        moment = after
        for _ in range(LOOK_AHEAD):
            moment = reminders.next_occurrence(schedule, moment, tz, anchor)
            if moment.astimezone(tz).date() not in skipped:
                found.append(moment)
                break
    return min(found) if found else None
