"""!lyell: Lyell's The Geological Evidences of the Antiquity of Man (ktdi.features.lyell, ktdi.tools.lyell_build)."""

import json

import pytest

from ktdi.features import lore, lyell
from ktdi.tools import lyell_build as build
from tests.fakes import Ctx, User, run

SCOTT = User(1, "scott")

BOOK = """Title page, and Rastall's introduction.

CHAPTER 1. -- INTRODUCTORY.

     Some indented summary.

The geologist has to read the oldest records. [1]

CHAPTER 6. -- PLEISTOCENE ALLUVIUM AND CAVE DEPOSITS WITH FLINT
IMPLEMENTS.

     Brixham Cave.

BRIXHAM CAVE, NEAR TORQUAY,
DEVONSHIRE.

The cave was sealed by a floor of stalagmite.* Below it lay
flint knives and the bones of the cave bear.

     (* A footnote, left out.)

[Illustration: Figure 4]

  (FIGURE 4. A caption, left out.)

TABLE 6/1.

COLUMN 1: NOT A HEADING.

No human bones were found in it.



NOTES.

[Footnote 1: Rastall's note, left out.]

*** END OF THE PROJECT GUTENBERG EBOOK
"""

TITLES = {"INTRODUCTORY.": "Introductory", "BRIXHAM CAVE, NEAR TORQUAY, DEVONSHIRE.": "Brixham Cave, near Torquay"}
KEEP = {
    "INTRODUCTORY.": ["The geologist has to read the oldest records."],
    "BRIXHAM CAVE, NEAR TORQUAY, DEVONSHIRE.": ["Below it lay\nflint knives and the bones of the cave bear."],  # Wrapped
}


@pytest.fixture(autouse=True)
def passages(monkeypatch):
    data = build.build(BOOK, {"titles": TITLES, "keep": KEEP})
    monkeypatch.setattr(lyell, "DICTIONARY", lyell.dictionary(data["passages"]))
    monkeypatch.setattr(lyell.oldbooks.random, "choice", lambda options: options[0])


# --- Reading the book ---
def test_the_book_is_split_into_its_sections():
    parts = build.sections(BOOK)
    # The chapter's own heading has nothing before its first section, so it isn't one; a heading over two lines is one
    assert [(p["heading"], p["chapter"]) for p in parts] == [
        ("INTRODUCTORY.", 1), ("BRIXHAM CAVE, NEAR TORQUAY, DEVONSHIRE.", 6)]
    assert parts[0]["text"] == "The geologist has to read the oldest records."  # Rastall's note mark out
    # Footnote marks out; footnotes, captions, illustrations and a table's lines too (a table isn't a heading)
    assert parts[1]["text"] == ("The cave was sealed by a floor of stalagmite. Below it lay flint knives and the bones "
                                "of the cave bear.\n\nNo human bones were found in it.")
    assert parts[1]["marked"].startswith("The cave was sealed by a floor of stalagmite.* Below")


def test_excerpts_must_be_in_their_section_word_for_word():
    data = build.build(BOOK, {"titles": TITLES, "keep": {
        **KEEP, "BRIXHAM CAVE, NEAR TORQUAY, DEVONSHIRE.": [
            "flint knives and the bones of the cave bear. No human bones were found in it.",  # Over two paragraphs
            "The geologist has to read the oldest records.",  # In the book, but another section
            "Flint knives were found."]}})
    assert [(p["title"], p["chapter"], p["text"]) for p in data["passages"]] == [
        ("Introductory", 1, "The geologist has to read the oldest records."),
        ("Brixham Cave, near Torquay", 6,
         "flint knives and the bones of the cave bear. No human bones were found in it.")]
    assert data["missing"] == ["BRIXHAM CAVE, NEAR TORQUAY, DEVONSHIRE.: The geologist has to read the oldest records.",
                               "BRIXHAM CAVE, NEAR TORQUAY, DEVONSHIRE.: Flint knives were found."]


def test_a_heading_needs_a_title():
    data = build.build(BOOK, {"titles": {}, "keep": {"INTRODUCTORY.": KEEP["INTRODUCTORY."]}})
    assert data["passages"] == [] and data["missing"] == [
        "INTRODUCTORY. (no title): The geologist has to read the oldest records."]


def test_link_anchors_avoid_footnote_marks():
    marked = "The cave was sealed by a floor of stalagmite.* Below it lay flint knives and the bones."
    assert build.anchor("The cave was sealed by a floor of stalagmite. Below it lay flint knives", marked) == \
        "The cave was sealed by a floor of"  # The words before the mark, which a link can't span


def test_the_real_passages_are_on_the_allowlist():
    curation = json.loads(build.CURATION.read_text(encoding="utf-8"))
    real = json.loads(lyell.DATA.read_text(encoding="utf-8"))["passages"]
    assert len(real) == sum(len(excerpts) for excerpts in curation["keep"].values()) and len(real) >= 60
    kept = {" ".join(e.split()) for excerpts in curation["keep"].values() for e in excerpts}
    assert all(passage["text"] in kept for passage in real)
    assert {passage["title"] for passage in real} <= set(curation["titles"].values())


# --- The command ---
def test_a_topic():
    embed = lyell.lyell_embed("brixham")
    assert embed.title == "🦴 Brixham Cave, near Torquay"
    assert embed.description == "Below it lay flint knives and the bones of the cave bear."
    assert embed.footer.text == f"{lyell.SOURCE}, chapter 6."
    assert embed.url.startswith("https://www.gutenberg.org/cache/epub/6335/pg6335-images.html#:~:text=Below%20it")


def test_a_word_in_a_passage():
    assert lyell.lyell_embed("geologist").title == "🦴 Introductory"


def test_random_and_nothing():
    assert lyell.lyell_embed(None).title == "🦴 Introductory"
    assert "Nothing from Lyell on that here" in lyell.lyell_embed("zzqx").description


def test_command_and_autocomplete():  # Autocompleted on its shelf
    ctx = Ctx(SCOTT)
    run(lyell.lyell.callback(ctx, topic="cave bear"))
    assert ctx.last.embed.title == "🦴 Brixham Cave, near Torquay"
    choices = lore.suggestions("nature", "lyell", "brix", [lyell.OLD_BOOK])
    assert [c.value for c in choices] == ["Brixham Cave, near Torquay"]
    assert lyell.lyell.aliases == ["antiquityofman", "cavemen"]
