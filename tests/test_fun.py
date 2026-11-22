"""Spray, rap sheets, blame and bribe (ktdi.features.fun)."""

import types

import pytest

from ktdi.features import fun
from tests.fakes import Channel, Ctx, Guild, User, run

SCOTT, DAVE, PAT = User(1, "scott"), User(2, "dave"), User(3, "pat")


def test_spray_counts_on_the_rap_sheet():
    ctx = Ctx(SCOTT)
    run(fun.spray.callback(ctx, DAVE))
    run(fun.spray.callback(ctx, DAVE))
    run(fun.spray.callback(ctx))  # no target: GIF only, not counted
    assert ctx.sent[0].content == f"<@2> {fun.SPRAY_GIF_URL}"
    assert fun.get_spray_count(111, DAVE.id) == 2
    run(fun.rapsheet.callback(ctx, DAVE))
    assert "Sprayed 2 times." in ctx.last.content


def test_a_spray_warning_is_a_near_miss_on_the_rap_sheet():
    ctx = Ctx(SCOTT)
    run(fun.spray.callback(ctx, DAVE, warn=True))
    assert ctx.last.content == f"⚠️ <@2>, this is your warning. {fun.SPRAY_WARN_GIF_URL}"
    run(fun.spray.callback(ctx, DAVE, warn=True))
    run(fun.spray.callback(ctx, warn=True))  # no target: the bottle, shown to nobody in particular
    assert ctx.last.content == fun.SPRAY_WARN_GIF_URL
    assert fun.get_spray_warning_count(111, DAVE.id) == 2 and fun.get_spray_count(111, DAVE.id) == 0  # Not sprayed
    sheet = Ctx(SCOTT)
    run(fun.rapsheet.callback(sheet, DAVE))
    assert "⚠️ Came this close to being sprayed 2 times." in sheet.last.content
    assert "Sprayed" not in sheet.last.content.replace("being sprayed", "")


def test_the_spray_and_the_warning_are_different_gifs():
    assert fun.SPRAY_GIF_URL.endswith("spray-bottle-cat-spray-bottle") and fun.SPRAY_WARN_GIF_URL != fun.SPRAY_GIF_URL


def test_clean_record():
    ctx = Ctx(SCOTT)
    run(fun.rapsheet.callback(ctx, DAVE))
    assert "clean record" in ctx.last.content


def test_spray_reaction(bot):
    channel = bot.add_channel(Channel(700, Guild()))
    payload = types.SimpleNamespace(emoji="💦", user_id=SCOTT.id, channel_id=700, guild_id=111,
                                    message_author_id=DAVE.id, member=SCOTT)
    run(fun.spray_reaction(payload))
    assert channel.sent[-1].content == f"<@2> {fun.SPRAY_GIF_URL}"
    assert fun.get_spray_count(111, DAVE.id) == 1
    # Other emojis, and the bot's own reactions, do nothing.
    run(fun.spray_reaction(types.SimpleNamespace(**{**payload.__dict__, "emoji": "😂"})))
    run(fun.spray_reaction(types.SimpleNamespace(**{**payload.__dict__, "user_id": bot.user.id})))
    assert len(channel.sent) == 1


def test_blame_then_bribe_and_counter_bribe():
    channel = Channel(500, Guild())
    fun.recent_speakers[500].append(DAVE.id)
    run(fun.blame.callback(Ctx(SCOTT, channel=channel), reason="server died"))
    assert fun.last_blame[500] == (SCOTT.id, DAVE.id)

    ctx = Ctx(User(3, "pat"), channel=channel)
    run(fun.bribe.callback(ctx, 100))
    assert "not the one being blamed" in ctx.last.content and ctx.last.private

    ctx = Ctx(DAVE, channel=channel)
    run(fun.bribe.callback(ctx, 500))
    assert "$500" in ctx.last.content
    assert fun.last_blame[500] == (DAVE.id, SCOTT.id)  # flipped, so Scott can counter-bribe

    run(fun.bribe.callback(Ctx(SCOTT, channel=channel), 2000))
    assert fun.get_bribe_stats(111, SCOTT.id) == (1, 2000)
    assert fun.get_top_briber(111) == SCOTT.id


def test_whospray_asks_the_chosen_person_and_only_pings_them():
    from ktdi import db
    db.set_whospray_user(111, DAVE.id)
    ctx = Ctx(SCOTT)
    run(fun.whospray.callback(ctx))
    reply = ctx.last
    assert reply.content.startswith("💦 <@2>")
    assert any(line.format(user="<@2>") in reply.content for line in fun.WHOSPRAY_LINES)
    assert [u.id for u in reply.allowed_mentions.users] == [DAVE.id]
    assert reply.allowed_mentions.everyone is False and reply.allowed_mentions.roles is False


def test_whospray_has_no_options():
    # Only ever asks the person chosen in /settings whospray_user.
    assert fun.whospray.app_command.parameters == []
    assert fun.whospray.clean_params == {}


def test_whospray_with_no_don():
    ctx = Ctx(SCOTT)
    run(fun.whospray.callback(ctx))
    assert "There's no Don on this server yet" in ctx.last.content and ctx.last.private
    assert "user:" not in ctx.last.content


def test_tdoi_sprays_yourself_and_counts_twice():
    from ktdi import db
    db.set_whospray_user(111, DAVE.id)  # Dave is the Don
    ctx = Ctx(SCOTT)
    run(fun.tdoi.callback(ctx))
    run(fun.tdoi.callback(ctx))
    reply = ctx.last
    assert reply.content.startswith("🤌 The Don ordered it. <@1> sprays themselves.")
    assert fun.SPRAY_GIF_URL in reply.content and "That's 2 times the Don has made them do it." in reply.content
    assert reply.allowed_mentions.users is False and reply.allowed_mentions.everyone is False  # no pings
    assert fun.get_spray_count(111, SCOTT.id) == 2  # a normal spray...
    assert fun.get_don_order_count(111, SCOTT.id) == 2  # ...and a Don order
    run(fun.rapsheet.callback(ctx, SCOTT))
    assert "Sprayed 2 times." in ctx.last.content
    assert "🤌 Sprayed themselves on the Don's orders 2 times." in ctx.last.content


def test_tdoi_with_no_don():
    ctx = Ctx(SCOTT)
    run(fun.tdoi.callback(ctx))
    assert "There's no Don" in ctx.last.content and ctx.last.private
    assert fun.get_spray_count(111, SCOTT.id) == 0


def test_rap_sheet_without_don_orders_has_no_don_line():
    fun.record_spray(111, DAVE.id)
    ctx = Ctx(SCOTT)
    run(fun.rapsheet.callback(ctx, DAVE))
    assert "Don" not in ctx.last.content


def test_whospray_setting_is_per_server():
    from ktdi import db
    db.set_whospray_user(111, DAVE.id)
    assert db.whospray_user(222) is None
    assert db.is_shared(111)  # setting it didn't change shared state


def test_expunge_removes_a_spray_and_counts_as_a_bribe():
    for _ in range(3):
        fun.record_spray(111, DAVE.id)
    ctx = Ctx(DAVE)
    run(fun.expunge.callback(ctx, 500))
    reply = ctx.last
    assert any(line.format(user="<@2>", amount="$500") in reply.content for line in fun.EXPUNGE_LINES)
    assert "2 sprays left on their record." in reply.content
    assert reply.allowed_mentions.users is False  # no pings
    assert fun.get_spray_count(111, DAVE.id) == 2
    assert fun.get_bribe_stats(111, DAVE.id) == (1, 500)  # it's a bribe, so it counts toward the crown
    assert fun.get_top_briber(111) == DAVE.id
    run(fun.rapsheet.callback(ctx, DAVE))
    sheet = ctx.last.content
    assert "Sprayed 2 times." in sheet and "🧽 Paid to have 1 spray expunged." in sheet
    assert "Bribed the committee 1 time ($500 total)." in sheet


def test_expunge_needs_a_spray_to_remove():
    ctx = Ctx(DAVE)
    run(fun.expunge.callback(ctx, 100))
    assert "no sprays on it" in ctx.last.content and ctx.last.private
    assert fun.get_bribe_stats(111, DAVE.id) == (0, 0)  # nothing charged


def test_expunging_everything_then_being_sprayed_again():
    fun.record_spray(111, DAVE.id)
    run(fun.expunge.callback(Ctx(DAVE), 10))
    assert fun.get_spray_count(111, DAVE.id) == 0
    run(fun.expunge.callback(Ctx(DAVE), 10))  # nothing left to expunge
    assert fun.get_expunge_count(111, DAVE.id) == 1
    fun.record_spray(111, DAVE.id)
    assert fun.get_spray_count(111, DAVE.id) == 1


def test_expunge_leaves_the_don_count_alone():
    from ktdi import db
    db.set_whospray_user(111, SCOTT.id)
    run(fun.tdoi.callback(Ctx(DAVE)))
    run(fun.expunge.callback(Ctx(DAVE), 50))
    assert fun.get_spray_count(111, DAVE.id) == 0
    assert fun.get_don_order_count(111, DAVE.id) == 1  # the Don remembers


def test_bail_removes_someone_elses_spray_and_counts_as_the_payers_bribe():
    fun.record_spray(111, DAVE.id)
    fun.record_spray(111, DAVE.id)
    ctx = Ctx(SCOTT)
    run(fun.bail.callback(ctx, DAVE, 300))
    reply = ctx.last
    expected = [line.format(payer="<@1>", target="<@2>", amount="$300") for line in fun.BAIL_LINES]
    assert any(line in reply.content for line in expected)
    assert "1 spray left on their record." in reply.content and reply.allowed_mentions.users is False
    assert fun.get_spray_count(111, DAVE.id) == 1
    assert fun.get_bribe_stats(111, SCOTT.id) == (1, 300)  # the payer's bribe...
    assert fun.get_bribe_stats(111, DAVE.id) == (0, 0)  # ...not the person bailed out
    run(fun.rapsheet.callback(ctx, DAVE))
    assert "🔓 Bailed out of 1 spray by others." in ctx.last.content
    run(fun.rapsheet.callback(ctx, SCOTT))
    assert "🤝 Bailed others out 1 time." in ctx.last.content


def test_bail_refusals():
    ctx = Ctx(SCOTT)
    run(fun.bail.callback(ctx, SCOTT, 10))
    assert "can't bail yourself" in ctx.last.content and ctx.last.private
    run(fun.bail.callback(ctx, DAVE, 10))
    assert "no sprays on their record" in ctx.last.content and ctx.last.private
    assert fun.get_bribe_stats(111, SCOTT.id) == (0, 0)  # nothing charged


def test_expunge_and_bail_together():
    for _ in range(3):
        fun.record_spray(111, DAVE.id)
    run(fun.expunge.callback(Ctx(DAVE), 10))
    run(fun.bail.callback(Ctx(SCOTT), DAVE, 10))
    run(fun.bail.callback(Ctx(User(3, "pat")), DAVE, 10))
    assert fun.get_spray_count(111, DAVE.id) == 0
    ctx = Ctx(SCOTT)
    run(fun.bail.callback(ctx, DAVE, 10))  # nothing left
    assert "no sprays" in ctx.last.content


def test_fully_bailed_out_still_shows_a_rap_sheet():
    fun.record_spray(111, DAVE.id)
    run(fun.bail.callback(Ctx(SCOTT), DAVE, 10))
    ctx = Ctx(SCOTT)
    run(fun.rapsheet.callback(ctx, DAVE))
    assert "clean record" not in ctx.last.content
    assert "🔓 Bailed out of 1 spray by others." in ctx.last.content and "Sprayed" not in ctx.last.content


def test_bribe_with_nobody_blamed():
    ctx = Ctx(DAVE)
    run(fun.bribe.callback(ctx, 10))
    assert "Nobody's been blamed" in ctx.last.content


def test_nose():
    ctx = Ctx(SCOTT)
    run(fun.nose.callback(ctx))
    assert ctx.last.content is None and ctx.last.file.filename == "nose.png"
    run(fun.nose.callback(ctx, DAVE))
    assert ctx.last.content == "<@2>" and ctx.last.file.filename == "nose.png"
    assert fun.NOSE_IMAGE.stat().st_size < 10 * 1024 * 1024  # fits Discord's upload limit


def test_nose_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(fun, "NOSE_IMAGE", tmp_path / "gone.png")
    ctx = Ctx(SCOTT)
    run(fun.nose.callback(ctx))
    assert "gone missing" in ctx.last.content and ctx.last.private


def test_bad():
    ctx = Ctx(SCOTT)
    run(fun.bad.callback(ctx))
    assert ctx.last.content in fun.BAD_GIF_URLS
    run(fun.bad.callback(ctx, DAVE))
    target, gif = ctx.last.content.split(" ")
    assert target == "<@2>" and gif in fun.BAD_GIF_URLS
    for gifs in (fun.BAD_GIF_URLS, fun.BADBONK_GIF_URLS):  # move GIFs between the lists as you like
        assert gifs and all(url.startswith("https://klipy.com/gifs/") for url in gifs)


def test_badbonk_is_the_violent_one():
    assert "https://klipy.com/gifs/kanon-head-slap" in fun.BADBONK_GIF_URLS
    assert not set(fun.BADBONK_GIF_URLS) & set(fun.BAD_GIF_URLS)  # each GIF is either violent or not
    ctx = Ctx(SCOTT)
    run(fun.badbonk.callback(ctx))
    assert ctx.last.content in fun.BADBONK_GIF_URLS
    run(fun.badbonk.callback(ctx, DAVE))
    target, gif = ctx.last.content.split(" ")
    assert target == "<@2>" and gif in fun.BADBONK_GIF_URLS
    run(fun.bad.callback(ctx, DAVE))
    assert fun.get_bad_count(111, DAVE.id) == 2  # a bonk counts as being bad too


def test_bad_picks_from_all_of_them(monkeypatch):
    picked = []
    monkeypatch.setattr(fun.random, "choice", lambda options: picked.append(options) or options[0])
    run(fun.bad.callback(Ctx(SCOTT)))
    assert picked == [fun.BAD_GIF_URLS]


def test_bad_goes_on_the_rap_sheet():
    ctx = Ctx(SCOTT)
    run(fun.bad.callback(ctx))  # nobody named: nothing to count
    run(fun.bad.callback(ctx, DAVE))
    run(fun.bad.callback(Ctx(User(3, "pat")), DAVE))
    assert fun.get_bad_count(111, DAVE.id) == 2 and fun.get_bad_count(111, SCOTT.id) == 0
    run(fun.rapsheet.callback(ctx, DAVE))
    assert ctx.last.content == "📋 **Rap sheet: dave**\n🙅 Has been bad 2 times."  # its own line, not a spray
    assert fun.get_spray_count(111, DAVE.id) == 0
    run(fun.bad.callback(ctx, SCOTT))
    run(fun.rapsheet.callback(ctx, SCOTT))
    assert "🙅 Has been bad 1 time." in ctx.last.content


def test_bad_follows_shared_state():
    from ktdi import db
    run(fun.bad.callback(Ctx(SCOTT, Guild(111)), DAVE))
    run(fun.bad.callback(Ctx(SCOTT, Guild(222)), DAVE))
    assert fun.get_bad_count(111, DAVE.id) == 2
    db.set_shared(222, False)
    assert fun.get_bad_count(111, DAVE.id) == 1 and fun.get_bad_count(222, DAVE.id) == 1


def test_toenoyoudidnt_vanishes():
    typed = Ctx(SCOTT, slash=False)
    run(fun.toenoyoudidnt.callback(typed))
    assert typed.last.content == fun.TOES_GIF_URL and typed.last.delete_after == 5  # the GIF goes after 5 seconds
    assert typed.message.deleted and typed.message.deleted_after is None  # your !toenoyoudidnt goes at once


def test_toenoyoudidnt_is_typed_only():
    from discord.ext import commands
    assert not isinstance(fun.toenoyoudidnt, commands.HybridCommand)  # no slash version to show up in Discord's menu


def test_toenoyoudidnt_still_appears_without_manage_messages():
    import discord
    import types as _types
    typed = Ctx(SCOTT, slash=False)

    async def not_allowed(delay=None):
        raise discord.Forbidden(_types.SimpleNamespace(status=403, reason="Forbidden"), "Missing Permissions")
    typed.message.delete = not_allowed
    run(fun.toenoyoudidnt.callback(typed))
    assert typed.last.content == fun.TOES_GIF_URL and typed.last.delete_after == 5


def test_bread_tongue_vanishes():
    from discord.ext import commands
    typed = Ctx(SCOTT, slash=False)
    run(fun.bt.callback(typed))
    assert typed.last.content == fun.BREAD_TONGUE_GIF_URL and typed.last.delete_after == fun.TOES_SECONDS
    assert typed.message.deleted and typed.message.deleted_after is None  # your !bt goes at once
    assert not isinstance(fun.bt, commands.HybridCommand) and fun.bt.extras.get("hidden")


def test_mefr_is_sighted_then_gone():
    typed = Ctx(SCOTT, slash=False)
    run(fun.mefr.callback(typed))
    assert typed.message.deleted  # The summoning goes at once
    assert typed.last.file.filename == "mefr.jpg" and typed.last.delete_after == fun.TOES_SECONDS
    assert fun.MEFR_IMAGE.exists()


def test_hotdawg_is_sighted_then_gone():
    typed = Ctx(SCOTT, slash=False)
    run(fun.hotdawg.callback(typed))
    assert typed.message.deleted and typed.last.file.filename == "hotdawg.jpg"
    assert typed.last.delete_after == fun.TOES_SECONDS and fun.HOTDAWG_IMAGE.exists()


def test_silence_types_and_says_nothing(monkeypatch):
    waited = []

    async def wait(seconds):
        waited.append(seconds)
    monkeypatch.setattr(fun.asyncio, "sleep", wait)
    typed = Ctx(SCOTT, slash=False)
    typing = []

    class Typing:
        async def __aenter__(self):
            typing.append("on")

        async def __aexit__(self, *exc):
            typing.append("off")
    typed.typing = Typing
    run(fun.silence.callback(typed))
    assert typed.message.deleted and typing == ["on", "off"] and waited == [fun.SILENCE_SECONDS]
    assert typed.sent == []  # Nothing. Ever.


def test_a_glimpse_is_rare_and_brief(monkeypatch):
    import types as _types
    from tests.fakes import Channel, Guild, Message
    monkeypatch.setattr(fun.asyncio, "sleep", lambda seconds: asyncio_noop())
    guild = Guild(111)
    guild.me = _types.SimpleNamespace(id=999)
    message = Message(1, DAVE, "hello", Channel(500, guild))
    monkeypatch.setattr(fun.random, "randrange", lambda odds: 1)  # Not this time
    run(fun.glimpse(message))
    assert message.reactions == []
    monkeypatch.setattr(fun.random, "randrange", lambda odds: 0)  # This time
    run(fun.glimpse(message))
    assert message.reactions == ["👁️"] and message.removed_reactions == [("👁️", 999)]


def test_the_hotdawg_wanders_rarely(monkeypatch):
    from tests.fakes import Channel, Guild, Message
    channel = Channel(500, Guild(111))
    message = Message(1, DAVE, "hello", channel)
    monkeypatch.setattr(fun.random, "randrange", lambda odds: 1)
    run(fun.wander(message))
    assert channel.sent == []
    monkeypatch.setattr(fun.random, "randrange", lambda odds: 0)
    run(fun.wander(message))
    assert channel.sent[-1].file.filename == "hotdawg.jpg" and channel.sent[-1].delete_after == fun.TOES_SECONDS


async def asyncio_noop():
    return None


def test_mefr_missing_is_never_seen(monkeypatch, tmp_path):
    monkeypatch.setattr(fun, "MEFR_IMAGE", tmp_path / "gone.jpg")
    typed = Ctx(SCOTT, slash=False)
    run(fun.mefr.callback(typed))
    assert typed.sent == []


def test_linux_asks_whoever_is_set_and_only_pings_them(monkeypatch):
    from ktdi import config
    monkeypatch.setattr(config, "LINUX_HATER_ID", 7)
    ctx = Ctx(SCOTT)
    run(fun.linux.callback(ctx))
    assert any(line.format(user="<@7>") == ctx.last.content for line in fun.LINUX_LINES)
    assert [u.id for u in ctx.last.allowed_mentions.users] == [7] and ctx.last.allowed_mentions.everyone is False


def test_linux_without_anyone_set():
    from ktdi import config
    assert config.LINUX_HATER_ID is None  # no default: it only comes from .env
    ctx = Ctx(SCOTT)
    run(fun.linux.callback(ctx))
    assert "LINUX_HATER_ID" in ctx.last.content and ctx.last.private


# --- /allspray ---
@pytest.fixture
def server(monkeypatch):
    """A server with four people and a bot, that the bot can see every member of (SERVER_MEMBERS)."""
    monkeypatch.setattr(fun.config, "SERVER_MEMBERS", True)
    guild = Guild(111)
    scott, dave, pat, amy = User(1, "scott"), User(2, "dave"), User(3, "pat"), User(4, "amy")
    robot = User(99, "robot")
    robot.bot = True
    mods = types.SimpleNamespace(id=500, members=[pat, amy])
    guild.members = [scott, dave, pat, amy, robot]
    guild.get_role = lambda role_id: mods if role_id == 500 else None
    guild.get_member = lambda user_id: next((m for m in guild.members if m.id == user_id), None)
    return guild


def test_allspray_sprays_everyone_but_you_and_the_bots(server):
    ctx = Ctx(User(1, "scott"), server)
    run(fun.allspray.callback(ctx))
    assert [fun.get_spray_count(111, uid) for uid in (1, 2, 3, 4, 99)] == [0, 1, 1, 1, 0]
    text = "\n".join(m.content for m in ctx.sent)
    assert text.startswith("💦 **<@1> sprays the whole server!** 3 people sprayed.")
    assert "\n\n<@2>, <@3> and <@4> are all guilty and know what they've done.\n" in text
    assert fun.SPRAY_GIF_URL in text
    assert all(m.allowed_mentions is fun.NO_PINGS for m in ctx.sent)  # Nobody's pinged unless asked


def test_allspray_spares_whoever_you_name(server):
    ctx = Ctx(User(1, "scott"), server)
    run(fun.allspray.callback(ctx, exclude="<@2> and <@!3>"))
    assert [fun.get_spray_count(111, uid) for uid in (2, 3, 4)] == [0, 0, 1]
    sent = ctx.sent[0].content
    assert sent.startswith("💦 **<@1> sprays the whole server!** 1 person sprayed, sparing `dave, pat`.")  # Not pinged
    assert "<@4> is guilty and knows what they've done." in sent and "<@2>" not in sent
    run(fun.allspray.callback(ctx, exclude="<@&500>"))  # A role: its members are spared
    assert [fun.get_spray_count(111, uid) for uid in (2, 3, 4)] == [1, 0, 1]
    run(fun.allspray.callback(ctx, exclude="<@2> <@3> <@4>"))
    assert ctx.last.content == "💦 There's nobody left to spray." and ctx.last.private


def test_allspray_pings_only_when_asked(server):
    ctx = Ctx(User(1, "scott"), server)
    run(fun.allspray.callback(ctx, ping=True))
    assert ctx.sent[0].allowed_mentions.users == [server.members[1], server.members[2], server.members[3]]
    typed = Ctx(User(1, "scott"), server, slash=False)
    run(fun.allspray.callback(typed, exclude="<@2> ping"))  # Typed: "ping" anywhere in it
    assert typed.sent[0].allowed_mentions.users == [server.members[2], server.members[3]]


def test_allspray_needs_the_members_intent(server, monkeypatch):
    monkeypatch.setattr(fun.config, "SERVER_MEMBERS", False)
    ctx = Ctx(User(1, "scott"), server)
    run(fun.allspray.callback(ctx))
    assert "isn't set up on this bot" in ctx.last.content and ctx.last.private
    assert fun.get_spray_count(111, 2) == 0


def test_allspray_goes_on_the_rap_sheet_as_its_own_charge(server, monkeypatch):
    ctx = Ctx(User(1, "scott"), server)
    run(fun.allspray.callback(ctx, exclude="<@3>"))
    run(fun.allspray.callback(Ctx(User(2, "dave"), server)))
    assert fun.get_allspray_counts(111, 1) == (1, 1)  # Started one, caught in Dave's
    assert fun.get_allspray_counts(111, 2) == (1, 1)
    assert fun.get_allspray_counts(111, 3) == (1, 0)  # Spared once, caught once
    assert fun.get_allspray_counts(111, 4) == (2, 0)
    monkeypatch.setattr(fun.random, "choice", lambda options: options[0])
    sheet = Ctx(User(1, "scott"), server)
    run(fun.rapsheet.callback(sheet, user=server.members[3]))
    assert "🚨 Was part of an unruly group 2 times." in sheet.last.content
    run(fun.rapsheet.callback(sheet, user=None))
    assert "📢 Incited 1 riot." in sheet.last.content and "🚨 Was part of an unruly group 1 time." in sheet.last.content
    assert all("{" not in line.format(times="2 times", riots="2 riots") for line in fun.CAUGHT_LINES + fun.STARTED_LINES)


# --- /phrasing ---
def test_phrasing_at_someone_goes_on_their_rap_sheet():
    ctx = Ctx(SCOTT)
    run(fun.phrasing.callback(ctx, user=DAVE))
    assert ctx.last.content.split()[0] == "<@2>" and ctx.last.content.split()[1] in fun.PHRASING_GIF_URLS
    run(fun.phrasing.callback(ctx, user=DAVE))
    assert fun.get_phrasing_count(111, DAVE.id) == 2
    sheet = Ctx(SCOTT)
    run(fun.rapsheet.callback(sheet, user=DAVE))
    assert "🫢 Has been called out for phrasing 2 times." in sheet.last.content


def test_phrasing_on_its_own_is_whoever_spoke_last():
    from collections import deque
    fun.recent_speakers[500] = deque([DAVE.id, PAT.id, SCOTT.id])  # Scott's own !phrasing is the latest
    ctx = Ctx(SCOTT)
    run(fun.phrasing.callback(ctx))
    assert ctx.last.content.startswith("<@3> ") and fun.get_phrasing_count(111, PAT.id) == 1
    quiet = Ctx(SCOTT, channel=Channel(501))  # Nobody else has spoken: just the GIF
    run(fun.phrasing.callback(quiet))
    assert quiet.last.content in fun.PHRASING_GIF_URLS


def test_phrasing_typed_as_a_reply_calls_out_whoever_wrote_it():
    from tests.fakes import Message
    channel = Channel(500, Guild())
    offending = Message(77, DAVE, "I'll be in and out in five minutes", channel)
    ctx = Ctx(SCOTT, slash=False, channel=channel, reply_to=offending)
    run(fun.phrasing.callback(ctx))
    reply = channel.sent[-1]
    assert reply.replying_to is offending and reply.content.startswith("<@2> ")
    assert fun.get_phrasing_count(111, DAVE.id) == 1


def test_phrasing_from_the_right_click_menu():
    from tests.fakes import Interaction, Message
    channel = Channel(500, Guild())
    offending = Message(78, DAVE, "It's so hard", channel)
    interaction = Interaction(SCOTT)
    run(fun.phrasing_menu.callback(interaction, offending))
    assert interaction.last.content == "🫢 Called out." and interaction.last.private  # Just for the caller
    assert channel.sent[-1].replying_to is offending and fun.get_phrasing_count(111, DAVE.id) == 1
