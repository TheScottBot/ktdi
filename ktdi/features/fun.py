"""Spray, whospray, tdoi, loot, linux, blame, bribe, expunge, bail and rap sheets, plus the 💦 reaction and the
Champion Briber role.

"The Don" is the person chosen with /settings whospray_user: /whospray asks them who to spray, and /tdoi
(The Don Ordered It) is someone spraying themselves on the Don's orders.
"""

import asyncio
import random
import re
from collections import defaultdict, deque
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

from ktdi import common, config, db
from ktdi.common import NO_PINGS, get_member, log, plural
from ktdi.features import bread, committee, movie

SPRAY_GIF_URL = "https://klipy.com/gifs/spray-bottle-cat-spray-bottle"
SPRAY_WARN_GIF_URL = "https://klipy.com/gifs/spray-bottle-3"  # /spray warn:True: the bottle, not (yet) used
SPRAY_EMOJI = "💦"
LOOT_GIF_URL = "https://klipy.com/gifs/perception-check-tom-cardy"
# /bad is the non-violent telling-off; /badbonk is the violent one. Both put "Has been bad" on the rap sheet.
BAD_GIF_URLS = [
    "https://klipy.com/gifs/asian-guy-saying-no",
    "https://klipy.com/gifs/theoffice-michael-2",
    "https://klipy.com/gifs/knock-it-off-knock-it-out",
    "https://klipy.com/gifs/regular-show-benson-8",
    "https://klipy.com/gifs/daddys-home2-daddys-home2gifs-23",
]
FYIO_GIF_URLS = [
    "https://klipy.com/gifs/ferret-retreat-2",
]
PHRASING_GIF_URLS = [
    "https://klipy.com/gifs/archer-question",
    "https://klipy.com/gifs/hey-phrasing",
    "https://klipy.com/gifs/archer-sterling-archer-5",
    "https://klipy.com/gifs/phrasing-archer-1",
]
BADBONK_GIF_URLS = [
    "https://klipy.com/gifs/kanon-head-slap",
    "https://klipy.com/gifs/no-family-guy-2",
    "https://klipy.com/gifs/bad-kitty",
]
TOES_GIF_URL = "https://klipy.com/gifs/toes-test-water"
BREAD_TONGUE_GIF_URL = "https://klipy.com/gifs/moldy-french-toast-lick"
TOES_SECONDS = 5  # How long the cryptid is visible before it's gone.
SILENCE_SECONDS = 25  # !...: how long the bot types for, before saying nothing at all
GLIMPSE_ODDS = 1000  # One message in this many is looked at, briefly (no command: it just happens)
GLIMPSE_SECONDS = 10
GLIMPSE_EMOJI = "👁️"
WANDER_ODDS = 5000  # One message in this many, the hotdawg turns up on its own, in that channel


MEFR_IMAGE = Path(__file__).resolve().parent.parent / "assets" / "mefr.jpg"  # Cropped to the creature alone
HOTDAWG_IMAGE = Path(__file__).resolve().parent.parent / "assets" / "hotdawg.jpg"
NOSE_IMAGE = Path(__file__).resolve().parent.parent / "assets" / "nose.png"  # Attached, not linked, so it can't vanish.

HELP_CATEGORY = "💦 Rap sheet"  # loot and linux say otherwise.
FUN = {"category": "🎲 Fun"}

BLAME_LINES = [
    "This is {user}'s fault.",
    "After a thorough investigation, the committee blames {user}.",
    "{user} did this. Everyone saw it.",
    "Sources confirm: {user}.",
    "Not sure what happened, but it was definitely {user}.",
    "{user}, explain yourself.",
]

BRIBE_LINES = [
    "💰 {briber} slipped the committee **{amount}**. On review, this is actually {blamer}'s fault.",
    "💰 After receiving **{amount}** from {briber}, new evidence points to {blamer}.",
    "💰 {briber} paid **{amount}**. The committee now blames {blamer}. Justice is served.",
]

LINUX_LINES = [
    "{user}, what're your opinions on Linux?",
    "{user}, how much do you hate Linux? Scale of 1 to 10, and 10 isn't high enough.",
    "{user}, quick question: is Linux the worst thing ever made, or just top three?",
    "{user}, if Linux were a person, what would you say to it?",
    "{user}, how many times this week has Linux personally wronged you?",
    "{user}, describe your relationship with Linux in one word. Keep it PG.",
    "{user}, someone just said \"it's the year of the Linux desktop\". Thoughts?",
    "{user}, would you rather use Linux for a week or step on Lego for a week?",
    "{user}, on a scale from \"mildly annoyed\" to \"burn it all down\", where does Linux sit today?",
    "{user}, what's your favourite thing about Linux? Trick question, we know the answer.",
    "{user}, how do you feel when someone says \"just compile it from source\"?",
    "{user}, if you had to explain your hatred of Linux to a child, how would you do it?",
    "{user}, we're taking a poll: how much do you hate Linux right now?",
    "{user}, Linux says hi. Would you like to say anything back?",
]

WHOSPRAY_LINES = [
    "{user}, the spray bottle is loaded. Who's getting it?",
    "{user}, who's been a degenerate lately? Name names.",
    "{user}, you've been handed the spray bottle. Choose wisely.",
    "{user}, somebody needs spraying. Who?",
    "{user}, the committee requests your judgement: who gets sprayed?",
    "{user}, point the bottle. Who's first?",
    "{user}, if you could spray one person right now, who would it be?",
    "{user}, the bottle is full and the day is young. Who's getting sprayed?",
    "{user}, justice needs a target. Who?",
    "{user}, pick a degenerate. Any degenerate.",
    "{user}, it's spray o'clock. Who's it going to be?",
    "{user}, who's earned a spritz today?",
]

EXPUNGE_LINES = [
    "💰 {user} slipped the committee **{amount}** and one spray quietly disappeared from their record.",
    "💰 After a generous **{amount}** donation from {user}, the committee has no record of that spray.",
    "💰 {user} paid **{amount}**. What spray? There was never any spray.",
    "💰 **{amount}** changes hands. {user}'s rap sheet is now one spray lighter.",
]

BAIL_LINES = [
    "🔓 {payer} posted **{amount}** bail. One spray is off {target}'s record.",
    "🔓 {payer} paid the committee **{amount}** to clear one of {target}'s sprays. Friendship.",
    "🔓 **{amount}** later, {target} has one less spray, courtesy of {payer}.",
    "🔓 {payer} thought one of {target}'s sprays was unfair, and put **{amount}** where their mouth is.",
]

NO_DON = ("There's no Don on this server yet. Only the people listed in the bot's `WHOSPRAY_ADMIN_IDS` "
          "can choose one, with `/settings whospray_user`.")

# Recent message authors per channel, used to pick someone to blame.
recent_speakers: dict[int, deque[int]] = defaultdict(lambda: deque(maxlen=50))

# Most recent blame per channel: channel_id -> (blamer_id, blamed_id).
last_blame: dict[int, tuple[int, int]] = {}


# --- Sprays and bribes (read through db.scope, so shared servers pool them) ---
def record_spray(guild_id: int, user_id: int) -> int:
    db.conn.execute(
        """
        INSERT INTO sprays (guild_id, user_id, count) VALUES (?, ?, 1)
        ON CONFLICT (guild_id, user_id) DO UPDATE SET count = count + 1
        """,
        (guild_id, user_id),
    )
    db.conn.commit()
    return get_spray_count(guild_id, user_id)


def take_spray(guild_id: int, user_id: int, sprayer_id: int) -> tuple[bool, str]:
    """Every spray lands here: it goes on their record unless their /insurance covers it. Returns whether insurance
    covered it, and a line to add to the spray's message ("" if there's nothing to say)."""
    from ktdi.features import insurance  # Here, not at the top: insurance needs this module first.
    covered, note = insurance.adjudicate(guild_id, user_id, sprayer_id)
    if not covered:
        record_spray(guild_id, user_id)
    return covered, f"\n{note}" if note else ""


def _scoped_sum(table: str, guild_id: int, user_id: int, column: str = "user_id", summed: str = "count") -> int:
    where, params = db.scope(guild_id)
    row = db.conn.execute(f"SELECT COALESCE(SUM({summed}), 0) FROM {table} WHERE {where} AND {column} = ?",
                          (*params, user_id)).fetchone()
    return row[0]


def get_spray_count(guild_id: int, user_id: int) -> int:
    """Sprays on someone's record: every spray, minus the ones expunged (by them) or bailed (by others), plus or
    minus their spray futures (/sprayfutures: lost stakes go on, winnings come off)."""
    removed = get_expunge_count(guild_id, user_id) + get_bails_received(guild_id, user_id)
    lost, won = get_futures_totals(guild_id, user_id)
    return max(_scoped_sum("sprays", guild_id, user_id) + lost - won - removed, 0)


def get_futures_totals(guild_id: int, user_id: int) -> tuple[int, int]:
    """(sprays put on their record by lost futures, sprays taken off by won ones)."""
    where, params = db.scope(guild_id)
    row = db.conn.execute(
        f"SELECT COALESCE(SUM(CASE WHEN outcome = 'lost' THEN amount END), 0), "
        f"COALESCE(SUM(CASE WHEN outcome = 'won' THEN paid END), 0) FROM spray_futures WHERE {where} AND bettor_id = ?",
        (*params, user_id)).fetchone()
    return row[0], row[1]


def get_futures_record(guild_id: int, user_id: int) -> tuple[int, int]:
    """(spray futures won, lost)."""
    where, params = db.scope(guild_id)
    row = db.conn.execute(
        f"SELECT COUNT(CASE WHEN outcome = 'won' THEN 1 END), COUNT(CASE WHEN outcome = 'lost' THEN 1 END) "
        f"FROM spray_futures WHERE {where} AND bettor_id = ?", (*params, user_id)).fetchone()
    return row[0], row[1]


async def after_spray(guild_id: int, target_id: int, sprayer_id: int, channel_id: int,
                      covered: bool = False, allspray: bool = False) -> None:
    """Every spray (/spray, 💦, /tdoi) goes through here, so spray futures on the target can pay out, and it can
    count towards a war (/wars)."""
    from ktdi.features import futures, wars  # Here, not at the top: they need this module first.
    for settled_channel_id, text in futures.settle_on_spray(guild_id, target_id, sprayer_id):
        channel = common.bot.get_channel(settled_channel_id)
        if channel is not None:
            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass  # Settled in the database either way; the announcement is a bonus.
    await wars.hostility(guild_id, channel_id, sprayer_id, target_id, "spray", covered,
                         detail=wars.ALLSPRAY if allspray else None)  # An /allspray's: a police action, or a riot


def record_bail(guild_id: int, user_id: int, paid_by: int) -> None:
    db.conn.execute(
        """
        INSERT INTO spray_bails (guild_id, user_id, paid_by, count) VALUES (?, ?, ?, 1)
        ON CONFLICT (guild_id, user_id, paid_by) DO UPDATE SET count = count + 1
        """,
        (guild_id, user_id, paid_by),
    )
    db.conn.commit()


def get_bails_received(guild_id: int, user_id: int) -> int:
    return _scoped_sum("spray_bails", guild_id, user_id)


def get_bails_given(guild_id: int, user_id: int) -> int:
    return _scoped_sum("spray_bails", guild_id, user_id, column="paid_by")


def record_expunge(guild_id: int, user_id: int) -> None:
    # Recorded, not deleted: the sprays stay where they were, and the rap sheet shows the net total.
    db.conn.execute(
        """
        INSERT INTO spray_expunges (guild_id, user_id, count) VALUES (?, ?, 1)
        ON CONFLICT (guild_id, user_id) DO UPDATE SET count = count + 1
        """,
        (guild_id, user_id),
    )
    db.conn.commit()


def get_expunge_count(guild_id: int, user_id: int) -> int:
    return _scoped_sum("spray_expunges", guild_id, user_id)


def record_don_order(guild_id: int, user_id: int) -> int:
    db.conn.execute(
        """
        INSERT INTO don_orders (guild_id, user_id, count) VALUES (?, ?, 1)
        ON CONFLICT (guild_id, user_id) DO UPDATE SET count = count + 1
        """,
        (guild_id, user_id),
    )
    db.conn.commit()
    return get_don_order_count(guild_id, user_id)


def record_bad(guild_id: int, user_id: int) -> int:
    db.conn.execute(
        """
        INSERT INTO bad_counts (guild_id, user_id, count) VALUES (?, ?, 1)
        ON CONFLICT (guild_id, user_id) DO UPDATE SET count = count + 1
        """,
        (guild_id, user_id),
    )
    db.conn.commit()
    return get_bad_count(guild_id, user_id)


def get_bad_count(guild_id: int, user_id: int) -> int:
    return _scoped_sum("bad_counts", guild_id, user_id)


def record_spray_warning(guild_id: int, user_id: int) -> None:
    db.conn.execute("INSERT INTO spray_warnings (guild_id, user_id, count) VALUES (?, ?, 1) "
                    "ON CONFLICT (guild_id, user_id) DO UPDATE SET count = count + 1", (guild_id, user_id))
    db.conn.commit()


def get_spray_warning_count(guild_id: int, user_id: int) -> int:
    return _scoped_sum("spray_warnings", guild_id, user_id)


def record_phrasing(guild_id: int, user_id: int) -> None:
    db.conn.execute("INSERT INTO phrasing_counts (guild_id, user_id, count) VALUES (?, ?, 1) "
                    "ON CONFLICT (guild_id, user_id) DO UPDATE SET count = count + 1", (guild_id, user_id))
    db.conn.commit()


def get_phrasing_count(guild_id: int, user_id: int) -> int:
    return _scoped_sum("phrasing_counts", guild_id, user_id)


def record_allspray(guild_id: int, sprayer_id: int, caught_ids: list[int]) -> None:
    """One /allspray: the sprayer started one, and everyone it hit was caught in one (insurance or not: they were
    there)."""
    rows = [(guild_id, sprayer_id, 0, 1)] + [(guild_id, user_id, 1, 0) for user_id in caught_ids]
    db.conn.executemany("INSERT INTO allspray_counts (guild_id, user_id, caught, started) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT (guild_id, user_id) DO UPDATE SET caught = caught + excluded.caught, "
                        "started = started + excluded.started", rows)
    db.conn.commit()


def get_allspray_counts(guild_id: int, user_id: int) -> tuple[int, int]:
    """(times caught in an /allspray, times they started one)."""
    return (_scoped_sum("allspray_counts", guild_id, user_id, "user_id", "caught"),
            _scoped_sum("allspray_counts", guild_id, user_id, "user_id", "started"))


# How the rap sheet puts it, a different way each time it's shown
CAUGHT_LINES = [
    "🚨 Was part of an unruly group {times}.",
    "🚨 Rounded up with the usual suspects {times}.",
    "🚨 Kettled {times}.",
    "🚨 Caught up in a mass spraying {times}.",
    "🚨 Found in the wrong crowd {times}.",
    "🚨 Arrested in a general sweep of the premises {times}.",
]
STARTED_LINES = [
    "📢 Incited {riots}.",
    "📢 Read the Riot Act to the whole server {times}.",
    "📢 Sprayed the lot of them {times}.",
    "📢 Ringleader of {riots}.",
]


def get_don_order_count(guild_id: int, user_id: int) -> int:
    return _scoped_sum("don_orders", guild_id, user_id)


def record_bribe(guild_id: int, user_id: int, amount: int) -> None:
    db.conn.execute(
        """
        INSERT INTO bribes (guild_id, user_id, count, total) VALUES (?, ?, 1, ?)
        ON CONFLICT (guild_id, user_id) DO UPDATE SET count = count + 1, total = total + excluded.total
        """,
        (guild_id, user_id, amount),
    )
    db.conn.commit()


def get_bribe_stats(guild_id: int, user_id: int) -> tuple[int, int]:
    where, params = db.scope(guild_id)
    row = db.conn.execute(f"SELECT COALESCE(SUM(count), 0), COALESCE(SUM(total), 0) FROM bribes WHERE {where} AND user_id = ?",
                          (*params, user_id)).fetchone()
    return row[0], row[1]


def get_top_briber(guild_id: int) -> int | None:
    where, params = db.scope(guild_id)
    row = db.conn.execute(f"SELECT user_id FROM bribes WHERE {where} GROUP BY user_id ORDER BY SUM(total) DESC, user_id LIMIT 1",
                          params).fetchone()
    return row[0] if row else None


def get_briber_role_holder(guild_id: int) -> int | None:
    row = db.conn.execute("SELECT user_id FROM briber_role_holders WHERE guild_id = ?", (guild_id,)).fetchone()
    return row[0] if row else None


def set_briber_role_holder(guild_id: int, user_id: int) -> None:
    db.conn.execute(
        "INSERT INTO briber_role_holders (guild_id, user_id) VALUES (?, ?)"
        " ON CONFLICT (guild_id) DO UPDATE SET user_id = excluded.user_id",
        (guild_id, user_id),
    )
    db.conn.commit()


async def update_briber_role(guild: discord.Guild) -> None:
    """Move the briber role to the server's biggest briber. Does nothing if the role or permission is missing."""
    role = discord.utils.get(guild.roles, name=config.BRIBER_ROLE_NAME)
    top_id = get_top_briber(guild.id)
    if role is None or top_id is None:
        return
    previous_id = get_briber_role_holder(guild.id)
    try:
        if previous_id and previous_id != top_id:
            previous = await get_member(guild, previous_id)
            if previous and role in previous.roles:
                await previous.remove_roles(role, reason="No longer the biggest briber")
                log.info("[%s] Took %r from %s", guild.name, config.BRIBER_ROLE_NAME, previous)
        top = await get_member(guild, top_id)
        if top and role not in top.roles:
            await top.add_roles(role, reason="Biggest briber")
            log.info("[%s] Gave %r to %s", guild.name, config.BRIBER_ROLE_NAME, top)
        set_briber_role_holder(guild.id, top_id)
    except discord.HTTPException as error:
        # Usually missing Manage Roles, or the role sits above the bot's own role.
        log.warning("[%s] Couldn't update %r role: %s", guild.name, config.BRIBER_ROLE_NAME, error)


# --- Commands ---
@commands.hybrid_command(name="spray", description="Spray the degenerate.")
@commands.guild_only()
@app_commands.describe(target="Optional: who's getting sprayed (it goes on their rap sheet)",
                       warn="Just a warning: show them the bottle, without spraying. Off unless you say so")
async def spray(ctx: commands.Context, target: discord.Member | None = None, warn: bool = False):
    """Posts the spray bottle. Name someone (`/spray @dave`) and it goes on their rap sheet, unless their spray
    insurance covers it (`/insurance`). Typed, reply to someone's message with `!spray` to spray whoever wrote it.
    Reacting 💦 to a message does the same. Enough sprays, bads and bonks in one channel in a few minutes and the
    committee writes it up as a war (`/wars`).

    `warn:True` is a warning shot: they're shown the bottle, not sprayed. It isn't a spray (insurance, spray futures
    and wars don't hear about it), but the rap sheet remembers how many times they came close. Typed:
    `!spray @dave yes`, or reply to them with `!spray yes`."""
    target = target or await replied_author(ctx)
    if warn:
        if target is None:
            await ctx.send(SPRAY_WARN_GIF_URL)
            return
        record_spray_warning(ctx.guild.id, target.id)
        await ctx.send(f"⚠️ {target.mention}, this is your warning. {SPRAY_WARN_GIF_URL}")
        return
    if target is None:
        await ctx.send(SPRAY_GIF_URL)
        return
    covered, note = take_spray(ctx.guild.id, target.id, ctx.author.id)
    try:
        await ctx.send(f"{target.mention} {SPRAY_GIF_URL}{note}")
    finally:  # It happened (it's on their rap sheet), even if the reply didn't get out: so it counts
        await after_spray(ctx.guild.id, target.id, ctx.author.id, ctx.channel.id, covered)


async def replied_to(ctx: commands.Context) -> discord.Message | None:
    """The message a typed command was sent as a reply to, if it was (slash commands can't be replies)."""
    reference = ctx.message.reference if ctx.interaction is None and ctx.message else None
    if reference is None:
        return None
    if isinstance(reference.resolved, discord.Message):
        return reference.resolved
    try:
        return await ctx.channel.fetch_message(reference.message_id)
    except (discord.HTTPException, KeyError, AttributeError):
        return None


async def replied_author(ctx: commands.Context) -> discord.abc.User | None:
    """Whoever wrote the message a typed command replies to (not a bot): `!spray` as a reply sprays them."""
    message = await replied_to(ctx)
    return message.author if message is not None and not message.author.bot else None


MENTION_RE = re.compile(r"<@!?(\d+)>")
ROLE_MENTION_RE = re.compile(r"<@&(\d+)>")


def spared(guild: discord.Guild, text: str | None) -> set[int]:
    """Everyone named in what was typed (@someone, or an @role's members), to be left out of an /allspray."""
    text = text or ""
    ids = {int(found) for found in MENTION_RE.findall(text)}
    for role_id in ROLE_MENTION_RE.findall(text):
        role = guild.get_role(int(role_id))
        ids |= {member.id for member in (role.members if role else [])}
    return ids


def name_of(guild: discord.Guild, user_id: int) -> str:
    member = guild.get_member(user_id)
    return member.display_name if member else f"user {user_id}"


def and_list(items: list[str]) -> str:
    """"a", "a and b", "a, b and c"."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


@commands.hybrid_command(name="allspray", description="Spray the whole server, except anyone you name.")
@commands.guild_only()
@app_commands.describe(exclude="Who to spare: @them (as many as you like, or an @role). Empty: nobody",
                       ping="Notify everyone sprayed? Off unless you say so")
async def allspray(ctx: commands.Context, *, exclude: str | None = None, ping: bool = False):
    """Sprays everyone on the server at once (not bots, and not you), except anyone you spare: `/allspray exclude:@dave
    @pat`, or a whole role (`exclude:@Mods`). Each spray goes on that person's rap sheet as a normal spray, unless their
    insurance covers it, and counts for spray futures and wars (it will start one). It's also an extra charge of its
    own: everyone caught in one was part of an unruly group, and you incited a riot. Nobody's pinged unless you add
    `ping:True`. Typed: `!allspray @dave @pat`, with `ping` anywhere in it to ping."""
    if not config.SERVER_MEMBERS:
        await ctx.send("💦 `/allspray` isn't set up on this bot: it needs to see the server's members (Server "
                       "Members Intent, then `SERVER_MEMBERS=true` in `.env`).", ephemeral=True)
        return
    if ctx.interaction is None and exclude and re.search(r"\bping\b", exclude, re.IGNORECASE):
        ping = True  # Typed: !allspray @dave ping
    spare = spared(ctx.guild, exclude) | {ctx.author.id}
    targets = [m for m in ctx.guild.members if not m.bot and m.id not in spare]
    if not targets:
        await ctx.send("💦 There's nobody left to spray.", ephemeral=True)
        return
    covered = []
    for member in targets:
        was_covered, _ = take_spray(ctx.guild.id, member.id, ctx.author.id)
        if was_covered:
            covered.append(member)
    record_allspray(ctx.guild.id, ctx.author.id, [member.id for member in targets])
    log.info("[%s] %s sprayed the whole server (%d), sparing %s", ctx.guild.name, ctx.author, len(targets),
             sorted(spare - {ctx.author.id}))
    # The spared by name, in code, so they're plainly not mentions: nobody mistakes them for the sprayed
    spared_names = [name_of(ctx.guild, user_id).replace("`", "ˋ") for user_id in sorted(spare - {ctx.author.id})]
    people = f"{len(targets)} {'person' if len(targets) == 1 else 'people'}"
    guilty = "is guilty and knows what they've done" if len(targets) == 1 else \
        "are all guilty and know what they've done"
    lines = [f"💦 **{ctx.author.mention} sprays the whole server!** {people} sprayed"
             + (f", sparing `{', '.join(spared_names)}`." if spared_names else "."),
             "",
             f"{and_list([member.mention for member in targets])} {guilty}.",
             SPRAY_GIF_URL]
    if covered:
        lines.append(f"-# 🛡️ Insurance covered {', '.join(member.mention for member in covered)}.")
    mentions = discord.AllowedMentions(users=targets) if ping else NO_PINGS
    for message in in_messages(lines):
        await ctx.send(message, allowed_mentions=mentions)
    for member in targets:
        await after_spray(ctx.guild.id, member.id, ctx.author.id, ctx.channel.id, member in covered, allspray=True)


@commands.hybrid_command(name="whospray", description="Ask the server's chosen sprayer who should get sprayed.")
@commands.guild_only()
async def whospray(ctx: commands.Context):
    """Asks the server's Don (chosen with `/settings whospray_user`) who should be sprayed. Only the Don is pinged."""
    asked = db.whospray_user(ctx.guild.id)  # The Don: only ever the person chosen in /settings whospray_user.
    if asked is None:
        await ctx.send(NO_DON, ephemeral=True)
        return
    line = random.choice(WHOSPRAY_LINES).format(user=f"<@{asked}>")
    # Ping only the person being asked.
    await ctx.send(f"{SPRAY_EMOJI} {line}\n-# Deliver it with `/spray @them`.",
                   allowed_mentions=discord.AllowedMentions(users=[discord.Object(id=asked)], everyone=False, roles=False))


@commands.hybrid_command(name="tdoi", description="The Don Ordered It: spray yourself, on the Don's orders.")
@commands.guild_only()
async def tdoi(ctx: commands.Context):
    """The Don Ordered It: spray yourself, on the Don's orders. It counts as a spray, and your rap sheet also counts how
    many times the Don made you do it. Needs a Don (`/settings whospray_user`)."""
    if db.whospray_user(ctx.guild.id) is None:
        await ctx.send(NO_DON, ephemeral=True)
        return
    _, note = take_spray(ctx.guild.id, ctx.author.id, ctx.author.id)  # It's still a spray...
    times = record_don_order(ctx.guild.id, ctx.author.id)  # ...and one more the Don made them do.
    log.info("[%s] %s sprayed themselves on the Don's orders", ctx.guild.name, ctx.author)
    await ctx.send(f"🤌 The Don ordered it. {ctx.author.mention} sprays themselves.\n{SPRAY_GIF_URL}\n"
                   f"-# That's {plural(times, 'time')} the Don has made them do it.{note}",
                   allowed_mentions=discord.AllowedMentions.none())
    await after_spray(ctx.guild.id, ctx.author.id, ctx.author.id, ctx.channel.id)  # By themselves, for any bets on it.


@commands.hybrid_command(name="loot", description="Declare that you're looting the body.", extras=FUN)
async def loot(ctx: commands.Context):
    """Announces that you're looting the body, with the perception-check GIF."""
    await ctx.send(LOOT_GIF_URL)


async def tell_off(ctx: commands.Context, user: discord.Member | None, gifs: list[str], weapon: str) -> None:
    """A random GIF from the list, at someone if named (which goes on their rap sheet as being bad, unless their
    /insurance covers it)."""
    gif = random.choice(gifs)
    user = user or await replied_author(ctx)  # Typed as a reply: at whoever wrote that
    if user is None:
        await ctx.send(gif)
        return
    note, covered = "", False
    if ctx.guild:
        from ktdi.features import insurance  # Here, not at the top: insurance needs this module first.
        covered, note = insurance.adjudicate(ctx.guild.id, user.id, ctx.author.id, kind="bad")
        if not covered:
            record_bad(ctx.guild.id, user.id)
    try:
        await ctx.send(f"{user.mention} {gif}" + (f"\n{note}" if note else ""))
    finally:  # It happened (it's on their rap sheet), even if the reply didn't get out: so it counts for a war
        if ctx.guild:
            from ktdi.features import wars  # Here, not at the top: wars needs this module first.
            await wars.hostility(ctx.guild.id, ctx.channel.id, ctx.author.id, user.id, weapon, covered)


@commands.hybrid_command(name="bad", description="Bad. Posts a random (non-violent) telling-off GIF.")
@app_commands.describe(user="Optional: who's being bad (it goes on their rap sheet)")
async def bad(ctx: commands.Context, user: discord.Member | None = None):
    """Posts a telling-off GIF. Name someone (`/bad @dave`), or typed, reply to their message with `!bad`, and it goes
    on their rap sheet as being bad (counted apart from sprays), unless their insurance covers it. Bads count towards
    wars (`/wars`)."""
    await tell_off(ctx, user, BAD_GIF_URLS, "bad")


def last_speaker(channel_id: int, besides: int) -> int | None:
    """Whoever spoke last in the channel, apart from `besides` (the one calling them out)."""
    return next((user_id for user_id in reversed(recent_speakers[channel_id]) if user_id != besides), None)


async def call_out_phrasing(guild: discord.Guild | None, caller: discord.abc.User, target_id: int | None, send,
                            channel_id: int | None = None) -> None:
    """Phrasing! A random GIF via `send(text)`, at whoever it's aimed at (which goes on their rap sheet)."""
    gif = random.choice(PHRASING_GIF_URLS)
    if target_id is None:
        await send(gif)
        return
    if guild:
        record_phrasing(guild.id, target_id)
        log.info("[%s] %s called out user %s for phrasing", guild.name, caller, target_id)
    await send(f"<@{target_id}> {gif}")


@commands.hybrid_command(name="phrasing", description="Phrasing! Call someone out (or whoever just spoke).")
@commands.guild_only()
@app_commands.describe(user="Who said it. Empty: whoever spoke last in the channel")
async def phrasing(ctx: commands.Context, user: discord.Member | None = None):
    """Phrasing! Posts an Archer GIF at someone, and it goes on their rap sheet as being called out for phrasing.
    Name them (`/phrasing @dave`), or leave it empty for whoever spoke last in the channel. Typed, reply to the
    offending message with `!phrasing`, or right-click it > Apps > **Phrasing**, to call out whoever wrote it."""
    replied = await replied_to(ctx) if user is None else None  # Typed as a reply: whoever wrote that
    if replied is not None and not replied.author.bot:
        async def reply(text):
            return await replied.reply(text)
        await call_out_phrasing(ctx.guild, ctx.author, replied.author.id, reply)
        return
    target = user.id if user and not user.bot else None if user else last_speaker(ctx.channel.id, ctx.author.id)
    await call_out_phrasing(ctx.guild, ctx.author, target, ctx.send)


@app_commands.context_menu(name="Phrasing")
@app_commands.guild_only()
async def phrasing_menu(interaction: discord.Interaction, message: discord.Message):
    """Right-click a message > Apps > Phrasing: calls out whoever wrote it, as a reply to it."""
    if message.author.bot:
        await interaction.response.send_message("Bots don't do innuendo. Officially.", ephemeral=True)
        return

    async def reply(text):
        await interaction.response.send_message("🫢 Called out.", ephemeral=True)
        try:
            return await message.reply(text)
        except discord.HTTPException:  # Can't reply there: say it in the channel instead
            return await interaction.followup.send(text)
    await call_out_phrasing(interaction.guild, interaction.user, message.author.id, reply)


@commands.hybrid_command(name="badbonk", description="Bad, with a bonk. Posts a random (violent) telling-off GIF.")
@app_commands.describe(user="Optional: who's getting bonked (it goes on their rap sheet as being bad)")
async def badbonk(ctx: commands.Context, user: discord.Member | None = None):
    """The violent version of `/bad`: a bonk. It counts as being bad on the rap sheet, just like `/bad`. Typed,
    reply to someone's message with `!badbonk` to bonk whoever wrote it."""
    await tell_off(ctx, user, BADBONK_GIF_URLS, "badbonk")


# A cryptid: !-only, so it's not in Discord's slash menu; left off the /help list (extras["hidden"]); and gone again
# after a few seconds, along with the message that summoned it. Did you see it? No you didn't.
@commands.command(name="toenoyoudidnt", description="👣", extras={**FUN, "hidden": True})
async def toenoyoudidnt(ctx: commands.Context):
    await fleeting(ctx, TOES_GIF_URL)


# Bread tongue: the same, and best not looked at for long anyway.
@commands.command(name="bt", description="👅", extras={**FUN, "hidden": True})
async def bt(ctx: commands.Context):
    await fleeting(ctx, BREAD_TONGUE_GIF_URL)


async def fleeting(ctx: commands.Context, gif_url: str) -> None:
    """A GIF cryptid: the summoning goes at once (if the bot has Manage Messages), and the GIF after TOES_SECONDS."""
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    await ctx.send(gif_url, delete_after=TOES_SECONDS)


# Another cryptid, the same way: a sighting at a birthday party, gone before anyone can get a better look.
@commands.command(name="mefr", description="🧡", extras={**FUN, "hidden": True})
async def mefr(ctx: commands.Context):
    await sighting(ctx, MEFR_IMAGE)


@commands.command(name="hotdawg", description="🌭", extras={**FUN, "hidden": True})
async def hotdawg(ctx: commands.Context):
    await sighting(ctx, HOTDAWG_IMAGE)


async def sighting(ctx: commands.Context, image: Path) -> None:
    """A photo cryptid: the summoning goes at once, and the photo after TOES_SECONDS."""
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    if not image.exists():
        log.warning("A cryptid's image is missing: %s", image)
        return  # Nothing was seen. Nothing was ever there.
    await ctx.send(file=discord.File(image, filename=image.name), delete_after=TOES_SECONDS)


# A cryptid that's never seen at all: your message goes, the bot starts typing, and then it doesn't say anything.
@commands.command(name="...", aliases=["…"], description="…", extras={**FUN, "hidden": True})  # Phones turn ... into …
async def silence(ctx: commands.Context):
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    try:
        async with ctx.typing():
            await asyncio.sleep(SILENCE_SECONDS)
    except discord.HTTPException:
        pass  # Can't even type there: it was never here


# Not a command: now and then (one message in GLIMPSE_ODDS), something looks at a message, and then it doesn't.
async def glimpse(message: discord.Message):
    if message.guild is None or message.author.bot or random.randrange(GLIMPSE_ODDS):
        return
    try:
        await message.add_reaction(GLIMPSE_EMOJI)
        await asyncio.sleep(GLIMPSE_SECONDS)
        await message.remove_reaction(GLIMPSE_EMOJI, message.guild.me)
    except discord.HTTPException:
        pass  # No Add Reactions there, or the message went first


# Not a command either, and rarer: the hotdawg turns up on its own, where someone's just spoken, and leaves.
async def wander(message: discord.Message):
    if message.guild is None or message.author.bot or random.randrange(WANDER_ODDS) or not HOTDAWG_IMAGE.exists():
        return
    try:
        await message.channel.send(file=discord.File(HOTDAWG_IMAGE, filename=HOTDAWG_IMAGE.name),
                                   delete_after=TOES_SECONDS)
    except discord.HTTPException:
        pass  # Can't post there: it went somewhere else


# Typed only, and left off the /help lists (extras["unlisted"]), but not a secret: the README has it.
@commands.command(name="fyio", description="Fuck you, I'm out.", extras={**FUN, "unlisted": True})
async def fyio(ctx: commands.Context):
    """Fuck you, I'm out: for leaving a conversation with dignity, or at least at speed. Only typed (`!fyio`)."""
    await ctx.send(f"🚪 **{ctx.author.display_name} is out.**\n{random.choice(FYIO_GIF_URLS)}",
                   allowed_mentions=NO_PINGS)


@commands.hybrid_command(name="nose", description="The nose. You know the one.", extras=FUN)
@app_commands.describe(user="Optional: who it's for")
async def nose(ctx: commands.Context, user: discord.Member | None = None):
    if not NOSE_IMAGE.exists():
        log.warning("The /nose image is missing: %s", NOSE_IMAGE)
        await ctx.send("👃 The nose has gone missing.", ephemeral=True)
        return
    await ctx.send(user.mention if user else None, file=discord.File(NOSE_IMAGE, filename="nose.png"))


@commands.hybrid_command(name="rapsheet", description="See someone's sprays, bribes, expunges and bails.")
@commands.guild_only()
async def rapsheet(ctx: commands.Context, user: discord.Member | None = None):
    """Someone's record (yours, if you don't name anyone): sprays, times they've been bad, unruly groups and riots
    (/allspray), phrasing call-outs, expunges and bails, the Don's orders, sprays insurance covered, bribes, committee
    spending, called predictions, bingo wins, their 🍞 (one for each day they won How well do you 🍞?) and spray
    futures."""
    await send_rap_sheet(ctx, user or ctx.author)


# A cryptid: the rap sheet, with every last 🍞 in it, however many messages that takes. !-only and left off /help.
@commands.command(name="breadsheet", description="🍞", extras={"hidden": True})
@commands.guild_only()
async def breadsheet(ctx: commands.Context, user: discord.Member | None = None):
    await send_rap_sheet(ctx, user or ctx.author, unabridged_bread=True)


MESSAGE_LIMIT = 1900  # Discord's is 2,000 characters (counted as UTF-16, so a 🍞 is two): with room to spare


def message_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def in_messages(lines: list[str], limit: int = MESSAGE_LIMIT) -> list[str]:
    """Lines in as few messages as they fit in, and a line too long for one (a lot of 🍞) split across as many as
    it takes."""
    messages, current = [], ""
    for line in lines:
        while message_length(line) > limit:  # Split at a character, never mid-emoji
            cut = len(line)
            while message_length(line[:cut]) > limit:
                cut = cut * limit // message_length(line[:cut]) or 1
            if current:
                messages.append(current)
                current = ""
            messages.append(line[:cut])
            line = line[cut:]
        candidate = f"{current}\n{line}" if current else line
        if message_length(candidate) > limit:
            messages.append(current)
            candidate = line
        current = candidate
    return messages + [current] if current else messages


async def send_rap_sheet(ctx: commands.Context, user: discord.abc.User, unabridged_bread: bool = False) -> None:
    sprays = get_spray_count(ctx.guild.id, user.id)
    bribes, bribe_total = get_bribe_stats(ctx.guild.id, user.id)
    lines = []
    if sprays:
        lines.append(f"Sprayed {plural(sprays, 'time')}.")
    warnings = get_spray_warning_count(ctx.guild.id, user.id)
    if warnings:
        lines.append(f"⚠️ Came this close to being sprayed {plural(warnings, 'time')}.")
    times_bad = get_bad_count(ctx.guild.id, user.id)
    if times_bad:
        lines.append(f"🙅 Has been bad {plural(times_bad, 'time')}.")
    expunged = get_expunge_count(ctx.guild.id, user.id)
    if expunged:
        lines.append(f"🧽 Paid to have {plural(expunged, 'spray')} expunged.")
    bailed = get_bails_received(ctx.guild.id, user.id)
    if bailed:
        lines.append(f"🔓 Bailed out of {plural(bailed, 'spray')} by others.")
    bails_given = get_bails_given(ctx.guild.id, user.id)
    if bails_given:
        lines.append(f"🤝 Bailed others out {plural(bails_given, 'time')}.")
    from ktdi.features import insurance  # Here, not at the top: insurance needs this module first.
    claims = insurance.claims_text(ctx.guild.id, user.id)
    if claims:
        lines.append(f"🛡️ Insurance covered {claims}.")
    phrasing = get_phrasing_count(ctx.guild.id, user.id)
    if phrasing:
        lines.append(f"🫢 Has been called out for phrasing {plural(phrasing, 'time')}.")
    caught, started = get_allspray_counts(ctx.guild.id, user.id)
    if caught:
        lines.append(random.choice(CAUGHT_LINES).format(times=plural(caught, "time")))
    if started:
        lines.append(random.choice(STARTED_LINES).format(times=plural(started, "time"),
                                                         riots=f"{started} riot" + ("s" if started != 1 else "")))
    don_orders = get_don_order_count(ctx.guild.id, user.id)
    if don_orders:
        lines.append(f"🤌 Sprayed themselves on the Don's orders {plural(don_orders, 'time')}.")
    if bribes:
        lines.append(f"Bribed the committee {plural(bribes, 'time')} (${bribe_total:,} total).")
        if get_top_briber(ctx.guild.id) == user.id:
            lines.append("👑 Biggest briber" + (" across the shared servers." if db.is_shared(ctx.guild.id) else " in the server."))
    spent = committee.total_spent(ctx.guild.id, user.id)
    if spent:
        lines.append(f"🧾 Spent {committee.money(spent)} of the committee's funds.")
    called, predicted = movie.prediction_record(ctx.guild.id, user.id)
    if predicted:
        lines.append(f"🔮 Called it {plural(called, 'time')} (of {plural(predicted, 'movie prediction')}).")
    bingos = movie.bingo_win_count(ctx.guild.id, user.id)
    if bingos:
        lines.append(f"🎉 Won movie bingo {plural(bingos, 'time')}.")
    right, answered = bread.record(ctx.guild.id, user.id)
    if answered:
        lines.append(f"{bread.breads(right, unabridged_bread)} from How well do you 🍞? "
                     f"(right {right} of {answered}).")
    won, lost = get_futures_record(ctx.guild.id, user.id)
    if won or lost:
        sprays_on, sprays_off = get_futures_totals(ctx.guild.id, user.id)
        lines.append(f"📈 Spray futures: {won} won ({plural(sprays_off, 'spray')} off), "
                     f"{lost} lost ({plural(sprays_on, 'spray')} on).")
    if not lines:
        await ctx.send(f"📋 {user.display_name} has a clean record. Suspicious.")
        return
    heading = (f"🍞 **Bread sheet: {user.display_name}**" if unabridged_bread
               else f"📋 **Rap sheet: {user.display_name}**")
    for message in in_messages([heading, *lines]):
        await ctx.send(message)


@commands.hybrid_command(name="blame", description="Blame someone who's been talking recently.")
@commands.guild_only()
async def blame(ctx: commands.Context, *, reason: str | None = None):
    """Blames someone random who's spoken recently in this channel (you, if nobody has), with your reason if you give
    one. Whoever's blamed can pay to pass it back with `/bribe`."""
    candidates = set(recent_speakers[ctx.channel.id]) or {ctx.author.id}
    blamed_id = random.choice(list(candidates))
    last_blame[ctx.channel.id] = (ctx.author.id, blamed_id)
    log.info("[%s] %s blamed user %s", ctx.guild.name, ctx.author, blamed_id)
    line = random.choice(BLAME_LINES).format(user=f"<@{blamed_id}>")
    if reason:
        line = f"**{reason}**\n{line}"
    await ctx.send(line)


@commands.hybrid_command(name="bribe", description="Blamed? Pay to put the blame back on whoever blamed you.")
@commands.guild_only()
async def bribe(ctx: commands.Context, amount: commands.Range[int, 1, 1_000_000_000_000]):
    """Only for whoever was last blamed in the channel: pay the committee, and the blame goes back to whoever blamed you
    (who can bribe it back). It all goes on the rap sheet, and the biggest briber wears the 👑."""
    blame_record = last_blame.get(ctx.channel.id)
    if blame_record is None:
        await ctx.send("Nobody's been blamed here. Save your money.", ephemeral=True)
        return
    blamer_id, blamed_id = blame_record
    if ctx.author.id != blamed_id:
        await ctx.send(f"You're not the one being blamed, <@{blamed_id}> is. Nice try.", ephemeral=True)
        return
    if blamer_id == blamed_id:
        await ctx.send("You blamed yourself. There's nobody to pass it to.", ephemeral=True)
        return
    record_bribe(ctx.guild.id, ctx.author.id, amount)
    # Flip the blame, so the original blamer can counter-bribe.
    last_blame[ctx.channel.id] = (blamed_id, blamer_id)
    log.info("[%s] %s bribed $%s, blame moved to user %s", ctx.guild.name, ctx.author, f"{amount:,}", blamer_id)
    await ctx.send(
        random.choice(BRIBE_LINES).format(briber=ctx.author.mention, blamer=f"<@{blamer_id}>", amount=f"${amount:,}")
    )
    await update_briber_role(ctx.guild)


@commands.hybrid_command(name="expunge", description="Pay the committee to remove a spray from your own rap sheet.")
@commands.guild_only()
async def expunge(ctx: commands.Context, amount: commands.Range[int, 1, 1_000_000_000_000]):
    """Pay the committee to take one spray off your own rap sheet (if you've got one). It counts as a bribe, and your
    rap sheet shows how many you've had expunged."""
    if get_spray_count(ctx.guild.id, ctx.author.id) == 0:
        await ctx.send("Your record has no sprays on it. Keep your money.", ephemeral=True)
        return
    record_expunge(ctx.guild.id, ctx.author.id)
    record_bribe(ctx.guild.id, ctx.author.id, amount)  # Paying off the committee is still a bribe.
    left = get_spray_count(ctx.guild.id, ctx.author.id)
    log.info("[%s] %s paid $%s to expunge a spray", ctx.guild.name, ctx.author, f"{amount:,}")
    line = random.choice(EXPUNGE_LINES).format(user=ctx.author.mention, amount=f"${amount:,}")
    await ctx.send(f"{line}\n-# {plural(left, 'spray')} left on their record.",
                   allowed_mentions=discord.AllowedMentions.none())
    await update_briber_role(ctx.guild)


@commands.hybrid_command(name="bail", description="Pay the committee to remove a spray from someone else's rap sheet.")
@commands.guild_only()
@app_commands.describe(user="Whose spray to remove", amount="How much bail to post")
async def bail(ctx: commands.Context, user: discord.Member, amount: commands.Range[int, 1, 1_000_000_000_000]):
    """Pay the committee to take one spray off someone else's rap sheet, if you think it was unfair. It counts as your
    bribe, and both rap sheets remember it."""
    if user.id == ctx.author.id:
        await ctx.send("You can't bail yourself out. Use `/expunge` for your own record.", ephemeral=True)
        return
    if get_spray_count(ctx.guild.id, user.id) == 0:
        await ctx.send(f"{user.display_name} has no sprays on their record to bail them out of.", ephemeral=True)
        return
    record_bail(ctx.guild.id, user.id, ctx.author.id)
    record_bribe(ctx.guild.id, ctx.author.id, amount)  # Paying off the committee is still a bribe, by whoever paid.
    left = get_spray_count(ctx.guild.id, user.id)
    log.info("[%s] %s paid $%s bail for user %s", ctx.guild.name, ctx.author, f"{amount:,}", user.id)
    line = random.choice(BAIL_LINES).format(payer=ctx.author.mention, target=user.mention, amount=f"${amount:,}")
    await ctx.send(f"{line}\n-# {plural(left, 'spray')} left on their record.",
                   allowed_mentions=discord.AllowedMentions.none())
    await update_briber_role(ctx.guild)


@commands.hybrid_command(name="linux", description="Ask our resident Linux hater how they're feeling about Linux.",
                         extras=FUN)
async def linux(ctx: commands.Context):
    """Asks our resident Linux hater a random question about how they're feeling about Linux. Only they're pinged."""
    if not config.LINUX_HATER_ID:
        await ctx.send("Nobody's set up to be asked yet. Add their user ID as `LINUX_HATER_ID` in the bot's `.env`.",
                       ephemeral=True)
        return
    # Ping only the person being asked.
    await ctx.send(random.choice(LINUX_LINES).format(user=f"<@{config.LINUX_HATER_ID}>"),
                   allowed_mentions=discord.AllowedMentions(users=[discord.Object(id=config.LINUX_HATER_ID)],
                                                            everyone=False, roles=False))


# --- Listeners ---
async def remember_speaker(message: discord.Message):
    if message.guild and not message.author.bot:
        recent_speakers[message.channel.id].append(message.author.id)


async def spray_reaction(payload: discord.RawReactionActionEvent):
    # Reacting 💦 to a message sprays whoever sent it.
    bot = common.bot
    if str(payload.emoji) != SPRAY_EMOJI or payload.user_id == bot.user.id:
        return
    channel = bot.get_channel(payload.channel_id)
    if channel is None:
        return
    target, note, covered = "", "", False
    if payload.message_author_id:
        target = f"<@{payload.message_author_id}> "
        if payload.guild_id:
            covered, note = take_spray(payload.guild_id, payload.message_author_id, payload.user_id)
    reactor = payload.member or f"user {payload.user_id}"
    log.info("[%s] %s reacted %s, spraying user %s", channel.guild if payload.guild_id else "DM",
             reactor, SPRAY_EMOJI, payload.message_author_id)
    await channel.send(f"{target}{SPRAY_GIF_URL}{note}")
    if payload.message_author_id and payload.guild_id:
        await after_spray(payload.guild_id, payload.message_author_id, payload.user_id, payload.channel_id,
                          covered)


def main_help_lines() -> list[tuple[str, str]]:
    """Extra (category, line)s for the main /help list, for things that aren't commands."""
    return [(HELP_CATEGORY, f"React {SPRAY_EMOJI}: sprays whoever sent the message and adds to their rap sheet.")]


async def setup(bot: commands.Bot):
    # `nose` is written but not registered: Discord's sensitive-media filter blurs its image (and asks UK users for ID).
    # Add it back here to bring it back.
    for command in (spray, allspray, whospray, tdoi, loot, bad, badbonk, phrasing, fyio, toenoyoudidnt, bt, mefr, hotdawg, silence, rapsheet,
                    breadsheet, blame, bribe, expunge, bail, linux):
        bot.add_command(command)
    bot.tree.add_command(phrasing_menu)  # Right-click a message > Apps > Phrasing
    bot.add_listener(remember_speaker, "on_message")
    bot.add_listener(glimpse, "on_message")
    bot.add_listener(wander, "on_message")
    bot.add_listener(spray_reaction, "on_raw_reaction_add")
