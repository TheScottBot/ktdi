"""Reading movie night's schedule and finding the next screening (ktdi.lib.screenings)."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from ktdi.lib import reminders, screenings
from ktdi.lib.reminders import ScheduleError

LONDON = ZoneInfo("Europe/London")
SUNDAY_NOON = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("text", ["saturdays 8pm", "every saturday 8pm", "every other friday 7:30pm",
                                  "fortnightly sunday 6pm", "weekends 2pm", "mondays and thursdays 19:30"])
def test_recurring(text):
    assert screenings.is_recurring(text)


@pytest.mark.parametrize("text", ["saturday 8pm", "sat 8pm", "tues 8pm", "thurs 7pm", "6 dec 8pm", "tomorrow 19:30",
                                  "8pm", "this saturday at 8pm"])
def test_one_off(text):
    assert not screenings.is_recurring(text)


def when(text: str, now: datetime = SUNDAY_NOON) -> datetime:
    return screenings.parse_once(text, now, LONDON)


def test_reading_a_one_off():
    assert when("saturday 8pm") == datetime(2026, 12, 5, 20, 0, tzinfo=timezone.utc)
    assert when("this saturday at 8pm") == when("saturday 8pm")
    assert when("6 dec 8pm") == datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc)
    assert when("tomorrow 19:30") == datetime(2026, 11, 30, 19, 30, tzinfo=timezone.utc)
    assert when("8pm") == datetime(2026, 11, 29, 20, 0, tzinfo=timezone.utc)  # Today
    assert when("11am") == datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc)  # Gone today: tomorrow
    assert when("sunday 11am") == datetime(2026, 12, 6, 11, 0, tzinfo=timezone.utc)  # Gone today: next week


def test_a_one_off_in_summer_time():
    assert when("6 jun 8pm") == datetime(2027, 6, 6, 19, 0, tzinfo=timezone.utc)  # 8pm BST


@pytest.mark.parametrize("text", ["saturday", "whenever 8pm", "today 9am", "31 feb 8pm"])
def test_one_offs_that_dont_work(text):
    with pytest.raises(ScheduleError):
        when(text)


def test_next_screening_skips_and_extras():
    rule = reminders.parse_schedule("saturdays 8pm")
    saturday = datetime(2026, 12, 5, 20, 0, tzinfo=timezone.utc)
    assert screenings.next_screening(SUNDAY_NOON, LONDON, rule) == saturday
    skipped = frozenset({date(2026, 12, 5)})
    assert screenings.next_screening(SUNDAY_NOON, LONDON, rule, skipped=skipped) == datetime(2026, 12, 12, 20, 0,
                                                                                             tzinfo=timezone.utc)
    moved = datetime(2026, 12, 6, 19, 0, tzinfo=timezone.utc)
    assert screenings.next_screening(SUNDAY_NOON, LONDON, rule, extra=moved, skipped=skipped) == moved
    assert screenings.next_screening(SUNDAY_NOON, LONDON, extra=saturday) == saturday  # A one-off
    assert screenings.next_screening(saturday, LONDON, extra=saturday) is None  # Been and gone
