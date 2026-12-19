# KTDI architecture and design

How the bot is put together, why, and the rules to follow when changing it. Written for anyone making changes. The [README](README.md) is the short tour and [docs/COMMANDS.md](docs/COMMANDS.md) what every command does for users; this covers how they work.

**Before changing anything:** read [Rules for changes](#rules-for-changes) and run the tests (`python -m pytest`).

---

## 1. What it is

A Discord bot for a group of friends who play D&D together, mostly in voice chat. It lives on a few servers (one
"hangout" server that serves three campaigns, plus others), and is deliberately small and personal: in-jokes
(spray, blame, `/linux`, `/anime`), quotes from game night, campaign links and session reminders, a private book
library, and two unit converters.

It is run by one person on a homelab, so it favours: simple deployment, few external services (Discord, plus the
optional Calibre-Web, and AniList's free public API for `/anime`), a single SQLite file, and failing gracefully over
failing loudly. Anything that calls an outside service must keep working, or say so nicely, when it's down.

## 2. Runtime and deployment

| Thing | Where |
|---|---|
| Code | `/opt/ktdi` in a Proxmox container, a git checkout |
| Service | systemd `ktdi.service`: `WorkingDirectory=/opt/ktdi`, `ExecStart=/opt/ktdi/.venv/bin/python /opt/ktdi/bot.py`, restarts on failure |
| Settings | `/opt/ktdi/.env` (see `.env.example`); `.env.dev` for the dev bot (`python bot.py --dev`) |
| Data | `/opt/ktdi/ktdi.db` (SQLite), backed up nightly by the homelab. Copy it with SQLite's backup API (a consistent snapshot), never plain `cp` while the bot is running. |
| Logs | `/opt/ktdi/logs/ktdi.log` (rotating, 1 MB × 5) and the systemd journal |

Deploying is `git pull` + `systemctl restart ktdi`. `pip install -e .` is only needed when `pyproject.toml` changes
(dependencies, entry points). Slash commands are re-registered to the servers in `GUILD_IDS` on every start.

The root `bot.py` is a six-line launcher kept so the service's start command never has to change. `python -m ktdi`
and the `ktdi` command do the same thing.

**Never run the bot locally with the live token while the homelab one is running.** Two processes on one token both
receive every event, fight over slash command registration, and cause "Unknown interaction" / missing command bugs.
Use a separate dev bot application with `.env.dev`.

## 3. Layout

```
bot.py                 launcher
ktdi/
├── bot.py             KTDIBot: startup, loading features, syncing slash commands, command logging, errors
├── config.py          every setting from .env, in one place
├── db.py              SQLite connection, schema, upgrades, shared state (scope())
├── common.py          helpers shared by features (Reply, send_reply/respond, NO_PINGS, get_member, common.bot)
├── oldbooks.py        what the 📜 Old books lookups (/vulgartongue, /deadword, !devils, !dream, !phrase,
│                      /beeton, !enquire) share: Dictionary (look_up, named_in, uses, one_of, same_name,
│                      autocomplete), uses_embed, fit, clip, escape. A new old-book command should be a Dictionary
│                      plus how its entries look, nothing more. Each old book also declares OLD_BOOK (an OldBook):
│                      its random entry for Old Wisdom of the Day, how /lore searches it, its shelves (SHELVES:
│                      /nature, /folklore, /esoteric, /words and /household; entry_shelves for a book with some
│                      entries on another shelf too), its entries' names (autocomplete when it's picked on a shelf),
│                      and own_command: False for a book asked only through its shelf (/esoteric book:talisman),
│                      whose command is typed-only (!talisman)
├── sessions.py        the game engine behind /play: lobbies, live and async paces (async's clock stops
│                      23:00–07:00), private cards and moves by lasting buttons (GameButton), deadlines
│                      and nudges (deadline_loop), opt-in pings (game_pings), Play again, game_results.
│                      Join next round mid-game (game_waiting); the board's reposted at the bottom (bump) after
│                      game posts or when chat buries it (chatted, on_message).
│                      A game is a Game subclass, register()ed by its feature: rules only
├── daily.py           posting every day in a channel each server chooses: a feature registers a Daily (its name
│                      and how to post today's), and its `setup here/stop/show` subcommands call setup_here, stop
│                      and show; daily_loop posts what's due (daily_posts table). /wisdom, /almanac and /bread use it
├── features/          one file per feature; each is a discord.py extension
│   ├── __init__.py    FEATURES: the load order
│   ├── fun.py         spray, allspray (needs SERVER_MEMBERS), whospray, tdoi, loot, bad, badbonk, phrasing, !fyio, linux, blame, bribe,
│   │                  expunge, bail, rapsheet, 💦, Champion Briber
│   ├── futures.py     /sprayfutures, /sprayrate: bets on someone being sprayed; settled by fun.after_spray or expiry_loop
│   ├── insurance.py   /insurance: $1,000 of spray immunity; fun.take_spray asks it whether each spray is covered
│   ├── wars.py        /wars: bursts of sprays and /bad(bonk)s become wars (or special military
│   │                  operations), reported after the ceasefire
│   ├── committee.py   /committee: the committee's funds (bribes in, spending out)
│   ├── herbal.py      /herbal (a random box from a 1531 herbal, from lib/herbal.json; ⛏️ digs to worse translations)
│   ├── malleus.py     /hammeredofwitches (a hand-picked witch-finding tip from the 1928 Malleus, lib/malleus.json)
│   ├── cure.py        /cure (Culpeper's 1653 remedy for an ailment) and /plant (what a herb treats, by any name or
│   │                  its Latin one); lookups in lib/cure.py, data in lib/cures.json
│   ├── slang.py       /vulgartongue lookup (1811 slang, or the slang for a plain word) and insult @someone
│   ├── deadword.py    /deadword: words English stopped using (Mackay, 1874), looked up or at random
│   ├── devils.py      !devils (on /words): Bierce's cynical definitions (1911), looked up or at random
│   ├── dream.py       !dream (on /esoteric): what a dream foretells (Miller, 1901), by thing or whole dream, or at random
│   ├── phrase.py      !phrase (on /words): where an idiom comes from (Brewer, 1898), the nearest idiom however it's worded
│   ├── beeton.py      /beeton recipe, menu and advice: Mrs Beeton (1861), recipes by dish or ingredient, the
│   │                  day's family dinner, household advice
│   ├── enquire.py     !enquire (on /household): a hint on anything from Enquire Within Upon Everything (1856)
│   ├── almanac.py     /almanac: a day from Hone's Every-Day Book (1826-27): saints, folklore, flower (with its
│                      plate, from almanac_plates.json), temperature.
│   │                  Dates are read by lib/reminders.py's parse_day (shared with campaign reminders).
│   │                  /almanac setup here posts the day's every morning (a Daily: daily.py)
│   ├── melancholy.py  !melancholy (on /household): a passage of Burton's Anatomy of Melancholy (1621) on a topic, or at random
│   ├── pliny.py       /pliny: a chapter of Pliny's Natural History (AD 77) on a topic, or at random
│   ├── pseudodoxia.py !pseudodoxia (on /nature): a chapter of Browne's Pseudodoxia Epidemica (1646) on a topic, or at random
│   ├── lyell.py       !lyell (on /nature): a passage of Lyell's Antiquity of Man (1863) on a topic, or at random
│   ├── bestiary.py    !bestiary (on /nature): a passage of Topsell's beasts (1607) and serpents (1608) on a beast, or at random
│   ├── lore.py        /lore: one search across every old book's OLD_BOOK, an entry from each, side by side,
│                      and the shelf commands (/nature, /folklore, /esoteric, /words, /household): the same on one
│                      shelf, or (book:) one of its books, by running that book's own command; book: comes first,
│                      so thing:'s autocomplete knows which book's entries to suggest
│   ├── play.py        /play game:<game> [pace] [start]: opens a lobby for any registered game
│   ├── crust.py       Crust, a /play game: the Changeling and the Household, from lib/crust.json
│   ├── wisdom.py      /wisdom: a random entry from any OLD_BOOK; Old Wisdom of the Day (/wisdom setup here),
│   │                  a Daily (daily.py) that picks a different book each day
│   ├── bread.py   /bread (How well do you 🍞?): a question a day from lib/bread.json, answered
│   │                  privately with lasting buttons (a DynamicItem); the next day's post (a Daily) gives the
│   │                  answer and who got it right, then the new question. Scores, streaks and loaves
│   ├── wonder.py      !wonder (on /nature, /folklore): a curiosity from Ten Thousand Wonderful Things (1894), with its engraving
│   ├── goblin.py      !goblin (on /folklore): a tale of Welsh fairies, ghosts and customs from British Goblins (1880)
│   ├── omen.py        /omen: an everyday superstition from The Magic of the Horse-shoe (1898)
│   ├── flower.py      !flowermeaning (on /folklore): a flower's Victorian meaning (Dumont, 1851), or the flowers for a meaning
│   ├── gem.py         !gemlore (on /esoteric): a stone and what was believed of it (Kunz, The Curious Lore of Precious Stones, 1913)
│   ├── talisman.py    !talisman (on /esoteric): a talisman, charm or star sign and its stones (Pavitt, 1922)
│   ├── magicsquare.py !magicsquare (on /esoteric): Agrippa's planetary magic squares, worked out, and the SATOR square
│   ├── secrets.py     !secrets (on /esoteric): a secret from the Boke of Secretes of Albertus Magnus (1560), or at random
│   ├── etiquette.py   /etiquette gentleman, gentlewoman, gentlethem and remind: 1860s rules for any situation
│   ├── anime.py       /anime (asks ANIME_USER_ID about a random AniList anime)
│   ├── movie.py       movie night: /nowplaying (!np; with rate, predict, bingo underneath) and /shhh (✅/❌ judging listener);
│   │                  related subcommands are one slash subcommand with an option (sync [time]), the old ones
│   │                  typed-only (with_app_command=False, extras["merged_into"]: see §6)
│   ├── movienight.py  /nowplaying schedule (set, show, reschedule, skip, cancel): when movie night is, kept apart
│   │                  from the film; worked out from the rule on every ask (lib/screenings.py), so asking changes
│   │                  nothing. 🔔 Remind me and ⚠️ Content warnings buttons (DynamicItems); reminder_loop pings
│   │                  whoever opted in. Added to movie's /nowplaying group in setup()
│   ├── units.py       /abm, /imperial, /metric
│   ├── timezones.py   /timezone (convert, set, show, clear); parsing lives in lib/timezones.py
│   ├── weather.py     /weather: Open-Meteo's forecast (lib/openmeteo.py) next to 1893 weather lore; /weather here
│   │                  (a private form) for where you are, posted without naming it (never stored, cached or logged)
│   ├── quotes.py      quotes (prefix group, slash group, right-click form)
│   ├── cc.py          /cc, conservative calls: a quote book of our own for the gag (the quotes' storage, cc_quotes)
│   ├── campaigns.py   campaigns, reminders, the reminder loop
│   ├── settings.py    /settings (shared state, whospray user)
│   ├── books.py       /books (Calibre-Web)
│   ├── rpg.py         /rpg (RPG rulebooks in a Dropbox folder; download links)
│   └── help.py        /help
└── lib/               plain Python, no Discord imports
    ├── abm.py         unit parsing and conversion (+ abm_units.json dataset)
    ├── malleus.json   /hammeredofwitches's tips: hand-picked from the 1928 translation, OCR fixed against the scans; no torture
    │                  or execution passages (tests/test_malleus.py checks)
    ├── ailments.py    /cure's dictionary: ~90 ailments, each with the names people use and Culpeper's 1653 terms
    ├── fuzzy.py       loose matching, no AI: any word order, small typos, filler ignored (best_match), autocomplete
    │                  (starting_first) and "which entries use this word" (containing). Used by /cure, /plant,
    │                  /vulgartongue, /deadword, !devils and /etiquette: use it for any new lookup rather
    │                  than writing another (look_up does a whole dictionary lookup: headword, then uses, then close)
    ├── cure.py        /cure's and /plant's lookups: ailments and herbs, matched with fuzzy.py
    ├── links.py       links into old books at the exact spot: Gutenberg text fragments (#:~:text=, scrolls to and
    │                  highlights the passage) and archive.org pages (with the word highlighted)
    ├── cures.json     /cure's remedies and /plant's herbs, built by tools/cure_build.py from Culpeper's Complete
    │                  Herbal (Gutenberg)
    ├── herb_latin.json  /plant's Latin names, checked by hand, keyed by the start of Culpeper's herb names
    ├── weather_lore.json  /weather's sayings: hand-picked and tidied from Inwards' Weather Lore (1893,
    │                  archive.org scan), each tagged with its weather and any months or day, and its page in the
    │                  scan with a word to highlight (tools/weather_lore_pages.py)
    ├── openmeteo.py   Open-Meteo forecast and place lookup (free, no key); None when it's down
    ├── ddd.py         content warnings for /nowplaying cw: Does the Dog Die's API (DDD_API_KEY), the topics most
    │                  voters say yes to, looked up at most weekly (movie_warnings)
    ├── tmdb.py        where a film's streaming, for /nowplaying: TMDB's free API (JustWatch's data), with
    │                  TMDB_READ_TOKEN; per country (TMDB_REGIONS: GB,PL,US), service names and JustWatch's page,
    │                  looked up at most weekly (movie_providers), with the film's poster and running time
    ├── screenings.py  movie night's schedule: one-off or recurring ("saturday 8pm" vs "saturdays 8pm", on
    │                  reminders.py's parser), and the next screening, worked out from the rule (skips, a moved one)
    ├── etiquette.py   /etiquette's situations: today's words (texting, D&D) filed under the manuals' topics
    ├── etiquette.json /etiquette's rules: hand-picked, word for word, from Routledge's and Hartley's manuals
    │                  (1860s, Gutenberg), each tagged with its topics
    ├── deadwords.json /deadword's words: hand-picked from Mackay's Lost Beauties of the English Language
    │                  (1874, archive.org scan), only ones really dead now, each with his definition and a quote,
    │                  and its page in the scan (tools/deadword_pages.py)
    ├── slang.json     /vulgartongue's dictionary (Grose, 1811), built by tools/slang_build.py from an allowlist
    │                  (slang_curation.json: entries kept, and the insults). Slurs and anything that punches down
    │                  were reviewed out once; the repo only records what was kept, never what was removed
    │                  (tests/slang_left_out.sha256.json fingerprints it so a test can check it stays out)
    ├── devils.json    !devils's entries (Bierce, 1911, Gutenberg), built by tools/devils_build.py from an
    │                  allowlist (devils_curation.json), the same way as slang.json (tests/devils_left_out.sha256.json)
    ├── dream.json     !dream's entries (Miller, 1901, Gutenberg), built by tools/dream_build.py the same way
    │                  (dream_curation.json, tests/dream_left_out.sha256.json). All three allowlist builds share
    │                  tools/gutenberg.py: downloading (falling back to Gutenberg's mirror) and the build run itself
    ├── beeton.json    /beeton's recipes, advice and family dinners (Gutenberg), built by tools/beeton_build.py from an allowlist of
    │                  paragraph numbers (beeton_curation.json, with "no_aside" for recipes whose aside is hidden).
    │                  Numbered-paragraph books split with gutenberg.numbered_sections, shared with Enquire Within
    ├── almanac.json   /almanac's days (both volumes of Hone, Gutenberg), built by tools/almanac_build.py: every
    │                  day's saints, flower and temperature, and the passages on almanac_curation.json (picked by hand,
    │                  keyed "volume:MM-DD:passage")
    ├── almanac_plates.json  a coloured plate of each of the almanac's plants, by Hone's Latin name: the image's
    │                  URL (Commons, at a width it serves, or BHL), its page, the accepted name and a credit; null for
    │                  a plant with no good plate. Linked, not kept. Picked by looking at each candidate that
    │                  tools/almanac_plates_find.py found (dev only; --check tests the links)
    ├── pliny.json     /pliny's chapters (all six Gutenberg volumes of Bostock and Riley), built by
    │                  tools/pliny_build.py from pliny_curation.json (keys like VIII.3); each keeps its volume and
    │                  the words to link to it by, taken from the page's text so they never span a footnote mark
    ├── pseudodoxia.json  !pseudodoxia's chapters (Browne, in Sayle's three-volume Works, Gutenberg), built by
    │                  tools/pseudodoxia_build.py from pseudodoxia_curation.json (keys like 3.5: book, chapter);
    │                  side-notes and footnotes taken out
    ├── bestiary.json  !bestiary's passages (Topsell, from EEBO-TCP's hand-keyed transcriptions, CC0), built by
    │                  tools/bestiary_build.py from bestiary_curation.json: single paragraphs, keyed by section
    │                  ("beasts:483", with its heading as a check) and paragraph, each filed under a modern name
    │                  ("Unicorn" for OF THE VNICORNE); each keeps its image in the archive.org scan of the printed
    │                  book and a word the scan's OCR has on that page, to highlight. Read by tools/tcp.py, which
    │                  every EEBO-TCP build shares (the long s, the strokes for m and n, "yᵉ", page images)
    ├── secrets.json   !secrets's magic (the Boke of Secretes, 1560, EEBO-TCP), built by tools/secrets_build.py the
    │                  same way from secrets_curation.json: only harmless magic, each tagged with what it's for
    │                  ("Enemies", "Fart") so modern words find it
    ├── wonder.json    !wonder's curiosities (Ten Thousand Wonderful Things, 1894), built by tools/wonder_build.py
    │                  from the book's web page (where its engravings are) and wonder_curation.json (titles
    │                  kept); each is numbered in book order and keeps its pictures' Gutenberg URLs
    ├── goblin.json    !goblin's tales (Sikes, British Goblins, 1880), built by tools/goblin_build.py from the
    │                  book's web page (T. H. Thomas's illustrations) and goblin_curation.json: its numbered
    │                  sections (book.chapter.section), each kept one given a title and other names. The web-page
    │                  builds (wonder, goblin) share gutenberg.html_text and gutenberg.titled
    ├── omen.json      /omen's superstitions (Lawrence, The Magic of the Horse-shoe, 1898), built by
    │                  tools/omen_build.py from the book's web page and omen_curation.json: paragraphs, or short
    │                  runs of them (essay.subsection.paragraph, "to" for a run), each kept one given a title
    │                  and other names (gutenberg.titled_keep, shared with goblin)
    ├── flowers.json   !flowermeaning's flowers (Dumont, The Language of Flowers, 1851), built by
    │                  tools/flower_build.py from the book's web page: its Dictionary of Flowers, its chapters
    │                  (joined to the dictionary's flower by name) and its six plates, and flower_curation.json
    │                  ("keep" by name; "no_text" keeps the meaning but not the chapter)
    ├── gems.json      !gemlore's passages (Kunz, The Curious Lore of Precious Stones, 1913), built by
    │                  tools/gem_build.py from the book's web page (chapters I to X; XI, on remedies, left
    │                  out) and gem_curation.json: paragraphs or runs (chapter.section.paragraph, read by
    │                  gutenberg.headed_paragraphs, shared with omen), each with a title, its stones and
    │                  maybe one of the book's pictures
    ├── bread.json /bread's questions, built by tools/bread_build.py: from the books (a lost word's,
    │                  a bit of slang's, a Bierce definition's, a phrase's or a flower's first sense, with three
    │                  other entries' as the wrong answers) and hand-written scenarios (etiquette, Hone's
    │                  customs, omens, Lyell's cave finds), each checked against its passage, its note quoting it;
    │                  and modern facts ("origins"), each with its own source and link. bread_curation.json: what was
    │                  left out (every built question was read; leave_out's answers aren't offered as wrong
    │                  ones either, not_asked's are) and the scenarios
    ├── crust.json     Crust's cards (a theme and eight words from /bread's reviewed ones), built by
    │                  tools/crust_build.py from crust_curation.json
    ├── talismans.json !talisman's passages (Pavitt, The Book of Talismans, Amulets and Zodiacal Gems, 1922),
    │                  built by tools/talisman_build.py from the book's web page and talisman_curation.json:
    │                  paragraphs or runs (part.chapter.paragraph), each with a title and other names; a
    │                  passage citing a plate shows it (talisman_build.PLATES: the ones that may be shown)
    ├── roman.py       Roman numerals to numbers (/pliny's books, !pseudodoxia's chapters)
    ├── lyell.json     !lyell's excerpts (Lyell, Antiquity of Man, Gutenberg), built by tools/lyell_build.py from
    │                  lyell_curation.json, which lists them word for word under the book's own section headings;
    │                  the build checks each is in its section (Rastall's 1914 notes left out)
    ├── melancholy.json  !melancholy's excerpts (Burton, Gutenberg), built by tools/melancholy_build.py from
    │                  melancholy_curation.json, which lists them word for word; the build checks each is in the book
    │                  (footnote marks, escaped Greek and Unicode forms aside) and works out the words a link can find
    │                  it by on the web page, where the footnote marks are still in the text
    ├── enquire.json   !enquire's hints (Gutenberg), built by tools/enquire_build.py: risky topics left out whole, the
    │                  rest from an allowlist keyed "number. title" (enquire_curation.json; the book reuses two numbers)
    ├── phrases.json   !phrase's idioms: hand-picked from Brewer's Dictionary of Phrase and Fable (1898, archive.org
    │                  scan; not on Gutenberg), OCR mended against the page, each with its page in the scan
    ├── oldmoney.py    old money (£ s. d.) in today's: /beeton's "2s. 3d." is "about £17 now" (£1 in 1861 is about
    │                  £155; SINCE_1861 to update)
    ├── insurance.py   /insurance's two clocks (microwave: real cover; car: the countdown shown), from ID + minute
    ├── herbal.json    /herbal's data: built by tools/herbal_build.py (archive.org OCR -> Google Sheets' GOOGLETRANSLATE)
    ├── reminders.py   schedule parsing, dates, warnings, next-occurrence maths
    ├── library.py     Calibre-Web OPDS client
    ├── dropbox.py     Dropbox API client for /rpg: refresh-token login, folder listing, temporary links
    ├── anilist.py     random popular anime from AniList
    ├── timezones.py   timezone and time parsing for /timezone
    └── letterboxd.py  reads public Letterboxd list and film pages (no open API); only letterboxd.com/boxd.it URLs
tests/                 pytest; fakes.py has stand-ins for Discord objects
```

**Dependency direction:** `lib` depends on nothing in `ktdi`. `features` depend on `config`, `db`, `common`, `lib`.
`bot.py` depends on `features/__init__.py` (the list) only. Features should not import each other, except `help`,
which only calls the optional hooks described in §6.

## 4. Startup

1. `bot.py` → `ktdi.bot.main()`.
2. `config` loads `.env` (or `.env.dev` with `--dev`) at import.
3. `create_bot()`: `db.init(DB_PATH)` creates missing tables and runs upgrades, loads shared-state settings;
   creates `KTDIBot` and stores it in `common.bot`.
4. `setup_hook()` (after login, before gateway connect):
   - loads every extension in `FEATURES` (each `setup(bot)` registers its commands, listeners and loops);
   - for each server in `GUILD_IDS`: copies global commands to that server, removes `/books` where the library isn't
     available, syncs; then clears global commands so nothing appears twice. With no `GUILD_IDS`, syncs globally.
5. `on_ready` logs `Logged in as …`.

Server-only registration (`GUILD_IDS`) is deliberate: global slash command changes can take a long time to reach
clients; per-server changes are instant.

## 5. Features

Each feature file is a discord.py **extension**: commands are module-level functions, and `async def setup(bot)` at
the bottom registers them (`bot.add_command`, `bot.tree.add_command`, `bot.add_listener`, `loop.start()`).
Extensions were chosen over Cog classes so commands stay plain functions that tests can call directly
(`run(quotes.quote_slash_add.callback(interaction, ...))`).

### Command styles

- **Hybrid commands** (`@commands.hybrid_command` / `hybrid_group`) are the default: one function serves `/spray` and
  `!spray`. Use `ctx.send(..., ephemeral=True)` for private replies; it is ignored for `!` commands, which can't be
  private.
- **Separate prefix and slash versions** are used when they need different arguments. Quotes do this: `!quote` parses
  replies, `@mentions` and free text itself, while `/quote add` has typed options. Both call the same action
  functions (`save_quote`, `show_quote`…), which return a `Reply` that `send_reply()` / `respond()` deliver.
- **Right-click message commands** (`app_commands.context_menu`): "Save quote" (with a `discord.ui.Modal` form) and "Phrasing" (replies to the message). Discord allows 5 per bot; they don't count in the slash menu.
- **Prefix group roots** can take free text (`!quote @Dave text`, `!campaign Monday game`); the slash side only has
  subcommands.

### Background work and events

- Listeners: `on_message` (blame's recent speakers), `on_raw_reaction_add` (💦 spray, 🔔 subscribe),
  `on_raw_reaction_remove` (🔔 unsubscribe). Use the `raw_` events so reactions on messages from before a restart
  still count.
- `campaigns.reminder_loop` runs every 30 seconds; `daily.daily_loop` every minute. Both always move a due row on
  to its next time, even when sending fails, so nothing is posted over and over.
- Code with no `ctx` to hand uses `common.bot` (the running bot) for `get_channel`, `user`, `guilds`.

### In-memory state (lost on restart, by design)

`fun.recent_speakers` and `fun.last_blame` (blame and bribe work per channel and are meant to be ephemeral), and
`books.recent_books` (a cache so `/books download <id>` knows
formats and sizes).

### Adding an old book

Every old book (a dictionary, bestiary or almanac in 📚 Words & wisdom, 🐉 Beasts & magic or 🌿 Hearth & herbs) is also a
source for `/lore`, its shelf and Old Wisdom of the Day, so adding one comes with declaring it. Its feature sets
`OLD_BOOK = oldbooks.OldBook(...)` (see `ktdi/oldbooks.py`) with:

- a `random` entry (what Old Wisdom of the Day posts);
- if it can be searched by topic, `find`, `title`, `link` and `text` (what `/lore` asks and quotes), and `names`
  (its entries' names, for autocomplete on its shelf: `lambda: DICTIONARY.names`);
- its `shelves`: which of `/nature`, `/folklore`, `/esoteric`, `/words` and `/household` ask it (one or more). A book
  that's mostly one shelf with some entries on another gives `entry_shelves` too (`/omen`'s charms against witches
  are folklore and esoteric).

**A new book has no slash command of its own.** Discord's command list was getting long, so books are asked through
their shelf (`/esoteric book:talisman thing:scarab`): the book's command is a plain `commands.command` (typed-only,
`!talisman scarab`, which is what the shelf runs), with no `app_commands.describe` or autocomplete (the shelf has
those), and its OldBook says `own_command=False`. Only a book that does something a lookup can't (`/beeton menu`,
`/etiquette remind @someone`) or is a favourite people reach for gets a hybrid command too, and stays
`own_command=True`. `tests/test_lore.py` checks the two agree, and that the shelf can ask every book in its menu.

A test fails until it's declared. Then name it on its shelf: the shelf's `about` in `oldbooks.SHELVES` (its `/help`
page, which lists the shelf's books by itself), the shelf's row in [docs/COMMANDS.md](docs/COMMANDS.md), and a row
of its own under it (`esoteric book:talisman [thing]` (typed: `!talisman`)). Then the usual: a `/help` page (its
docstring), a mention under its shelf in the README's section index, `SHELVED_BOOKS` in
`tests/test_registration.py` (or `SLASH_COMMANDS`, if it has its own), and the curation rules in `AGENTS.md`.

A new shelf is an entry in `oldbooks.SHELVES` (its command makes itself, with its section: `category`), its name in
`tests/test_registration.py`, a row in [docs/COMMANDS.md](docs/COMMANDS.md) and the README's index, and `shelves=` on
the books that belong on it.

## 6. /help

`/help` is built from the registered prefix commands and printed with a `/`. It's three levels, so it never becomes
one intimidating wall: the front page (`help.START_HERE`'s picks, then one line per section, with a menu that opens a
section privately for whoever picks it), a section's page (`/help old oddities`: each command once, a group as
`/quote …`), and one command in detail (`/help quote`). Features extend it without `help.py` changing:

- A command's docstring is its `/help <command>` detail, written for the people using it (discord.py reads it as the
  command's `help`): what it does beyond its one-line `description`, how to word things, examples. Every listed
  command needs it (or `help_extras` fields): a test fails on a help page that only repeats the one-liner. The page
  adds every way to type it, aliases included, by itself.
- `help_extras(command) -> (extra description, [(field name, text, inline), ...])`: more detail for
  `/help <command>` and `/help <group> <subcommand>` (fields, like `/abm`'s units). Return `("", [])` for commands
  that aren't yours.
- `HELP_CATEGORY = "🎲 Fun"`: the section the feature's commands are in. One command can differ with
  `extras={"category": ...}` (`/loot` and `/linux` are 🎲 Fun, the rest of `fun.py` is 💦 Rap sheet). Sections are
  `help.CATEGORIES` (in order, each with its front-page line); a new one goes after those; a command with no section
  lands in 🧩 Other, which a test refuses.
- `main_help_lines() -> [(category, line)]`: extra lines in a section for things that aren't commands (e.g. 💦).
- Command `extras`:
  - `"prefix_only": True` → shown as `!quote anon`, left out of the `/…` summary.
  - `"available": fn(guild) -> bool` → hidden from `/help`, and not synced as a slash command, where it can't be
    used (`/books`, `/rpg`).
  - `"configured": fn() -> bool` → not synced at all when the feature isn't set up on this bot (`KTDIBot.unavailable_commands`).
  - `"private": True` → never logged with who used it (see §9).
  - `"hidden": True` → a cryptid: left off the main `/help` list, though `/help <name>` still works. Make it a plain
    `commands.command` (`!`-only) too: Discord's slash menu shows every slash command, and a bot can't hide one from
    it. `/help` titles `!`-only commands with `!`. **Cryptids are deliberately left out of the README, docs/COMMANDS.md and these docs**
    (an exception to keeping the README complete): they're only meant to be found by seeing one used, or by reading
    the code. Don't add them back.
- `"merged_into": "nowplaying sync"` → a subcommand that's only typed now (`with_app_command=False`), because
  Discord lists every slash subcommand as its own line and it was merged into another as an option (`!np sct` is
  `/nowplaying sync <time>`). Left off its group's `/help` list; its own page says where it went.
- A book asked through its shelf (`OldBook.own_command=False`) is left off its section's list (its shelf's page lists
  it, from `lore.help_extras`), and its own page is titled the shelf way: `/esoteric book:talisman [thing]`.
- If a prefix command's arguments are in a different order to its slash version, set `usage=` to the slash form
  (e.g. `quote add`).

**Discord limits** (Discord rejects the *whole* message if exceeded): embed field value 1024 characters, embed total
6000, 25 fields. `help.add_help_field()` / `fit_embed()` trim and log instead of failing, and
`tests/test_registration.py` checks every help page. Split long help into several topic fields, as campaigns does.

The main list is one field per category, one line per command. A category over 1024 characters carries on in a
"(cont.)" field, and if the fields outgrow one embed, `help.paginate()` spreads them over pages with ◀ / ▶ buttons
(`HelpPages`, only the person who asked can flip them). Today it's one page (6 fields, ~1,700 characters), so the
buttons don't appear; tests force pagination to keep that path working.

## 7. Data

One SQLite file, opened once (`db.conn`). Schema lives in `db.SCHEMA`; changes to existing tables go in
`db._upgrade()`.

| Table | Holds |
|---|---|
| `sprays` | spray count per (server, person) |
| `bribes` | bribe count and total per (server, person) |
| `briber_role_holders` | who holds the Champion Briber role, per server |
| `cc_quotes` | /cc's book: the quotes' columns, numbered on its own, nobody named (`user_id` always 0, `context` unused) |
| `quotes` | quotes; `user_id = 0` means anonymous; `message_id` links to the original (dropped for anonymous) |
| `campaigns` | alias → D&D Beyond / VTT links, per server; `alias_key` is the lowercased alias |
| `campaign_reminders` | one per campaign: schedule, start time, `lead_minutes`, `next_run`, setup message |
| `campaign_reminder_subscribers` | who reacted 🔔 to a reminder |
| `guild_settings` | per-server settings: shared state, and the Don (`whospray_user_id`: who `/whospray` asks and `/tdoi` obeys). Never shared between servers. |
| `don_orders` | times each person sprayed themselves on the Don's orders (`/tdoi`), per (server, person) |
| `bad_counts` | times each person was told off with `/bad @them` or `/badbonk @them`, per (server, person). Its own rap sheet line; not a spray. |
| `spray_expunges` | sprays each person paid to remove (`/expunge`), per (server, person). Subtracted from sprays on read; sprays are never deleted. |
| `spray_bails` | sprays removed from someone's record by someone else (`/bail`), per (server, person, payer). Also subtracted on read. |
| `movie_own_warnings` | /nowplaying cw add: warnings we add to a film (things Does the Dog Die doesn't track), by guild and `title_key` |
| `movie_warnings` | /nowplaying cw: a film's content warnings per Does the Dog Die, by `title_key` (JSON, or NULL if the site didn't know it), refreshed at most weekly |
| `movie_providers` | what TMDB/JustWatch said a film's on, by `title_key` (JSON, or NULL if TMDB didn't know it), refreshed at most weekly |
| `movie_streams` | where a film's streaming: links people added (`/nowplaying set stream:`), by guild and the film's `title_key`, so they stay with it for rewatches |
| `movies` | one row per **watch** of a film: title (and `title_key`, casefolded, to match rewatches), who set it, started/paused/ended times, seconds paused, `watch_number` (fixed at `/nowplaying start`, counting earlier watches through `scope()`), `archived_at` for the watchlist (the to-watch list: added, imported from Letterboxd, or set aside unstarted), `link` (its Letterboxd page), `dropped_at` (taken off the watchlist; kept) and `struck_at` (struck off as watched: still listed, crossed out, left out of random votes) and `from_watchlist` (lined up from the watchlist: when that watch ends, `keep_on_watchlist_struck()` adds a fresh struck entry, since the watch's own row keeps its ratings and predictions). A server's current film is its row that's neither ended nor archived; that and the watchlist are per server, never shared. `/nowplaying history` and `/nowplaying predictions` read through `scope()`. Nothing is deleted: a film swapped or ended before it starts is archived, predictions and all, and `/nowplaying set` of the same title restores it. |
| `movie_votes` / `movie_vote_options` | `/nowplaying vote`: the Discord poll's message, and which poll answer (1, 2, 3...) is which watchlist film. The votes themselves stay in Discord; the bot reads them when the poll closes (`/nowplaying vote end`, or the "poll results" message Discord posts when its time runs out). One open vote per server. |
| `movie_schedules` | `/nowplaying schedule`: when movie night is, one row per server, separate from `movies` (changing the film never moves it, and moving it never touches the film, predictions or bingo). A recurring rule (`days`, `time`, `every_weeks`, `anchor`, as `campaign_reminders`) in the `zone` it was set in, and/or `extra_at` (a one-off, or a screening moved by reschedule); `skipped` lists regular dates skipped or moved. The next screening is never stored: it's worked out each time (`screenings.next_screening`), so asking changes nothing. `reminded_for` is the screening the last reminder went out for. |
| `movie_night_reminders` | who pressed 🔔 Remind me, per server: pinged `lead_minutes` before each movie night, and when it moves, is skipped or is cancelled. Kept when the schedule changes. |
| `movie_ratings` | `/nowplaying rate` scores, per (movie, person) |
| `movie_predictions` / `movie_prediction_votes` | sealed `/nowplaying predict`ions, each tied to its film by `movie_id`. `message_id` is set when `/nowplaying end` reveals them, and ✅/❌ reactions on that message are the votes (called it if ✅ > ❌). Only revealed ones are ever shown (`/nowplaying history <film>`, rap sheets); archived films keep theirs, still sealed. |
| `movie_canon` / `movie_canon_votes` | `/nowplaying canon` claims, against the watch they were proposed in (`movie_id`) and the title (`title_key`), so accepted canon (✅ > ❌, proposer can't vote) is read out at the start of later watches. The ✅/❌ listener is shared with predictions (`movie.VOTE_TABLES`). |
| `movie_objections` | `/nowplaying objection`: who, how far into the film (`at_seconds`), the reason and the committee's ruling (`sustained`, about one in six). Shown in the film's report (`/nowplaying history <film>`). |
| `movie_bingo_marks` / `movie_bingo_wins` | squares marked and wins. Cards aren't stored: `movie.bingo_card()` shuffles the squares with a seed of (movie, person). |
| `user_timezones` | each person's own timezone (`/timezone set`), per person, not per server: an IANA name or a fixed offset like `UTC+5:30`. Logged as "set their timezone", never which one. |
| `spray_futures` | `/sprayfutures` bets: who bet on whom, the stake, `hours`, the day's `rate` and the `amount` on the line (stake × hours plus interest, fixed when placed), when it expires, and how it settled (`outcome` won/lost, `paid` on a win, capped so a record never goes below zero, and `sprayed_by`, never the bettor). Lost amounts and paid winnings are part of `fun.get_spray_count`. Every spray goes through `fun.after_spray`, which pays out open bets on the target; `futures.expiry_loop` settles the rest as lost. |
| `hostilities` | every spray, `/bad`, `/badbonk` and `/vulgartongue insult` at someone else (not yourself), with when and where, from `fun.after_spray`, `fun.tell_off` and `slang.slang_insult`; `detail` is which insult. `war_id` is set once it's part of a war; `covered` if insurance paid out (not a casualty). The only timestamped record of sprays: the `sprays` table is just counts. |
| `wars` | `/wars`: a burst of hostilities in one channel (`wars.CONFLICT_ACTS` within `CONFLICT_WINDOW`). It's secret while it's going on (`ended_at` NULL, `title` ''); `wars.ceasefire_loop` ends it after `CEASEFIRE` without an act, classifies it (a diplomatic incident if it has fewer than `CONFLICT_ACTS` sprays and bads, mostly insults; otherwise a war with `WAR_ATTACKERS`+ attackers, or a special military operation; not stored, worked out from its hostilities), names it from what happened (`title_options`) and posts the report in its channel. Conflicts are per channel; the archives (`/wars`, numbered in order) are per server. The report's random bits are seeded by the conflict's id, so it reads the same every time. |
| `insurance_policies` | `/insurance buy`: who, the premium, when it was bought, and both clocks' expiries. `microwave_expires_at` is the real cover; `car_expires_at` is only ever shown. A person's newest policy is the one in force. Durations come from `lib/insurance.py` (user ID + UTC minute, no randomness, on purpose). |
| `insurance_claims` | what a policy covered: who was sprayed or told off, by whom, on which policy, and `kind` (`spray`, or `bad` for `/bad` and `/badbonk`). Every spray goes through `fun.take_spray` and every telling-off through `fun.tell_off`, which record either the spray/bad or a claim (never both); covered sprays still go on to `fun.after_spray`, so spray futures pay out. |
| `spray_rates` | the daily spray interest rate (1-20%), one row per day: picked at random the first time it's needed after `SPRAY_RATE_TIME` (in `BOT_TIMEZONE`). Bot-wide, so no `guild_id`. |
| `daily_posts` | what each server has posted every day (`kind`: Old Wisdom of the Day, the almanac, the daily bread): the channel, the time (BOT_TIMEZONE), when it's next due (UTC), and what it remembers from the last one (wisdom: the book, so it's not the same twice). |
| `bread_bakes` | each server's `/bread` questions, one a day: which question (its id in `bread.json`), its four answers in the order shown and which is right, the post, and `closed_at` once the next day's post has given the answer (one open per server). |
| `bread_answers` | one answer per person per question (`PRIMARY KEY (bake_id, user_id)`: no changing it), and whether it was right. Nobody's told what anyone picked until it's closed; scores read them through `scope()`. |
| `game_sessions` / `game_players` | /play: each game from lobby to reveal (its pace, phase, the step it's waiting on and that step's deadline and nudge, and the game's own state as JSON) and who's in it, in the order they joined. Edited in place; a restart carries on from here. |
| `game_results` | every finished game's points, win and role per player: kept for all-time tables later (nothing shows them yet). |
| `game_waiting` | who pressed ➕ Join next round mid-game: dealt in when that game's Play again opens the next lobby. |
| `game_pings` | who's asked to be pinged when it's their move in a game (🔔). Nobody else is. |
| `herbal_posts` | each `/herbal` post: which box from `herbal.json` and how deep it's been dug with ⛏️, so a dig carries on after a restart. |
| `committee_spending` | what the committee's money was spent on (`/committee spend`): amount, item, who. Money in isn't stored separately: it's the `bribes` totals (bribe, expunge, bail and insurance premiums all record a bribe), so the balance is bribes minus spending, both read through `scope()`. |

### Rules

- **Every row records the server it came from (`guild_id`).** Never move or copy rows between servers. The two
  exceptions: `user_timezones` (a person's timezone is about them, not a server, so it follows them everywhere, and
  only exists if they set it) and `spray_rates` (one daily rate for the whole bot).
- **Reads go through `db.scope(guild_id)`**, which returns a `WHERE` condition + parameters (see §8). Writes always
  record the server the command ran in.
- **Changes to an existing row target that row's own server**: e.g. editing a campaign uses `campaign.guild_id`, not
  `ctx.guild.id`. Reminders belong to their campaign's server (`get_campaign_exact`), even if set up from another.
- **Counters are summed on read** (`SUM(count)` across the servers in scope), not stored pooled. Removals are
  recorded as their own counter and subtracted (sprays minus expunges minus bails, plus lost spray futures minus won ones), so nothing is ever deleted from another
  server's rows.
- **Upgrades are additive**: add columns with defaults that keep old behaviour (e.g. `lead_minutes DEFAULT 0` kept old
  reminders pinging at their old time). Never drop or rewrite data in an upgrade. `db.init()` must work on any older
  database.
- SQL placeholders (`?`) for every value. `scope()` only ever produces fixed text with `?`, so f-string-ing its
  condition in is safe; never f-string user input.
- Quote IDs are global (autoincrement), so `#12` is the same quote on every server that can see it.

## 8. Shared state

Per-server setting, stored in `guild_settings`; a server with no row counts as **shared**. Changed with
`/settings shared_state` (needs Manage Server).

```python
db.scope(guild_id):
    isolated server            -> "guild_id = ?",          [this server]
    shared, nobody isolated    -> "1 = 1",                  []
    shared, some isolated      -> "guild_id NOT IN (?, ?)", [the isolated servers]
```

Covers quotes, sprays (including Don orders), bribes and campaigns. Not books (per `BOOKS_GUILD_IDS`), not roles (each server gives out its
own Champion Briber role), not blame/bribe state (per channel, in memory). Switching is reversible because nothing
moves; only the condition changes. Campaign aliases must be unique across the servers in scope; lookups prefer the
asking server's own row.

## 9. Logging and privacy

Everything logs through `logging.getLogger("ktdi")` (`common.log`) to the file and the journal.

- Every command is logged with who ran it and what they typed (`KTDIBot.on_command`), **except** commands whose root
  has `extras["private"]`.
- **`/books` is never logged against a person**: no user, search text, title or book ID. `LibraryError(private=True)`
  marks errors that name a book; log `error.log_text`, never `str(error)`. aiohttp errors are reduced to their type,
  because their messages can contain the request URL. `tests/test_books.py` checks the logs.
- **`/rpg` gets the same treatment**: no user, search text, rulebook name or number. `DropboxError(private=True)` marks
  errors that name a file. Only the size of a sent link is logged. `tests/test_rpg.py` checks the logs.
- **Dissociating a quote doesn't log who asked**, since that would reveal whose quote it was. Saving a quote logs who
  saved it, not who said it.
- Replies never ping unexpectedly: quote and campaign replies use `NO_PINGS`; reminders ping only subscribers and
  never @everyone.

## 10. Reminders

- **The time in a schedule is when the game starts.** `lead_minutes` is the optional warning; the ping goes at
  start − lead. `Reminder.next_run_at` is the ping; `next_game_at` is the session it's for.
- Times are in `config.REMINDER_TIMEZONE` (defaults to `config.BOT_TIMEZONE`, the bot's own timezone, which defaults
  to Europe/London and is also `/timezone convert`'s fallback). Always build local times with `zoneinfo` so summer
  time is handled; store UTC ISO strings.
- **Fortnightly** schedules have an `anchor` date: its week is an "on" week. `from <date>` sets it; `skip` on a
  fortnightly game moves the whole cadence a week (the anchor moves); `reschedule next <date>` re-anchors.
- The loop sends anything due, up to `REMINDER_GRACE` (1 hour) late, then **always** moves `next_run` on, so a failure
  can't cause repeated pings.
- Subscribing is a 🔔 reaction on the setup message (`reminder_for_message`). Replacing a reminder with a new
  `/campaign remind` resets subscribers; `reschedule` and `skip` keep them.
- All parsing and date maths live in `ktdi/lib/reminders.py` and are tested without Discord.

## 11. Libraries (`ktdi/lib`)

- **`abm.py`**: parses metric input (`3cm`, `20C`, `100 km/h`) into a dimension + SI value, then either picks an
  absurd unit from `abm_units.json` (`convert`) or converts sincerely (`to_imperial`). `to_metric` (/metric) is the
  other way round, from its own table of imperial and US units (`_imperial(...)`: a unit that differs in the UK
  and US, like a pint, has both values, and both are given unless it's typed as `US pint`); heights and weights
  can be two parts (`5ft 10`, `11st 4lb`: `COMPOUNDS`). To add absurd units, add
  entries to the JSON (`id`, `name`, `plural`, `dimension`, `si_value`, `accuracy`, optional `article`); to add input
  units, `_add(...)` in `abm.py`. Temperature compares in kelvin; decibels compare to the nearest reference point.
- **`reminders.py`**: `parse_schedule`, `split_lead`, `split_start`, `parse_date`, `next_occurrence`,
  `first_on_or_after`, `describe*`. Raises `ScheduleError` with user-safe messages.
- **`library.py`**: Calibre-Web OPDS search (follows pagination) and download (prefers formats in order, respects
  Discord's upload limit). Basic auth is built by hand (aiohttp's `BasicAuth` is deprecated).
- **`dropbox.py`**: swaps the refresh token for short-lived access tokens (and retries once on a 401), lists the folder
  recursively (cached 10 minutes), searches it by words in the path, and makes 4-hour temporary links. Only for files
  in its own listing, so nothing outside the folder can be fetched. `ktdi/tools/dropbox_login.py` gets the token.
- **`anilist.py`**: `random_anime()` picks one of AniList's 500 most popular non-adult anime (GraphQL, no key needed,
  10 s timeout). It never raises: if AniList is unreachable it picks from `FALLBACK_TITLES`. Tests never call the
  real API; they fake `random_anime` or point `API_URL` at a closed port.

## 12. Tone and content

- The humour is the group's in-jokes and absurd comparisons. **Never mock America, imperial units or Fahrenheit**; 
    American reference points in `/abm` are fine because they're genuinely useful.
  `/imperial` and `/metric` are sincere and sign off with ❤️.
- Error and refusal messages are friendly, say what to do instead, and are private (`ephemeral`) where possible.
- British English in user-facing text.

## 13. Testing

```bash
pip install -e ".[dev]"
python -m pytest            # ~3 seconds
```

- `tests/conftest.py` gives every test a fresh in-memory database, a `FakeBot` in `common.bot`, and never reads the
  real `.env` (`KTDI_NO_DOTENV=1`).
- `tests/fakes.py`: `User`, `Guild`, `Channel`, `Message`, `Ctx` (`slash=True/False`), `Interaction`, `FrozenClock`.
  Call commands directly: `run(feature.command.callback(ctx, ...))`; check `ctx.last.content`, `.embed`, `.private`.
- Freeze time with the `clock` fixture: `clock.set(datetime(...), campaigns)` patches that module's `datetime.now()`.
- `test_registration.py` loads every feature onto a real `KTDIBot` and checks the command list, listeners and that
  every `/help` page, including the main list, fits Discord's limits. Update its expected lists when you add commands.
  It also checks docs/COMMANDS.md mentions every command and subcommand, the README's index every command, this
  file every feature file (and none of them a cryptid), and that
  `.env.example` has every setting `config.py` reads.
- `test_books.py` runs a fake Calibre-Web with aiohttp; `test_rpg.py` runs a fake Dropbox.

## Rules for changes

1. **Run the tests before and after.** Add tests for new behaviour in the matching `tests/test_<feature>.py`.
2. **New feature** → new `ktdi/features/<name>.py` with `setup(bot)`, add it to `FEATURES`, optionally `help_extras`.
   New settings go in `config.py` and `.env.example`.
3. **Help and README stay accurate.** Command descriptions appear in `/help` automatically; anything that isn't a
   command (reactions, extra tips) needs `help_extras` / `main_help_lines`. Give new features a `HELP_CATEGORY`, and each command a docstring for its `/help` page. Add the command's row to [docs/COMMANDS.md](docs/COMMANDS.md) and its line to the README's section index.
4. **Data:** reads through `db.scope()`, writes record the current server, edits target the row's own server,
   schema changes are additive upgrades in `db._upgrade()`.
5. **Privacy:** nothing about `/books` or `/rpg` use may be logged against a person, and where someone is
   (`/weather here`, asked in a form so it's not a visible command option) is never shown, stored or logged: not in the database, not in the place cache, not in the
   log (all three are marked `extras["private"]`). Don't add logging that reveals what a
   dissociated/anonymous action was meant to hide.
6. **Discord limits:** slash command and option descriptions ≤ 100 characters, ≤ 25 options/choices/autocomplete
   results, embed fields ≤ 1024, embeds ≤ 6000, uploads 10 MB on unboosted servers, and a reply to a slash command
   within 3 seconds (call `ctx.defer()` first if it may be slower).
7. **Don't break the start command.** `python /opt/ktdi/bot.py` must keep working; don't move `.env`, `ktdi.db` or
   `logs/` without updating deployment.
8. **Permissions pattern:** people can change what they created; whoever it's about can change it where that makes
   sense (quotes); `manage_messages` (mods) can change anything; server settings need `manage_guild`, except choosing the Don, which only the user IDs in `WHOSPRAY_ADMIN_IDS` (`.env`) can do.
9. **Commits are made by the maintainer.** Assistants make and verify changes; they don't commit or push.

## Decisions and their reasons

| Decision | Why |
|---|---|
| Extensions, not Cog classes | Plain functions are easy to test and moved over unchanged; same one-file-per-feature split. |
| Hybrid commands by default | One implementation for `/` and `!`; people use both. |
| Quotes split into prefix and slash versions | `!quote` needs to read replies and free text; `/quote` needs typed options. |
| Server-only slash registration | Instant updates; global registration was slow and caused confusing stale commands. |
| One SQLite file, `guild_id` on every row | Simple backups; makes shared state a read-time `WHERE` instead of data migration. |
| Shared state on by default, stored in the DB | The maintainer's servers are meant to share; per-server rows mean no second source of truth in `.env`. |
| Blame/bribe state in memory | It's a per-channel, in-the-moment joke; persisting it adds complexity for no benefit. |
| One reminder per campaign; warnings as `lead_minutes` | Matches how the group plays; the schedule stays "when the game starts". |
| `/books` private and unlogged | People shouldn't feel watched for what they read. |
| `/rpg` sends Dropbox links, not files | Rulebooks are usually 50–300 MB, far over Discord's upload limit. Links last 4 hours. |
| Root `bot.py` launcher kept | The systemd service never needs editing. |
