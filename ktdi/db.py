"""The SQLite database: connection, tables, upgrades, and shared state.

Call init() once at startup (the tests call it with ":memory:"). Everything else uses db.conn.
"""

import sqlite3

conn: sqlite3.Connection = None  # type: ignore[assignment]  # Set by init().

SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS sprays (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        count    INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bribes (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        count    INTEGER NOT NULL DEFAULT 0,
        total    INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS briber_role_holders (
        guild_id INTEGER PRIMARY KEY,
        user_id  INTEGER NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS quotes (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id   INTEGER NOT NULL,
        user_id    INTEGER NOT NULL,  -- who said it
        text       TEXT NOT NULL,
        context    TEXT,
        added_by   INTEGER NOT NULL,
        channel_id INTEGER,
        message_id INTEGER,           -- the original message, if it was saved from one
        created_at TEXT NOT NULL      -- ISO 8601, UTC
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS cc_quotes (  -- /cc, conservative calls: the quotes' columns, numbered on their own
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id   INTEGER NOT NULL,
        user_id    INTEGER NOT NULL,  -- always 0: folklore, nobody's named on one
        text       TEXT NOT NULL,
        context    TEXT,              -- unused: the quotes' columns, kept the same
        added_by   INTEGER NOT NULL,
        channel_id INTEGER,
        message_id INTEGER,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS campaigns (
        guild_id      INTEGER NOT NULL,
        alias         TEXT NOT NULL,  -- as typed, e.g. "Monday game"
        alias_key     TEXT NOT NULL,  -- lowercased, for case-insensitive lookups
        dndbeyond_url TEXT,
        vtt_url       TEXT,
        added_by      INTEGER NOT NULL,
        created_at    TEXT NOT NULL,
        PRIMARY KEY (guild_id, alias_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS campaign_reminders (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id    INTEGER NOT NULL,
        alias_key   TEXT NOT NULL,     -- the campaign it belongs to (one reminder per campaign)
        channel_id  INTEGER NOT NULL,  -- where the reminders are posted
        message_id  INTEGER,           -- the setup message people react 🔔 to
        days        TEXT NOT NULL,     -- "0,3" = Mondays and Thursdays
        time        TEXT NOT NULL,     -- the game's start time, e.g. "19:00", in REMINDER_TIMEZONE
        every_weeks INTEGER NOT NULL,  -- 1 weekly, 2 fortnightly
        anchor      TEXT NOT NULL,     -- a date in an "on" week, for fortnightly schedules
        next_run    TEXT NOT NULL,     -- when the next ping goes out (start time minus lead_minutes), ISO 8601 UTC
        created_by  INTEGER NOT NULL,
        lead_minutes INTEGER NOT NULL DEFAULT 0,
        pinged_game TEXT,              -- the session the last ping was for (UTC): until it starts, it's the next one
        UNIQUE (guild_id, alias_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS campaign_reminder_subscribers (
        reminder_id INTEGER NOT NULL,
        user_id     INTEGER NOT NULL,
        PRIMARY KEY (reminder_id, user_id)
    )
    """,
    "CREATE TABLE IF NOT EXISTS guild_settings (guild_id INTEGER PRIMARY KEY, shared_state INTEGER NOT NULL)",
    """
    CREATE TABLE IF NOT EXISTS don_orders (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        count    INTEGER NOT NULL DEFAULT 0,  -- times the Don made them spray themselves (/tdoi)
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bad_counts (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        count    INTEGER NOT NULL DEFAULT 0,  -- times someone told them off with /bad @them
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS spray_warnings (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        count    INTEGER NOT NULL DEFAULT 0,  -- times they came close to being sprayed (/spray warn:True)
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS phrasing_counts (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        count    INTEGER NOT NULL DEFAULT 0,  -- times they were called out for phrasing (/phrasing)
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS allspray_counts (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        caught   INTEGER NOT NULL DEFAULT 0,  -- times they were sprayed along with everyone else (/allspray)
        started  INTEGER NOT NULL DEFAULT 0,  -- times they sprayed the whole server
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS spray_expunges (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        count    INTEGER NOT NULL DEFAULT 0,  -- sprays bribed off their record (/expunge); subtracted from sprays
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS spray_bails (
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,  -- whose spray was removed
        paid_by  INTEGER NOT NULL,  -- who paid (/bail)
        count    INTEGER NOT NULL DEFAULT 0,  -- subtracted from user_id's sprays
        PRIMARY KEY (guild_id, user_id, paid_by)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS spray_futures (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id   INTEGER NOT NULL,
        channel_id INTEGER NOT NULL,  -- where the bet was placed, and where it's settled
        bettor_id  INTEGER NOT NULL,
        target_id  INTEGER NOT NULL,  -- who the bettor says will be sprayed
        stake      INTEGER NOT NULL,  -- sprays staked per hour
        hours      INTEGER NOT NULL DEFAULT 1,  -- how long the bet runs; the stake is multiplied by it
        rate       INTEGER NOT NULL DEFAULT 0,  -- the day's spray interest rate (%) when the bet was placed
        amount     INTEGER,           -- what's on the line: stake x hours, plus interest. Off if right, on if wrong
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        settled_at TEXT,              -- NULL while the bet's open
        outcome    TEXT,              -- 'won' or 'lost'
        paid       INTEGER NOT NULL DEFAULT 0,  -- sprays actually taken off on a win (never below a clean record)
        sprayed_by INTEGER            -- who sprayed the target, on a win (never the bettor)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS herbal_posts (
        message_id INTEGER PRIMARY KEY,  -- a /herbal post people can dig into with ⛏️
        guild_id   INTEGER,              -- NULL in DMs
        entry_id   INTEGER NOT NULL,     -- which box from ktdi/lib/herbal.json
        depth      INTEGER NOT NULL DEFAULT 0  -- 0 is the best guess; one past the last level is bedrock
    )
    """,
    # Posted every day (ktdi/daily.py): Old Wisdom of the Day, the almanac. Where each server gets each, and when.
    """
    CREATE TABLE IF NOT EXISTS daily_posts (
        guild_id   INTEGER NOT NULL,
        kind       TEXT NOT NULL,     -- which: "wisdom", "almanac"
        channel_id INTEGER NOT NULL,
        clock      TEXT NOT NULL,     -- "09:00", in BOT_TIMEZONE
        next_run   TEXT NOT NULL,     -- UTC, ISO
        last       TEXT,              -- what it remembers from the last one (wisdom: the book, so it's not the same twice)
        set_by     INTEGER NOT NULL,
        PRIMARY KEY (guild_id, kind)
    )
    """,
    # Spray insurance (/insurance). A person's latest policy is the one in force; buying again replaces it.
    """
    CREATE TABLE IF NOT EXISTS insurance_policies (
        id                   INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id             INTEGER NOT NULL,
        user_id              INTEGER NOT NULL,
        premium              INTEGER NOT NULL,  -- dollars, paid to the committee (also in bribes)
        bought_at            TEXT NOT NULL,     -- ISO 8601, UTC; its minute sets both clocks
        microwave_expires_at TEXT NOT NULL,     -- the real cover: decides every claim
        car_expires_at       TEXT NOT NULL      -- the countdown customers are shown; not to be relied on
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS insurance_claims (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id   INTEGER NOT NULL,
        policy_id  INTEGER NOT NULL,
        user_id    INTEGER NOT NULL,  -- who was sprayed or told off (and not punished for it)
        sprayed_by INTEGER NOT NULL,  -- who did it
        claimed_at TEXT NOT NULL,
        kind       TEXT NOT NULL DEFAULT 'spray'  -- 'spray', or 'bad' (/bad, /badbonk)
    )
    """,
    # One spray interest rate a day for the whole bot (so no guild_id), picked when it's first needed.
    """
    CREATE TABLE IF NOT EXISTS spray_rates (
        day     TEXT PRIMARY KEY,  -- the date (in BOT_TIMEZONE) whose SPRAY_RATE_TIME started this rate
        rate    INTEGER NOT NULL,  -- 1 to 20 (%)
        set_at  TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS committee_spending (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id   INTEGER NOT NULL,
        amount     INTEGER NOT NULL,  -- dollars out; money in is the bribes table
        item       TEXT NOT NULL,     -- what it was spent on
        spent_by   INTEGER NOT NULL,
        created_at TEXT NOT NULL      -- ISO 8601, UTC
    )
    """,
    # A person's own timezone (/timezone set). About them, not a server, so no guild_id: it follows them everywhere.
    """
    CREATE TABLE IF NOT EXISTS user_timezones (
        user_id INTEGER PRIMARY KEY,
        zone    TEXT NOT NULL  -- an IANA name (Europe/London) or a fixed offset (UTC+5:30)
    )
    """,
    # Movie night. Each row is one watch of a film (watch it twice, get two rows, each with its own predictions,
    # bingo and ratings). A server's current film is its row that's neither ended nor archived. Times are ISO 8601, UTC.
    """
    CREATE TABLE IF NOT EXISTS movies (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id       INTEGER NOT NULL,
        title          TEXT NOT NULL,
        title_key      TEXT NOT NULL DEFAULT '',   -- the title casefolded, for matching rewatches
        set_by         INTEGER NOT NULL,
        created_at     TEXT NOT NULL,
        started_at     TEXT,                       -- NULL until /nowplaying start
        paused_at      TEXT,                       -- set while paused
        paused_seconds INTEGER NOT NULL DEFAULT 0, -- time spent paused, not counted as watched
        ended_at       TEXT,
        archived_at    TEXT,                       -- set aside before starting: on the watchlist, not yet watched
        watch_number   INTEGER,                    -- 1st, 2nd... time we've watched this title; set at /nowplaying start
        link           TEXT,                       -- its Letterboxd page, if it came from an imported list
        dropped_at     TEXT,                       -- taken off the watchlist (/nowplaying watchlist remove); kept, not deleted
        struck_at      TEXT,                       -- struck off as watched (/nowplaying watchlist strike): still listed
        from_watchlist INTEGER NOT NULL DEFAULT 0  -- lined up from the watchlist: goes back on it, struck, when it ends
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_streams (  -- where a film's streaming: links people added (/nowplaying set stream:)
        guild_id   INTEGER NOT NULL,
        title_key  TEXT NOT NULL,     -- the film's title casefolded, so the links stay with it (rewatches, the watchlist)
        url        TEXT NOT NULL,
        added_by   INTEGER NOT NULL,
        added_at   TEXT NOT NULL,
        PRIMARY KEY (guild_id, title_key, url)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_own_warnings (  -- /nowplaying cw add: warnings we add (things DDD doesn't track)
        guild_id   INTEGER NOT NULL,
        title_key  TEXT NOT NULL,     -- the film's title casefolded, so they stay with it (rewatches, the watchlist)
        warning    TEXT NOT NULL,     -- "lots of direct eye contact"
        added_by   INTEGER NOT NULL,
        added_at   TEXT NOT NULL,
        PRIMARY KEY (guild_id, title_key, warning)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_warnings (  -- /nowplaying cw: a film's content warnings per Does the Dog Die, weekly
        title_key  TEXT PRIMARY KEY,  -- the title casefolded (as the bot was asked it, year and all)
        found      TEXT,              -- JSON: {title, link, warnings}; NULL if the site didn't know the film
        fetched_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_providers (  -- where a film's streaming per TMDB/JustWatch: looked up at most weekly
        title_key  TEXT PRIMARY KEY,  -- the title casefolded (as the bot was asked it, year and all)
        found      TEXT,              -- JSON: {title, link, stream, rent, buy}; NULL if TMDB didn't know the film
        fetched_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_votes (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id        INTEGER NOT NULL,
        channel_id      INTEGER NOT NULL,
        message_id      INTEGER NOT NULL,  -- the Discord poll; the votes themselves live in Discord
        created_by      INTEGER NOT NULL,
        created_at      TEXT NOT NULL,
        closed_at       TEXT,              -- NULL while voting's open (one open vote per server)
        winner_movie_id INTEGER
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_vote_options (
        vote_id   INTEGER NOT NULL,
        answer_id INTEGER NOT NULL,  -- the poll answer's number: 1, 2, 3... in the order they were added
        movie_id  INTEGER NOT NULL,  -- a film on the watchlist
        PRIMARY KEY (vote_id, answer_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_schedules (  -- /nowplaying schedule: when movie night is (not which film: that's movies)
        guild_id     INTEGER PRIMARY KEY,
        channel_id   INTEGER NOT NULL,  -- where it was set, and where its reminders go
        created_by   INTEGER NOT NULL,
        zone         TEXT NOT NULL,     -- the timezone it was set in: 8pm stays 8pm there when the clocks change
        days         TEXT,              -- a recurring one: "5" = Saturdays (as campaign_reminders); NULL for a one-off
        time         TEXT,              -- "20:00", in zone
        every_weeks  INTEGER,           -- 1 weekly, 2 fortnightly
        anchor       TEXT,              -- a date in an "on" week, for fortnightly
        extra_at     TEXT,              -- a one-off, or a screening moved with reschedule: ISO 8601 UTC
        skipped      TEXT NOT NULL DEFAULT '',  -- regular screenings' dates (in zone) skipped or moved: "2026-12-06,..."
        lead_minutes INTEGER NOT NULL,  -- reminders go this long before
        reminded_for TEXT,              -- the screening the last reminder was for (UTC), so each gets one
        created_at   TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_night_reminders (  -- who's asked to be pinged before movie night (🔔 Remind me)
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        PRIMARY KEY (guild_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_ratings (
        movie_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        score    INTEGER NOT NULL,  -- 1 to 10, to five decimal places (7.38513: SQLite keeps the decimal)
        PRIMARY KEY (movie_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_predictions (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        movie_id   INTEGER NOT NULL,
        guild_id   INTEGER NOT NULL,
        user_id    INTEGER NOT NULL,
        text       TEXT NOT NULL,
        message_id INTEGER  -- the reveal message people react ✅/❌ to; NULL until /nowplaying end
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_prediction_votes (
        prediction_id INTEGER NOT NULL,
        user_id       INTEGER NOT NULL,
        vote          INTEGER NOT NULL,  -- 1 called it, 0 didn't
        PRIMARY KEY (prediction_id, user_id, vote)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_bingo_marks (
        movie_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        square   INTEGER NOT NULL,  -- 1 to 25 on their card (cards aren't stored: they're seeded by movie and person)
        PRIMARY KEY (movie_id, user_id, square)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_bingo_wins (
        movie_id INTEGER NOT NULL,
        guild_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        PRIMARY KEY (movie_id, user_id)
    )
    """,
    # Wars (/wars): every act of hostility (a spray, /bad or /badbonk at someone else), and the bursts declared wars.
    """
    CREATE TABLE IF NOT EXISTS hostilities (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id   INTEGER NOT NULL,
        channel_id INTEGER NOT NULL,
        actor_id   INTEGER NOT NULL,
        target_id  INTEGER NOT NULL,
        weapon     TEXT NOT NULL,  -- 'spray', 'bad', 'badbonk' or 'insult'
        at         TEXT NOT NULL,  -- ISO 8601, UTC
        war_id     INTEGER,        -- the war it was part of, if any
        covered    INTEGER NOT NULL DEFAULT 0,  -- insurance paid out on it (so it's not a casualty)
        detail     TEXT             -- for an insult (/vulgartongue insult), which one
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS wars (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id    INTEGER NOT NULL,
        channel_id  INTEGER NOT NULL,  -- where it was fought (wars stay in their channel), and where it's reported
        title       TEXT NOT NULL,     -- '' until it's over and named after how it went
        started_at  TEXT NOT NULL,     -- the first act in the burst that started it
        last_act_at TEXT NOT NULL,
        ended_at    TEXT               -- NULL while it's going on (a secret); then its last act
    )
    """,
    # Alternative canon (/nowplaying canon): proposed during a watch, voted on with ✅/❌, and kept against the title
    # (title_key) so it resurfaces when the film's watched again.
    """
    CREATE TABLE IF NOT EXISTS movie_canon (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        movie_id   INTEGER NOT NULL,  -- the watch it was proposed during
        guild_id   INTEGER NOT NULL,
        title_key  TEXT NOT NULL,
        user_id    INTEGER NOT NULL,
        text       TEXT NOT NULL,
        message_id INTEGER,           -- the message people vote on
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_canon_votes (
        canon_id INTEGER NOT NULL,
        user_id  INTEGER NOT NULL,
        vote     INTEGER NOT NULL,  -- 1 accept, 0 reject
        PRIMARY KEY (canon_id, user_id, vote)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS movie_objections (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        movie_id   INTEGER NOT NULL,
        guild_id   INTEGER NOT NULL,
        user_id    INTEGER NOT NULL,
        at_seconds INTEGER NOT NULL,  -- how far into the film
        reason     TEXT,
        sustained  INTEGER NOT NULL DEFAULT 0,  -- the committee's ruling: usually overruled
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_sessions (  -- /play: one game, from its lobby to its reveal (ktdi/sessions.py)
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id   INTEGER NOT NULL,
        channel_id INTEGER NOT NULL,
        message_id INTEGER,            -- the lobby, which becomes the board: edited in place
        game       TEXT NOT NULL,      -- "crust"
        host_id    INTEGER NOT NULL,
        pace       TEXT NOT NULL,      -- "live" or "async"
        phase      TEXT NOT NULL,      -- lobby, playing, done, cancelled, expired
        step       TEXT,               -- what the game's waiting for now ("clue:123", "vote"): its deadline's set by it
        state      TEXT NOT NULL DEFAULT '{}',  -- the game's own (JSON): cards, turns, answers
        deadline   TEXT,               -- UTC: when the step (or the lobby) times out
        nudge_at   TEXT,               -- UTC: when to remind whoever's being waited on (async), until it's done
        starts_at  TEXT,               -- UTC: an async game set to start itself
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        ended_at   TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_players (
        session_id INTEGER NOT NULL,
        user_id    INTEGER NOT NULL,
        joined_at  TEXT NOT NULL,
        PRIMARY KEY (session_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_results (  -- every finished game's points, kept for all-time tables (not shown yet)
        session_id INTEGER NOT NULL,
        guild_id   INTEGER NOT NULL,
        game       TEXT NOT NULL,
        user_id    INTEGER NOT NULL,
        points     INTEGER NOT NULL,
        won        INTEGER NOT NULL,
        role       TEXT,               -- the game's name for their part ("changeling", "household")
        at         TEXT NOT NULL,
        PRIMARY KEY (session_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_waiting (  -- joined a game mid-round: dealt in on the next round (Play again)
        session_id INTEGER NOT NULL,
        user_id    INTEGER NOT NULL,
        joined_at  TEXT NOT NULL,
        PRIMARY KEY (session_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_pings (  -- who's asked to be pinged when it's their move (everyone else isn't)
        user_id INTEGER PRIMARY KEY
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bread_bakes (  -- /bread: one question a day
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        guild_id    INTEGER NOT NULL,
        channel_id  INTEGER NOT NULL,
        message_id  INTEGER,
        question_id TEXT NOT NULL,     -- its id in lib/bread.json
        options     TEXT NOT NULL,     -- the four answers, as JSON, in the order shown
        correct     INTEGER NOT NULL,  -- which of them is right (0-3)
        opened_at   TEXT NOT NULL,
        closed_at   TEXT               -- when the next day's post revealed it; NULL while it's open
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bread_answers (
        bake_id     INTEGER NOT NULL,
        guild_id    INTEGER NOT NULL,
        user_id     INTEGER NOT NULL,
        choice      INTEGER NOT NULL,
        correct     INTEGER NOT NULL,
        answered_at TEXT NOT NULL,
        PRIMARY KEY (bake_id, user_id)  -- one answer each, never changed
    )
    """,
]


def _columns(table: str) -> list[str]:
    return [column[1] for column in conn.execute(f"PRAGMA table_info({table})")]


def _upgrade() -> None:
    """Changes to tables that already existed in older databases."""
    # How many minutes before the start time to ping. Existing reminders get 0 (ping at the time given).
    if "lead_minutes" not in _columns("campaign_reminders"):
        conn.execute("ALTER TABLE campaign_reminders ADD COLUMN lead_minutes INTEGER NOT NULL DEFAULT 0")
    # The session the last ping was for, so skipping during its countdown skips it (not next week's).
    if "pinged_game" not in _columns("campaign_reminders"):
        conn.execute("ALTER TABLE campaign_reminders ADD COLUMN pinged_game TEXT")
    # Who /whospray asks, per server. Unset until someone chooses.
    if "whospray_user_id" not in _columns("guild_settings"):
        conn.execute("ALTER TABLE guild_settings ADD COLUMN whospray_user_id INTEGER")
    # Movie watchlist and rewatches. Films from before are each a first watch; LOWER() is close enough for old titles.
    movie_columns = _columns("movies")
    if "title_key" not in movie_columns:
        conn.execute("ALTER TABLE movies ADD COLUMN title_key TEXT NOT NULL DEFAULT ''")
        conn.execute("UPDATE movies SET title_key = LOWER(title)")
    if "archived_at" not in movie_columns:
        conn.execute("ALTER TABLE movies ADD COLUMN archived_at TEXT")
    if "watch_number" not in movie_columns:
        conn.execute("ALTER TABLE movies ADD COLUMN watch_number INTEGER")
        conn.execute("UPDATE movies SET watch_number = 1 WHERE started_at IS NOT NULL")
    # The to-watch list: Letterboxd links, films taken off it, and films struck off as watched.
    for column in ("link", "dropped_at", "struck_at"):
        if column not in movie_columns:
            conn.execute(f"ALTER TABLE movies ADD COLUMN {column} TEXT")
    if "from_watchlist" not in movie_columns:
        conn.execute("ALTER TABLE movies ADD COLUMN from_watchlist INTEGER NOT NULL DEFAULT 0")
    # Spray futures by the hour, with interest. Older bets were one hour at no interest: the amount is the stake.
    future_columns = _columns("spray_futures")
    for column, definition in (("hours", "INTEGER NOT NULL DEFAULT 1"), ("rate", "INTEGER NOT NULL DEFAULT 0"),
                               ("amount", "INTEGER")):
        if column not in future_columns:
            conn.execute(f"ALTER TABLE spray_futures ADD COLUMN {column} {definition}")
    conn.execute("UPDATE spray_futures SET amount = stake WHERE amount IS NULL")
    if "covered" not in _columns("hostilities"):
        conn.execute("ALTER TABLE hostilities ADD COLUMN covered INTEGER NOT NULL DEFAULT 0")
    if "detail" not in _columns("hostilities"):
        conn.execute("ALTER TABLE hostilities ADD COLUMN detail TEXT")
    # Insurance covers being bad (/bad, /badbonk) as well as sprays.
    if "kind" not in _columns("insurance_claims"):
        conn.execute("ALTER TABLE insurance_claims ADD COLUMN kind TEXT NOT NULL DEFAULT 'spray'")
    # Old Wisdom of the Day had a table of its own before the almanac was posted daily too.
    if _columns("wisdom_channels"):
        conn.execute("INSERT OR IGNORE INTO daily_posts (guild_id, kind, channel_id, clock, next_run, last, set_by) "
                     "SELECT guild_id, 'wisdom', channel_id, clock, next_run, last_book, set_by FROM wisdom_channels")
        conn.execute("DROP TABLE wisdom_channels")


def init(path: str) -> None:
    global conn
    conn = sqlite3.connect(path)
    for statement in SCHEMA:
        conn.execute(statement)
    _upgrade()
    conn.commit()
    shared_state.clear()
    shared_state.update(
        {guild_id: bool(shared) for guild_id, shared in conn.execute("SELECT guild_id, shared_state FROM guild_settings")}
    )


# --- Shared state: which servers pool their quotes, sprays, bribes and campaigns ---
# Every row keeps the server it came from. Reads use scope(): an isolated server sees only its own rows,
# a shared server sees every row except those from isolated servers. Switching back and forth loses nothing.
# A server that has never set it is shared.
shared_state: dict[int, bool] = {}


def is_shared(guild_id: int) -> bool:
    return shared_state.get(guild_id, True)


def set_shared(guild_id: int, shared: bool) -> None:
    conn.execute("INSERT INTO guild_settings (guild_id, shared_state) VALUES (?, ?)"
                 " ON CONFLICT (guild_id) DO UPDATE SET shared_state = excluded.shared_state", (guild_id, int(shared)))
    conn.commit()
    shared_state[guild_id] = shared


def whospray_user(guild_id: int) -> int | None:
    """Who /whospray asks on this server (a per-server setting, never shared)."""
    row = conn.execute("SELECT whospray_user_id FROM guild_settings WHERE guild_id = ?", (guild_id,)).fetchone()
    return row[0] if row else None


def set_whospray_user(guild_id: int, user_id: int | None) -> None:
    conn.execute("INSERT INTO guild_settings (guild_id, shared_state, whospray_user_id) VALUES (?, ?, ?)"
                 " ON CONFLICT (guild_id) DO UPDATE SET whospray_user_id = excluded.whospray_user_id",
                 (guild_id, int(is_shared(guild_id)), user_id))
    conn.commit()


def scope(guild_id: int) -> tuple[str, list[int]]:
    """The WHERE condition (and its parameters) for the rows this server can see."""
    if not is_shared(guild_id):
        return "guild_id = ?", [guild_id]
    isolated = [g for g, shared in shared_state.items() if not shared]
    if not isolated:
        return "1 = 1", []
    return f"guild_id NOT IN ({', '.join('?' * len(isolated))})", isolated
