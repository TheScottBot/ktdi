"""Build !lyell's passages from Sir Charles Lyell's The Geological Evidences of the Antiquity of Man (1863), from
Project Gutenberg (the Everyman edition): python -m ktdi.tools.lyell_build

Lyell's book is how the Victorians found out that people are far older than they'd thought: flint axes beside
mammoth bones in the Somme gravels, the Neanderthal skull from a quarried cave near Düsseldorf, Brixham Cave, the
Aurignac burial, the Swiss lake-dwellings, and his chapter comparing how languages grow with how species do. It's
also a book of its time, with asides that rank the world's peoples, so whole sections won't do: the passages are
excerpts of a few sentences, picked by hand from each section, and listed word for word in
ktdi/lib/lyell_curation.json under the book's own heading for the section ("BRIXHAM CAVE, NEAR TORQUAY,
DEVONSHIRE."), with a readable title for each heading used. A chapter's opening, before its first heading, goes by
the chapter's heading. The build checks every excerpt is in its section exactly as listed (footnote marks aside), so
nothing is invented or "improved", and writes them to ktdi/lib/lyell.json. The book is public domain (Lyell died in
1875); it's downloaded each time (about 1 MB). The 1914 introduction and notes by R. H. Rastall are left out.

To add a passage, copy a few sentences from the book (without the footnote marks) into "keep", under its section's
heading, and give the heading a title in "titles" if it hasn't one.
"""

import json
import re

from ktdi.lib import links
from ktdi.tools import gutenberg

BOOK = 6335
CURATION = gutenberg.curation_file("lyell")
START = "\nCHAPTER 1. -- INTRODUCTORY."
STOP = "\nNOTES.\n"  # Rastall's 1914 notes, at the end
CHAPTER = re.compile(r"^CHAPTER (\d+)\. -- ")
# A heading: a line or two in capitals, on their own, between blank lines ("BRIXHAM CAVE, NEAR TORQUAY,
# DEVONSHIRE."). A chapter's heading is the same, after "CHAPTER 6. -- ".
CAPITALS = re.compile(r"[A-Z0-9][A-Z0-9 ,.'’;:()&\-]*")
FOOTNOTE_MARK = re.compile(r"(?<=\S)\*+")  # "most of the bones.*" (the footnote itself is an indented block)
NOTE_MARK = re.compile(r"[ \n]?\[\d+\]")  # " [43]": one of Rastall's 1914 notes, which are left out
NOT_HEADINGS = ("TABLE", "COLUMN")  # A table's own lines, in capitals: neither headings nor the book's paragraphs


def heading(block: str) -> str | None:
    """The heading a block is, as the book has it on one line ("CHAPTER 5. -- " taken off), or None."""
    lines = block.split("\n")
    if len(lines) > 3 or lines[0].startswith(NOT_HEADINGS) or any(line.startswith(" ") or not CAPITALS.fullmatch(line.strip()) for line in lines):
        return None
    text = CHAPTER.sub("", " ".join(line.strip() for line in lines))
    return text if len(text) > 6 and any(c.isalpha() for c in text) else None


def tidy(text: str) -> str:
    """Footnote marks out, one line, one space between words."""
    return " ".join(FOOTNOTE_MARK.sub("", text).split())


def sections(book: str) -> list[dict]:
    """The book's sections, in order: {"heading": "BRIXHAM CAVE, NEAR TORQUAY, DEVONSHIRE.", "chapter": 6,
    "text": "...", "marked": "..."}. Only the book's own paragraphs are kept: its indented blocks (each chapter's
    summary, footnotes, figure captions and most of a table) and illustrations are left out. "text" has the footnote marks
    taken out; "marked" keeps them, as the book's web page has them."""
    book = book.replace("\r\n", "\n")
    body = NOTE_MARK.sub("", book[book.index(START) + 1:book.index(STOP, book.index(START))])
    found, chapter, current = [], 0, None
    for block in re.split(r"\n\s*\n", body):
        block = block.strip("\n")
        if not block.strip():
            continue
        title = heading(block)
        if title:
            number = CHAPTER.match(block)
            chapter = int(number.group(1)) if number else chapter
            current = {"heading": title, "chapter": chapter, "paragraphs": []}
            found.append(current)
        elif current and not block.startswith((" ", "[Illustration", *NOT_HEADINGS)):
            current["paragraphs"].append(" ".join(block.split()))
    return [{"heading": s["heading"], "chapter": s["chapter"],
             "text": "\n\n".join(tidy(p) for p in s["paragraphs"]), "marked": "\n\n".join(s["paragraphs"])}
            for s in found if s["paragraphs"]]


def anchor(excerpt: str, marked: str) -> str:
    """The words for a link to find the excerpt by on the book's web page, where the footnote marks are still in the
    text: the excerpt's first run of plain words with no footnote mark among them."""
    words = [re.escape(word) for word in excerpt.split()]
    found = re.search(r"\**\s+".join(words) + r"\**", marked)
    return links.fragment_text(found.group(0) if found else excerpt)


def build(book: str, curation: dict) -> dict:
    """The passages on the allowlist, each with its section's title and chapter, checked against the book word for
    word."""
    parts = {}
    for section in sections(book):
        parts.setdefault(section["heading"], section)  # A heading used twice: the first
    passages, missing = [], []
    for heading_, excerpts in curation["keep"].items():
        part, title = parts.get(heading_), curation["titles"].get(heading_)
        for excerpt in excerpts:
            excerpt = " ".join(excerpt.split())
            if part and title and excerpt in part["text"].replace("\n\n", " "):
                passages.append({"title": title, "chapter": part["chapter"], "text": excerpt,
                                 "anchor": anchor(excerpt, part["marked"].replace("\n\n", " "))})
            else:
                missing.append(f"{heading_}{'' if title else ' (no title)'}: {excerpt[:60]}")
    return {"passages": passages, "missing": missing}


def main() -> None:
    book = gutenberg.download(BOOK)
    curation = json.loads(CURATION.read_text(encoding="utf-8"))
    data = build(book, curation)
    missing = data.pop("missing")
    (gutenberg.LIB / "lyell.json").write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(data['passages'])} passages from {len(curation['keep'])} sections.")
    if missing:  # Not in the book as written: a typo in the curation, or the book's been re-transcribed
        raise SystemExit("Not found in the book:\n  " + "\n  ".join(missing))


if __name__ == "__main__":
    main()
