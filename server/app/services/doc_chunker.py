"""Cuts the text of a PDF into passages for document search (docs/DOCUMENT_SEARCH.md). Pure: no database, no network.

A passage is about 450 tokens, so one passage holds a complete thought (a clause of a law, a paragraph of a guide) and a
search hit is short enough to read. Every passage remembers the pages it came from, because the assistant cites them.
Passages overlap by a few sentences, so an answer that sits on the border of two passages is whole in at least one.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

TARGET_TOKENS = 450
OVERLAP_TOKENS = 60
# A last passage smaller than this is folded into the one before it.
MIN_TOKENS = 40

# The sentence ends of English and Bangla (the danda, "।").
_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")
# Bangla digits, so a page number written in Bangla is found as well.
_DIGITS = "0-9০-৯"
_PAGE_NUMBER = re.compile(rf"^(page|পৃষ্ঠা)?\s*[{_DIGITS}]+(\s*(of|/)\s*[{_DIGITS}]+)?$", re.IGNORECASE)
# "1.", "2.3", "Chapter 4", "Section 5", "Article 6", and the Bangla "অধ্যায়" (chapter) and "ধারা" (section).
_NUMBERED = re.compile(
    rf"^([{_DIGITS}]+(\.[{_DIGITS}]+)*\.?|[IVX]+\.|chapter|section|article|part|অধ্যায়|ধারা)\b", re.IGNORECASE
)


@dataclass(frozen=True)
class Page:
    number: int  # 1 is the first page of the PDF
    text: str


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    page_start: int
    page_end: int
    heading: str | None
    body: str
    tokens: int


@dataclass(frozen=True)
class _Unit:
    page: int
    text: str
    heading: str | None  # the heading in force at this point of the document


def estimate_tokens(text: str) -> int:
    """A rough size, only used to cut passages. The larger of two guesses: four characters, or 1.3 tokens per word."""
    return max(1, round(max(len(text) / 4, len(text.split()) * 1.3)))


def clean_text(raw: str) -> str:
    """Normalises what the PDF reader returns: one Unicode form, no soft hyphens, no hyphen at a line break."""
    text = unicodedata.normalize("NFC", raw).replace("\x00", "").replace("­", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(
        r"(?<=[a-z])-\n(?=[a-z])", "", text
    )  # "wa-\nter" -> "water" (a real hyphen keeps its capital: "Dhaka-\nBangla")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    return re.sub(r" *\n *", "\n", text)


def _normal_form(line: str) -> str:
    """A line with its digits blanked, so "Page 3" and "Page 4" count as the same header."""
    return re.sub(rf"[{_DIGITS}]+", "#", line.strip().lower())


def _edge_positions(lines: list[str], count: int = 2) -> list[int]:
    """Positions of the first and last `count` non-empty lines: where headers, footers and page numbers sit."""
    filled = [i for i, line in enumerate(lines) if line.strip()]
    return sorted(set(filled[:count] + filled[-count:]))


def strip_page_furniture(pages: list[Page]) -> list[Page]:
    """Removes page numbers and the header or footer that repeats on most pages ("Water Act 2013  |  Page 7").

    Without this every passage would start with the same running title, and a search for it would match everything.
    Documents of fewer than four pages are left alone: there is nothing to compare against."""
    split = [page.text.split("\n") for page in pages]
    seen: Counter[str] = Counter()
    if len(pages) >= 4:
        for lines in split:
            seen.update({_normal_form(lines[i]) for i in _edge_positions(lines) if len(lines[i].strip()) <= 100})
    repeated = {form for form, count in seen.items() if form and count >= max(3, len(pages) // 2)}

    cleaned = []
    for page, lines in zip(pages, split, strict=True):
        drop = {
            i
            for i in _edge_positions(lines)
            if _PAGE_NUMBER.match(lines[i].strip()) or _normal_form(lines[i]) in repeated
        }
        kept = "\n".join(line for i, line in enumerate(lines) if i not in drop)
        cleaned.append(Page(page.number, kept))
    return cleaned


def _is_heading(line: str, previous: str) -> bool:
    """A short line with no closing punctuation that is numbered or in capitals, after a finished sentence.
    Strict on purpose: a missed heading costs nothing, a body line taken for a heading would mislabel a passage."""
    text = line.strip()
    if not text or len(text) > 80 or len(text.split()) > 10 or not any(ch.isalpha() for ch in text):
        return False
    if text[-1] in ".,;:।":
        return False
    after_sentence = not previous.strip() or previous.strip()[-1] in ".!?।"
    shouting = text.isupper() and text.isascii()
    return after_sentence and (bool(_NUMBERED.match(text)) or shouting)


def _split_long(text: str) -> list[str]:
    """Cuts a paragraph that is longer than a passage at sentence ends, and a single endless sentence at word breaks."""
    if estimate_tokens(text) <= TARGET_TOKENS:
        return [text]
    pieces: list[str] = []
    current: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        if estimate_tokens(sentence) > TARGET_TOKENS:  # no full stop for pages: cut at words
            words = sentence.split()
            step = max(1, int(TARGET_TOKENS / 1.4))
            parts = [" ".join(words[i : i + step]) for i in range(0, len(words), step)]
        else:
            parts = [sentence]
        for part in parts:
            if current and estimate_tokens(" ".join([*current, part])) > TARGET_TOKENS:
                pieces.append(" ".join(current))
                current = []
            current.append(part)
    if current:
        pieces.append(" ".join(current))
    return pieces


def _flush(units: list[_Unit], buffer: list[str], page: int, heading: str | None) -> None:
    """Turns the lines gathered so far into one unit (or several, if the paragraph is longer than a passage)."""
    text = " ".join(buffer).strip()
    buffer.clear()
    if text:
        units.extend(_Unit(page, piece, heading) for piece in _split_long(text))


def _units(pages: list[Page]) -> list[_Unit]:
    units: list[_Unit] = []
    heading: str | None = None
    for page in pages:
        paragraph: list[str] = []
        previous = ""
        for line in page.text.split("\n"):
            if not line.strip():
                _flush(units, paragraph, page.number, heading)
            elif _is_heading(line, previous):
                _flush(units, paragraph, page.number, heading)
                heading = line.strip()
                units.append(_Unit(page.number, heading, heading))
            else:
                paragraph.append(line.strip())
            previous = line
        _flush(units, paragraph, page.number, heading)
    return units


def _overlap(group: list[_Unit], budget: int) -> tuple[list[_Unit], int]:
    """The last sentences of a finished passage, up to `budget` tokens, to start the next passage with. Whole units
    while they fit; then, from the first unit that does not, its own last sentences (a paragraph is often longer than
    the budget, and without this almost no passage would overlap)."""
    tail: list[_Unit] = []
    carried = 0
    for unit in reversed(group):
        tokens = estimate_tokens(unit.text)
        if carried + tokens <= budget:
            tail.insert(0, unit)
            carried += tokens
            continue
        sentences: list[str] = []
        for sentence in reversed(_SENTENCE_END.split(unit.text)):
            cost = estimate_tokens(sentence)
            if carried + cost > budget:
                break
            sentences.insert(0, sentence)
            carried += cost
        if sentences:
            tail.insert(0, _Unit(unit.page, " ".join(sentences), unit.heading))
        break
    return tail, carried


def chunk_pages(pages: list[Page]) -> list[Chunk]:
    """The passages of a document, in order. Page text should go through clean_text and strip_page_furniture first."""
    # Each group is (its units, how many of them only repeat the end of the passage before).
    groups: list[tuple[list[_Unit], int]] = []
    current: list[_Unit] = []
    repeated = 0
    size = 0
    for unit in _units(pages):
        tokens = estimate_tokens(unit.text)
        if current and size + tokens > TARGET_TOKENS:
            groups.append((current, repeated))
            current, size = _overlap(current, OVERLAP_TOKENS)  # the end of this passage opens the next one
            repeated = len(current)
        current.append(unit)
        size += tokens
    if current:
        groups.append((current, repeated))

    if len(groups) >= 2:  # a stub at the end (apart from what it repeats) joins the passage before it
        last, repeated = groups[-1]
        fresh = last[repeated:]
        if sum(estimate_tokens(unit.text) for unit in fresh) < MIN_TOKENS:
            groups.pop()
            groups[-1][0].extend(fresh)
    return [_to_chunk(ordinal, units) for ordinal, (units, _) in enumerate(groups)]


def _to_chunk(ordinal: int, group: list[_Unit]) -> Chunk:
    body = "\n\n".join(unit.text for unit in group)
    return Chunk(
        ordinal=ordinal,
        page_start=min(unit.page for unit in group),
        page_end=max(unit.page for unit in group),
        heading=group[0].heading,
        body=body,
        tokens=estimate_tokens(body),
    )
