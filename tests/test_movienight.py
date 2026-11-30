"""Movie night's schedule: /nowplaying schedule, its reminders and buttons (ktdi.features.movienight), with the clock
frozen. Times are UK (the bot's default) unless someone's /timezone says otherwise."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from ktdi import config, db
from ktdi.features import movie, movienight, timezones as user_zones
from ktdi.lib import timezones, tmdb
from tests.fakes import Channel, Ctx, Interaction, User, run

SCOTT, DAVE, PAT, MOD = User(1, "scott"), User(2, "dave"), User(3, "pat"), User(9, "mo", mod=True)
SUNDAY_NOON = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)  # GMT, so UK time is UTC
SATURDAY_8PM = datetime(2026, 12, 5, 20, 0, tzinfo=timezone.utc)


@pytest.fixture
def at(clock):
    """at(moment) moves the clock; it starts at Sunday noon."""
    def set_time(moment):
        clock.set(moment, movienight, movie)
    set_time(SUNDAY_NOON)
    return set_time


def schedule(command, user=SCOTT, **kwargs):
    ctx = Ctx(user)
    target = movienight.np_schedule if command == "group" else getattr(movienight, f"schedule_{command}")
    run(target.callback(ctx, **kwargs))
    return ctx.last


def stamps(moment: datetime) -> tuple[str, str]:
    return f"<t:{int(moment.timestamp())}:F>", f"<t:{int(moment.timestamp())}:R>"


def field(sent, name: str) -> str:
    return next(f.value for f in sent.embed.fields if f.name == name)


def snapshot() -> list:
    return [list(db.conn.execute(f"SELECT * FROM {table}")) for table in
            ("movie_schedules", "movies", "movie_predictions", "movie_night_reminders", "movie_bingo_marks")]


# --- Setting it ---
def test_a_one_off(at):
    reply = schedule("set", when="saturday 8pm")
    assert reply.content.startswith("🍿 Movie night's set.")
    full, countdown = stamps(SATURDAY_8PM)
    assert full in reply.embed.description and countdown in reply.embed.description  # Discord's own timestamps
    assert field(reply, "When") == "A one-off" and "TBC" in field(reply, "Film")
    assert movienight.next_screening(111) == SATURDAY_8PM


def test_a_recurring_one_carries_on(at):
    reply = schedule("set", when="saturdays at 8pm, 1 hour before")
    assert field(reply, "When").startswith("Saturdays at 20:00, London")
    night = movienight.get_night(111)
    assert night.lead_minutes == 60 and night.next_after(SUNDAY_NOON) == SATURDAY_8PM
    assert night.next_after(SATURDAY_8PM) == SATURDAY_8PM + timedelta(days=7)
    assert "1 hour before" in reply.embed.footer.text


def test_every_other_week(at):
    schedule("set", when="every other friday 7:30pm")
    night = movienight.get_night(111)
    first = night.next_after(SUNDAY_NOON)
    assert first == datetime(2026, 12, 4, 19, 30, tzinfo=timezone.utc)
    assert night.next_after(first) == first + timedelta(days=14)


def test_it_stays_8pm_when_the_clocks_change(at):
    at(datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc))  # The UK's clocks go back on 25 October
    schedule("set", when="saturdays 8pm")
    night = movienight.get_night(111)
    before = night.next_after(datetime(2026, 10, 20, tzinfo=timezone.utc))
    assert before == datetime(2026, 10, 24, 19, 0, tzinfo=timezone.utc)  # 8pm BST
    assert night.next_after(before) == datetime(2026, 10, 31, 20, 0, tzinfo=timezone.utc)  # 8pm GMT


def test_it_keeps_the_timezone_it_was_set_in(at):
    user_zones.set_user_zone(DAVE.id, timezones.parse_zone("New York"))
    reply = schedule("set", user=DAVE, when="saturdays 8pm")
    assert movienight.next_screening(111) == datetime(2026, 12, 6, 1, 0, tzinfo=timezone.utc)  # 8pm in New York
    assert "New York" in field(reply, "When")


def test_nonsense_is_explained_privately(at):
    reply = schedule("set", when="whenever")
    assert reply.private and "time" in reply.content
    assert "already gone" in schedule("set", when="today 9am").content


def test_only_whoever_set_it_or_a_mod_can_change_it(at):
    schedule("set", when="saturdays 8pm")
    for command, kwargs in (("set", {"when": "fridays 8pm"}), ("reschedule", {"when": "sunday 8pm"}), ("skip", {}),
                            ("cancel", {})):
        assert schedule(command, user=DAVE, **kwargs).private, command
    assert movienight.next_screening(111) == SATURDAY_8PM
    schedule("skip", user=MOD)
    assert movienight.next_screening(111) == SATURDAY_8PM + timedelta(days=7)


# --- Showing it, which changes nothing ---
def test_show_changes_nothing(at):
    movie.set_up_next(111, "Alien (1979)", SCOTT.id)
    schedule("set", when="saturdays 8pm")
    before = snapshot()
    for _ in range(3):
        schedule("show")
        schedule("group")
    run(movie.np_show.callback(Ctx(SCOTT)))
    at(SATURDAY_8PM + timedelta(minutes=5))  # Even after a screening's gone by
    schedule("show")
    assert snapshot() == before


def test_show_with_the_film_poster_and_running_time(at):
    film = movie.set_up_next(111, "Alien (1979)", SCOTT.id) and movie.current_movie(111)
    found = tmdb.Providers("Alien (1979)", {code: tmdb.Country() for code in config.TMDB_REGIONS},
                           poster="https://image.tmdb.org/t/p/w342/alien.jpg", runtime=117)
    db.conn.execute("INSERT INTO movie_providers (title_key, found, fetched_at) VALUES (?, ?, ?)",
                    (movie.title_key(film.title), json.dumps(found.to_json()), SUNDAY_NOON.isoformat()))
    schedule("set", when="saturday 8pm")
    shown = schedule("show")
    assert field(shown, "Film") == "Alien (1979)" and shown.embed.thumbnail.url.endswith("/alien.jpg")
    ends = SATURDAY_8PM + timedelta(minutes=117)
    assert field(shown, "Running time") == f"1h 57m (over about <t:{int(ends.timestamp())}:t>)"
    labels = [item.item.label for item in shown.view.children]
    assert labels == ["Content warnings", "Remind me"]


def test_film_tbc_has_no_warnings_button(at):
    schedule("set", when="saturday 8pm")
    shown = schedule("show")
    assert "TBC" in field(shown, "Film") and [i.item.label for i in shown.view.children] == ["Remind me"]


def test_nothing_scheduled(at):
    assert "No movie night's scheduled" in schedule("show").content
    schedule("set", when="saturday 8pm")
    at(SATURDAY_8PM + timedelta(hours=1))  # The one-off's been and gone
    assert "No movie night's scheduled" in schedule("show").content


# --- Moving, skipping and cancelling ---
def test_reschedule_moves_just_the_next_one(at):
    schedule("set", when="saturdays 8pm")
    movienight.toggle_reminders(111, DAVE.id)
    movienight.toggle_reminders(111, SCOTT.id)
    reply = schedule("reschedule", when="6 dec 7pm")
    sunday = datetime(2026, 12, 6, 19, 0, tzinfo=timezone.utc)
    assert "has moved" in reply.content and stamps(sunday)[0] in reply.content
    assert "<@2>" in reply.content and "<@1>" not in reply.content.split("(by")[1].split(")")[1]  # Not whoever moved it
    night = movienight.get_night(111)
    assert night.next_after(SUNDAY_NOON) == sunday
    assert night.next_after(sunday) == SATURDAY_8PM + timedelta(days=7)  # Saturday's gone; back to normal after


def test_reschedule_to_a_time_on_the_same_day(at):
    schedule("set", when="saturdays 8pm")
    schedule("reschedule", when="9pm")
    assert movienight.next_screening(111) == SATURDAY_8PM + timedelta(hours=1)
    schedule("reschedule", when="7pm")  # Moving the moved one again
    night = movienight.get_night(111)
    assert night.next_after(SUNDAY_NOON) == SATURDAY_8PM - timedelta(hours=1)
    assert night.next_after(SATURDAY_8PM) == SATURDAY_8PM + timedelta(days=7)


def test_reschedule_a_one_off(at):
    schedule("set", when="saturday 8pm")
    schedule("reschedule", when="13 dec 7pm")
    assert movienight.next_screening(111) == datetime(2026, 12, 13, 19, 0, tzinfo=timezone.utc)


def test_skip(at):
    schedule("set", when="saturdays 8pm")
    reply = schedule("skip")
    assert "No movie night" in reply.content and stamps(SATURDAY_8PM + timedelta(days=7))[0] in reply.content
    assert movienight.next_screening(111) == SATURDAY_8PM + timedelta(days=7)
    schedule("reschedule", when="sunday 8pm")  # Then the moved one's skipped too
    schedule("skip")
    assert movienight.next_screening(111) == SATURDAY_8PM + timedelta(days=14)


def test_a_one_off_cant_be_skipped(at):
    schedule("set", when="saturday 8pm")
    assert "cancel" in schedule("skip").content and movienight.next_screening(111) == SATURDAY_8PM


def test_cancel(at):
    movie.set_up_next(111, "Alien (1979)", SCOTT.id)
    schedule("set", when="saturdays 8pm")
    assert "cancelled" in schedule("cancel").content
    assert movienight.get_night(111) is None and movie.current_movie(111).title == "Alien (1979)"
    assert schedule("cancel").private  # Nothing left to cancel


# --- The film and the schedule are separate ---
def test_changing_one_never_touches_the_other(at):
    movie.set_up_next(111, "Alien (1979)", SCOTT.id)
    film = movie.current_movie(111)
    movie.add_prediction(film, DAVE.id, "The cat lives")
    schedule("set", when="saturdays 8pm")
    for command, kwargs in (("reschedule", {"when": "sunday 8pm"}), ("skip", {}), ("set", {"when": "fridays 8pm"})):
        schedule(command, **kwargs)
        assert movie.current_movie(111) == film and len(movie.predictions(film.id)) == 1, command
    when = movienight.next_screening(111)
    movie.set_up_next(111, "Aliens (1986)", SCOTT.id)
    assert movienight.next_screening(111) == when


# --- /nowplaying and votes say when it is ---
def test_nowplaying_shows_the_next_movie_night(at):
    movie.set_up_next(111, "Alien (1979)", SCOTT.id)
    ctx = Ctx(SCOTT)
    run(movie.np_show.callback(ctx))
    assert "Next movie night" not in ctx.last.content
    schedule("set", when="saturday 8pm")
    run(movie.np_show.callback(ctx))
    assert "Up next:** Alien (1979)" in ctx.last.content
    assert f"📅 **Next movie night:** {stamps(SATURDAY_8PM)[0]} ({stamps(SATURDAY_8PM)[1]})" in ctx.last.content
    assert [i.item.label for i in ctx.last.view.children] == ["Content warnings"]


def test_votes_say_which_movie_night(at):
    schedule("set", when="saturday 8pm")
    for title in ("Alien", "Deadstream"):
        movie.add_to_watchlist(111, title, SCOTT.id)
    ctx = Ctx(SCOTT)
    run(movie.np_vote.callback(ctx, count=2))
    assert ctx.last.content.startswith(f"📅 **For movie night:** {stamps(SATURDAY_8PM)[0]}")


# --- Buttons ---
def test_remind_me_toggles_privately(at):
    schedule("set", when="saturdays 8pm, 1 hour before")
    pressed = Interaction(DAVE)
    run(movienight.answer_remind(pressed))
    assert pressed.last.private and "1 hour before" in pressed.last.content
    assert movienight.subscribers(111) == [DAVE.id]
    run(movienight.answer_remind(pressed))
    assert pressed.last.private and "No more" in pressed.last.content and movienight.subscribers(111) == []


def test_content_warnings_button_is_private(at, monkeypatch):
    monkeypatch.setattr(config, "DDD_API_KEY", None)
    movie.set_up_next(111, "Alien (1979)", SCOTT.id)
    film = movie.current_movie(111)
    movie.add_own_warning(111, film.title, "the cat", SCOTT.id)
    pressed = Interaction(DAVE)
    run(movie.send_private_warnings(pressed, film.id))
    assert pressed.last.private and "||the cat||" in pressed.last.content
    elsewhere = Interaction(DAVE, guild=type(pressed.guild)(222))
    run(movie.send_private_warnings(elsewhere, film.id))
    assert elsewhere.last.private and "can't find" in elsewhere.last.content  # Another server's film


def test_set_has_the_warnings_button(at):
    ctx = Ctx(SCOTT)
    run(movie.np_set.callback(ctx, title="Alien (1979)"))
    assert ctx.last.view.children[0].item.custom_id == f"np-cw:{movie.current_movie(111).id}"


# --- Reminders ---
def test_reminders_go_once_to_whoever_opted_in(at, bot):
    channel = bot.add_channel(Channel(500))
    schedule("set", when="saturdays 8pm")  # 30 minutes before, by default
    run(movienight.remind_due(SATURDAY_8PM - timedelta(minutes=31)))
    assert channel.sent == []  # Too early
    run(movienight.remind_due(SATURDAY_8PM - timedelta(minutes=30)))
    assert channel.sent == []  # Nobody's asked
    movienight.toggle_reminders(111, DAVE.id)
    db.conn.execute("UPDATE movie_schedules SET reminded_for = NULL")
    run(movienight.remind_due(SATURDAY_8PM - timedelta(minutes=29)))
    sent = channel.sent[-1]
    assert "Movie night** starts" in sent.content and "Film TBC" in sent.content and "<@2>" in sent.content
    run(movienight.remind_due(SATURDAY_8PM - timedelta(minutes=10)))
    assert len(channel.sent) == 1  # Once
    run(movienight.remind_due(SATURDAY_8PM + timedelta(days=7, minutes=-20)))
    assert len(channel.sent) == 2  # Next week's


def test_a_reminder_missed_by_more_than_the_grace_is_dropped(at, bot):
    channel = bot.add_channel(Channel(500))
    schedule("set", when="saturdays 8pm")
    movienight.toggle_reminders(111, DAVE.id)
    run(movienight.remind_due(SATURDAY_8PM + timedelta(minutes=20)))  # The bot was down
    assert channel.sent == []
