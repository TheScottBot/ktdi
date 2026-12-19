"""/nature book:lyell [topic] (typed: !lyell [topic]): Sir Charles Lyell's The Geological Evidences of the Antiquity of
Man (1863, public domain), the book that told the Victorians people are far older than they'd thought: flint axes
beside mammoth bones in the Somme gravels, the Neanderthal skull from a quarried cave near Düsseldorf, Brixham Cave
sealed under its stalagmite, the burial-place at Aurignac, the Swiss lake-dwellings, and how languages are born,
compete and die like species.

The passages are excerpts picked by hand, word for word, into ktdi/lib/lyell.json (ktdi/tools/lyell_build.py checks
each against the book). !lyell on its own is a random one; !lyell <topic> finds one in a section of the book about it
(by a title for the section: "Brixham Cave, near Torquay"), or one that mentions it.
"""

import json
from pathlib import Path

import discord
from discord.ext import commands

from ktdi import oldbooks
from ktdi.lib import links

HELP_CATEGORY = "🐉 Beasts & magic"
DATA = Path(__file__).resolve().parent.parent / "lib" / "lyell.json"
SOURCE = "Lyell, The Geological Evidences of the Antiquity of Man (1863)"
BOOK = 6335  # Project Gutenberg
COLOUR = discord.Color.from_rgb(150, 111, 51)  # Cave earth

PASSAGES: list[dict] = json.loads(DATA.read_text(encoding="utf-8"))["passages"]


def dictionary(passages: list[dict]) -> oldbooks.Dictionary:
    return oldbooks.titled(passages)


DICTIONARY = dictionary(PASSAGES)


def url(passage: dict) -> str:
    """The book, scrolled to the excerpt (by its anchor: words with no footnote mark among them on the page)."""
    return links.gutenberg(BOOK, passage.get("anchor") or passage["text"])


def passage_embed(passage: dict, others: int = 0) -> discord.Embed:
    return oldbooks.passage_embed(passage, others, emoji="🦴", colour=COLOUR, link=url(passage),
                                  footer=f"{SOURCE}, chapter {passage['chapter']}",
                                  more="He has more on that: ask again ({n} passages).")


def lyell_embed(topic: str | None) -> discord.Embed:
    """A passage on the topic, or (no topic) any."""
    return oldbooks.one_passage(DICTIONARY, topic, passage_embed, emoji="🦴", colour=COLOUR,
                                nothing="Nothing from Lyell on that here. Try "
                                        "Neanderthal, flint, mammoth, caves, burial, glaciers or language.")


@commands.command(name="lyell", aliases=["antiquityofman", "cavemen"],
                  description="Lyell's Antiquity of Man (1863): cave finds, flint axes, Neanderthals and mammoths.")
async def lyell(ctx: commands.Context, *, topic: str | None = None):
    """A passage of Sir Charles Lyell's The Geological Evidences of the Antiquity of Man (1863), the book that told the
    Victorians people are far older than they'd thought: flint axes beside mammoth bones in the Somme gravels, the
    Neanderthal skull found by quarrymen near Düsseldorf, Brixham Cave sealed under its stalagmite, the burial-place at
    Aurignac, the Swiss lake-dwellings, the ice age, and how languages are born, compete and die like species. Give a
    topic (Neanderthal, flint, mammoth, hyena, burial, language) for a passage from a section about it (the section
    titles autocomplete), or one that mentions it; ask again for another. On its own: any passage. It's Victorian
    science, so some of it has been overturned since; the passages were picked by hand, leaving out the book's asides
    about the world's peoples."""
    await ctx.send(embed=lyell_embed(topic))


OLD_BOOK = oldbooks.OldBook(SOURCE, "🦴", "lyell", random=lambda: lyell_embed(None),
                            find=lambda topic: DICTIONARY.look_up(topic), link=url,
                            names=lambda: DICTIONARY.names, own_command=False,
                            shelves=("nature",))


async def setup(bot: commands.Bot):
    bot.add_command(lyell)
