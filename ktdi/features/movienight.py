"""/nowplaying schedule: when movie night is, one-off or recurring, so nobody has to ask when it is or what's on.

It's kept apart from the film on purpose: the schedule is one row in movie_schedules per server, and the film is
whatever /nowplaying has lined up (ktdi.features.movie). Changing one never touches the other, or the predictions and
bingo cards that go with the film. Asking (show, /nowplaying, a vote) changes nothing either: the next screening is
worked out from the rule each time (ktdi.lib.screenings), never stored and moved along.

A recurring schedule keeps the timezone it was set in (the setter's /timezone, or REMINDER_TIMEZONE), so 8pm stays
8pm there through the clocks changing; everyone sees it in their own time, through Discord's timestamps. Reminders are
opt-in: the 🔔 Remind me button (a DynamicItem, so it works on old posts after a restart) adds you, and reminder_loop
pings everyone who has, in the channel it was set in, lead_minutes before.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

from ktdi import common, config, db
from ktdi.common import NO_PINGS, log
from ktdi.features import movie, timezones as user_zones
from ktdi.lib import reminders, screenings, timezones
from ktdi.lib.reminders import ScheduleError

HELP_CATEGORY = movie.HELP_CATEGORY
EMOJI = "🍿"
COLOUR = discord.Color.from_rgb(200, 30, 45)  # Cinema seats
DEFAULT_LEAD = 30  # Minutes before that reminders go, unless the schedule says otherwise
REMIND_GRACE = timedelta(minutes=10)  # Down at reminder time? Still remind, up to this long after it starts
REMINDER_EMOJI = "🔔"


# --- The schedule ---
@dataclass
class Night:
    guild_id: int
    channel_id: int
    created_by: int
    zone: str
    days: str | None
    time: str | None
    every_weeks: int | None
    anchor: str | None
    extra_at: str | None
    skipped: str
    lead_minutes: int
    reminded_for: str | None

    @property
    def tz(self):
        try:
            return timezones.parse_zone(self.zone)
        except timezones.TimezoneError:
            return config.REMINDER_TIMEZONE  # The zone database dropped it

    @property
    def schedule(self) -> reminders.Schedule | None:
        return reminders.Schedule.from_storage(self.days, self.time, self.every_weeks) if self.days else None

    @property
    def extra(self) -> datetime | None:
        return datetime.fromisoformat(self.extra_at) if self.extra_at else None

    @property
    def skipped_dates(self) -> frozenset[date]:
        return frozenset(date.fromisoformat(day) for day in self.skipped.split(",") if day)

    def next_after(self, moment: datetime) -> datetime | None:
        """The first screening after `moment`. Works it out; changes nothing."""
        return screenings.next_screening(moment, self.tz, self.schedule,
                                         date.fromisoformat(self.anchor) if self.anchor else None,
                                         self.extra, self.skipped_dates)

    def describe(self, at: datetime) -> str:
        """"Saturdays at 20:00, London (GMT) time" or "A one-off"."""
        if self.schedule is None:
            return "A one-off"
        return f"{self.schedule.describe()}, {timezones.describe_zone(self.tz, at)} time"


COLUMNS = ("guild_id, channel_id, created_by, zone, days, time, every_weeks, anchor, extra_at, skipped, lead_minutes, "
           "reminded_for")


def get_night(guild_id: int) -> Night | None:
    row = db.conn.execute(f"SELECT {COLUMNS} FROM movie_schedules WHERE guild_id = ?", (guild_id,)).fetchone()
    return Night(*row) if row else None


def all_nights() -> list[Night]:
    return [Night(*row) for row in db.conn.execute(f"SELECT {COLUMNS} FROM movie_schedules")]


def next_screening(guild_id: int) -> datetime | None:
    """When the next movie night is, or None. Read-only."""
    night = get_night(guild_id)
    return night.next_after(datetime.now(timezone.utc)) if night else None


def save_night(guild_id: int, channel_id: int, user_id: int, tz, schedule: reminders.Schedule | None,
               anchor: date | None, extra: datetime | None, lead_minutes: int) -> None:
    """A new schedule, replacing any old one (and what was skipped or moved in it)."""
    days, clock, every_weeks = schedule.to_storage() if schedule else (None, None, None)
    db.conn.execute(
        "INSERT OR REPLACE INTO movie_schedules (guild_id, channel_id, created_by, zone, days, time, every_weeks, anchor,"
        " extra_at, skipped, lead_minutes, reminded_for, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, NULL, ?)",
        (guild_id, channel_id, user_id, timezones.zone_id(tz), days, clock, every_weeks,
         anchor.isoformat() if anchor else None, stamp(extra), lead_minutes,
         datetime.now(timezone.utc).isoformat(timespec="seconds")))
    db.conn.commit()


def change_night(night: Night, extra: datetime | None, skipped: frozenset[date]) -> None:
    """A screening moved or skipped. Dates long gone are dropped from the skipped list as it's saved."""
    today = datetime.now(timezone.utc).astimezone(night.tz).date()
    kept = sorted(day.isoformat() for day in skipped if day >= today - timedelta(days=1))
    db.conn.execute("UPDATE movie_schedules SET extra_at = ?, skipped = ? WHERE guild_id = ?",
                    (stamp(extra), ",".join(kept), night.guild_id))
    db.conn.commit()


def delete_night(guild_id: int) -> None:
    db.conn.execute("DELETE FROM movie_schedules WHERE guild_id = ?", (guild_id,))
    db.conn.commit()


def stamp(moment: datetime | None) -> str | None:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds") if moment else None


# --- Opting in to reminders ---
def subscribers(guild_id: int) -> list[int]:
    return [user for (user,) in db.conn.execute(
        "SELECT user_id FROM movie_night_reminders WHERE guild_id = ? ORDER BY rowid", (guild_id,))]


def toggle_reminders(guild_id: int, user_id: int) -> bool:
    """Opt in, or out if already in. Whether they're in now."""
    if user_id in subscribers(guild_id):
        db.conn.execute("DELETE FROM movie_night_reminders WHERE guild_id = ? AND user_id = ?", (guild_id, user_id))
        db.conn.commit()
        return False
    db.conn.execute("INSERT INTO movie_night_reminders (guild_id, user_id) VALUES (?, ?)", (guild_id, user_id))
    db.conn.commit()
    return True


class RemindButton(discord.ui.DynamicItem[discord.ui.Button], template=r"movienight:remind"):
    """🔔 Remind me, on movie night's posts: in or out of the reminders, told privately."""

    def __init__(self):
        super().__init__(discord.ui.Button(label="Remind me", emoji=REMINDER_EMOJI,
                                           style=discord.ButtonStyle.secondary, custom_id="movienight:remind"))

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls()

    async def callback(self, interaction: discord.Interaction):
        await answer_remind(interaction)


async def answer_remind(interaction: discord.Interaction) -> None:
    if toggle_reminders(interaction.guild_id, interaction.user.id):
        night = get_night(interaction.guild_id)
        lead = reminders.describe_lead(night.lead_minutes if night else DEFAULT_LEAD)
        text = f"{REMINDER_EMOJI} You'll get a ping {lead} each movie night. Press it again to stop."
    else:
        text = "🔕 No more movie night pings for you. Press it again to start them."
    await interaction.response.send_message(text, ephemeral=True)


# --- What's shown ---
def when_text(moment: datetime) -> str:
    """Discord's own timestamps: the full date and time in each person's own timezone and language, and a countdown
    that keeps itself up to date."""
    return f"<t:{int(moment.timestamp())}:F> (<t:{int(moment.timestamp())}:R>)"


def screening_line(guild_id: int, label: str = "Next movie night") -> str | None:
    """"📅 **Next movie night:** <date> (<in 3 days>)", for /nowplaying and votes; None if nothing's scheduled."""
    when = next_screening(guild_id)
    return f"📅 **{label}:** {when_text(when)}" if when else None


def runtime_text(minutes: int) -> str:
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins:02d}m" if hours else f"{mins}m"


def card(guild_id: int, night: Night, when: datetime) -> tuple[discord.Embed, discord.ui.View]:
    """The next screening and the film that's on (or TBC), with its poster and running time if TMDB has them. Only
    reads: the poster and time come from what was looked up when the film was lined up."""
    film = movie.current_movie(guild_id)
    embed = discord.Embed(title=f"{EMOJI} Next movie night", color=COLOUR,
                          description=f"**<t:{int(when.timestamp())}:F>**\n<t:{int(when.timestamp())}:R>")
    if film:
        label = f"[{film.label}](<{film.link}>)" if film.link else film.label
        embed.add_field(name="Film", value=label, inline=False)
        found, _ = movie.cached_providers(film.title)
        if found and found.runtime:
            ends = when + timedelta(minutes=found.runtime)
            embed.add_field(name="Running time", value=f"{runtime_text(found.runtime)} (over about "
                                                       f"<t:{int(ends.timestamp())}:t>)")
        if found and found.poster:
            embed.set_thumbnail(url=found.poster)
    else:
        embed.add_field(name="Film", value="**TBC**: nothing's lined up yet. `/nowplaying vote` or `/nowplaying set` "
                                           "picks one.", inline=False)
    embed.add_field(name="When", value=night.describe(when), inline=False)
    embed.set_footer(text=f"{REMINDER_EMOJI} Remind me for a ping {reminders.describe_lead(night.lead_minutes)}. "
                          "Times are shown in your own timezone.")
    view = movie.film_view(film) or discord.ui.View(timeout=None)
    view.add_item(RemindButton())
    return embed, view


NOTHING = f"{EMOJI} No movie night's scheduled. `/nowplaying schedule set` sets one: `saturday 8pm` or `saturdays 8pm`."


def can_change(member: discord.Member, night: Night) -> bool:
    return member.id == night.created_by or member.guild_permissions.manage_messages


async def tell_everyone(ctx: commands.Context, text: str) -> None:
    """A change to movie night, in the reply: everyone who's asked for reminders is pinged (but whoever made it)."""
    people = [user for user in subscribers(ctx.guild.id) if user != ctx.author.id]
    pings = " ".join(f"<@{user}>" for user in people)
    await ctx.send(f"{text} {pings}".strip(), allowed_mentions=discord.AllowedMentions(
        users=[discord.Object(id=user) for user in people], everyone=False, roles=False))


async def night_to_change(ctx: commands.Context) -> Night | None:
    """This server's schedule, if there is one and they may change it; otherwise says why not."""
    night = get_night(ctx.guild.id)
    if night is None or night.next_after(datetime.now(timezone.utc)) is None:
        await ctx.send(NOTHING, ephemeral=True)
        return None
    if not can_change(ctx.author, night):
        await ctx.send(f"Only <@{night.created_by}>, who set it, or a moderator can change movie night.",
                       ephemeral=True, allowed_mentions=NO_PINGS)
        return None
    return night


# --- Commands ---
# Added to /nowplaying in setup (not here): movie's group is the one the bot has, however often features reload.
@commands.hybrid_group(name="schedule", fallback="show", invoke_without_command=True,
                       description="When the next movie night is and what's on; or set, move, skip or cancel it.")
@commands.guild_only()
async def np_schedule(ctx: commands.Context):
    """When movie night is, one-off or every week, and what's on. **show** (or just `/nowplaying schedule`) posts the
    next one: the date and time in everyone's own timezone, a countdown, the film that's lined up (its poster and
    running time, if TMDB has them) or *TBC*, a ⚠️ Content warnings button (just you see them) and 🔔 Remind me.
    Asking never changes anything.

    **set** `when:`: a one-off (`saturday 8pm`, `6 dec 8pm`, `tomorrow 19:30`) or recurring (`saturdays at 8pm`,
    `every other friday 7:30pm`, `fridays 8pm from 12 dec`). Add a warning for the reminders, `1 hour before`
    (otherwise 30 minutes). It's in your `/timezone` (or the bot's), and stays 8pm there when the clocks change.
    **reschedule** `when:` moves just the next screening (`sunday 8pm`, `13 dec 7pm`, or `9pm` for the same day later);
    a recurring one carries on as normal after. **skip** skips the next one of a recurring schedule. **cancel** removes
    the schedule. Changes ping everyone who's pressed 🔔 Remind me; only whoever set it, or a mod, can make them.

    The film is separate: changing it doesn't move movie night, and moving movie night doesn't touch the film, its
    predictions or bingo. `/nowplaying` and votes say when it is. Typed: `!np schedule set saturdays 8pm`."""
    await schedule_show.callback(ctx)


@np_schedule.command(name="show", description="When the next movie night is, and what we're watching.",
                     with_app_command=False, extras={"merged_into": "nowplaying schedule show"})
async def schedule_show(ctx: commands.Context):
    night = get_night(ctx.guild.id)
    when = night.next_after(datetime.now(timezone.utc)) if night else None
    if when is None:
        await ctx.send(NOTHING, allowed_mentions=NO_PINGS)
        return
    embed, view = card(ctx.guild.id, night, when)
    await ctx.send(embed=embed, view=view, allowed_mentions=NO_PINGS)


@np_schedule.command(name="set", description="Set movie night: a one-off (saturday 8pm) or recurring (saturdays 8pm).")
@app_commands.describe(when="e.g. saturday 8pm · 6 dec 8pm · saturdays at 8pm · every other friday 7:30pm, 1 hour before")
async def schedule_set(ctx: commands.Context, *, when: str):
    existing = get_night(ctx.guild.id)
    now = datetime.now(timezone.utc)
    if existing and existing.next_after(now) and not can_change(ctx.author, existing):
        await ctx.send(f"Movie night's already set. Only <@{existing.created_by}>, who set it, or a moderator can "
                       "change it.", ephemeral=True, allowed_mentions=NO_PINGS)
        return
    tz = user_zones.get_user_zone(ctx.author.id) or config.REMINDER_TIMEZONE
    try:
        text, lead = reminders.split_lead(when)
        schedule, anchor, extra = None, None, None
        if screenings.is_recurring(text):
            schedule, anchor = screenings.parse_recurring(text, now, tz)
        else:
            extra = screenings.parse_once(text, now, tz)
    except ScheduleError as error:
        await ctx.send(str(error), ephemeral=True)
        return
    save_night(ctx.guild.id, ctx.channel.id, ctx.author.id, tz, schedule, anchor, extra,
               DEFAULT_LEAD if lead is None else lead)
    night = get_night(ctx.guild.id)
    log.info("[%s] %s set movie night: %s", ctx.guild.name, ctx.author, night.describe(now))
    embed, view = card(ctx.guild.id, night, night.next_after(now))
    await ctx.send(f"{EMOJI} Movie night's set." + (" It replaces the old schedule." if existing else ""),
                   embed=embed, view=view, allowed_mentions=NO_PINGS)


@np_schedule.command(name="reschedule", description="Move the next movie night (sunday 8pm, 13 dec 7pm, or 9pm).")
@app_commands.describe(when="When it's moving to: sunday 8pm · 13 dec 7pm · 9pm (the same day)")
async def schedule_reschedule(ctx: commands.Context, *, when: str):
    night = await night_to_change(ctx)
    if night is None:
        return
    now, tz = datetime.now(timezone.utc), night.tz
    upcoming = night.next_after(now)
    try:
        clock = reminders.parse_clock(when)  # Just a time: the same day, later or earlier
    except ScheduleError:
        clock = None
    try:
        if clock:
            moved = datetime.combine(upcoming.astimezone(tz).date(), time(*clock), tzinfo=tz)
            if moved <= now:
                raise ScheduleError(f"{moved:%H:%M} on {moved:%a %d %b} has already gone.")
            moved = moved.astimezone(timezone.utc)
        else:
            moved = screenings.parse_once(when, now, tz)
    except ScheduleError as error:
        await ctx.send(str(error), ephemeral=True)
        return
    skipped = night.skipped_dates
    if night.schedule and upcoming != night.extra:
        skipped |= {upcoming.astimezone(tz).date()}  # The regular one it replaces
    change_night(night, moved, skipped)
    log.info("[%s] %s moved movie night to %s", ctx.guild.name, ctx.author, moved.isoformat())
    after = " Then back to normal." if night.schedule else ""
    await tell_everyone(ctx, f"🗓️ **Movie night has moved** (by <@{ctx.author.id}>): from <t:{int(upcoming.timestamp())}:f> "
                             f"to {when_text(moved)}.{after}")


@np_schedule.command(name="skip", description="Skip the next movie night of a recurring schedule.")
async def schedule_skip(ctx: commands.Context):
    night = await night_to_change(ctx)
    if night is None:
        return
    if night.schedule is None:
        await ctx.send("It's a one-off: `/nowplaying schedule cancel` calls it off, or `reschedule` moves it.",
                       ephemeral=True)
        return
    now = datetime.now(timezone.utc)
    upcoming = night.next_after(now)
    if upcoming == night.extra:
        extra, skipped = None, night.skipped_dates  # A moved one: its regular date's left out already
    else:
        extra, skipped = night.extra, night.skipped_dates | {upcoming.astimezone(night.tz).date()}
    change_night(night, extra, skipped)
    log.info("[%s] %s skipped movie night on %s", ctx.guild.name, ctx.author, upcoming.isoformat())
    following = get_night(ctx.guild.id).next_after(now)
    await tell_everyone(ctx, f"⏭️ **No movie night** <t:{int(upcoming.timestamp())}:f> (skipped by <@{ctx.author.id}>). "
                             f"Next one: {when_text(following)}.")


@np_schedule.command(name="cancel", description="Remove movie night's schedule. The film stays lined up.")
async def schedule_cancel(ctx: commands.Context):
    night = await night_to_change(ctx)
    if night is None:
        return
    delete_night(ctx.guild.id)
    log.info("[%s] %s cancelled movie night's schedule", ctx.guild.name, ctx.author)
    await tell_everyone(ctx, f"🗑️ **Movie night's schedule is cancelled** (by <@{ctx.author.id}>). Whatever's lined up "
                             "stays lined up; `/nowplaying schedule set` sets a new one.")


# --- Reminders ---
async def send_reminder(night: Night, when: datetime) -> None:
    people = subscribers(night.guild_id)
    channel = common.bot.get_channel(night.channel_id)
    if not people or channel is None:
        return  # Opt-in: nobody's asked, so nothing's posted
    film = movie.current_movie(night.guild_id)
    what = f"**{film.label}**" if film else "Film TBC"
    starts = (f"starts <t:{int(when.timestamp())}:R> (<t:{int(when.timestamp())}:t>)" if night.lead_minutes
              else "is starting now")
    embed, view = card(night.guild_id, night, when)
    await channel.send(f"{EMOJI} **Movie night** {starts}! {what}. " + " ".join(f"<@{user}>" for user in people),
                       embed=embed, view=view,
                       allowed_mentions=discord.AllowedMentions(users=[discord.Object(id=u) for u in people],
                                                                everyone=False, roles=False))


async def remind_due(now: datetime) -> None:
    """Every schedule whose next screening is within its warning, and hasn't had its reminder, gets it. Marked first,
    so a failure can't ping twice."""
    for night in all_nights():
        when = night.next_after(now - REMIND_GRACE)
        if when is None or when - timedelta(minutes=night.lead_minutes) > now or night.reminded_for == stamp(when):
            continue
        db.conn.execute("UPDATE movie_schedules SET reminded_for = ? WHERE guild_id = ?", (stamp(when), night.guild_id))
        db.conn.commit()
        try:
            await send_reminder(night, when)
            log.info("Sent the movie night reminder for server %d", night.guild_id)
        except discord.HTTPException as error:
            log.warning("Couldn't send the movie night reminder for server %d: %s", night.guild_id, error)
        except Exception:  # One server's bug mustn't stop everyone else's reminders
            log.exception("Movie night reminder for server %d failed", night.guild_id)


@tasks.loop(seconds=30)
async def reminder_loop():
    await remind_due(datetime.now(timezone.utc))


@reminder_loop.before_loop
async def before_reminder_loop():
    await common.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    nowplaying = bot.get_command("nowplaying")  # movie's, loaded first
    nowplaying.remove_command(np_schedule.name)
    nowplaying.add_command(np_schedule)
    bot.add_dynamic_items(RemindButton)
    reminder_loop.start()


async def teardown(bot: commands.Bot):
    reminder_loop.cancel()
