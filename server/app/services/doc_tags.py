"""Finds the lakes and organisations a passage (or a question) mentions, by name (docs/DOCUMENT_SEARCH.md, "Tags").

No language model and no network: a name list and a regular expression. That makes tagging free, instant and repeatable,
and it means a question can be tagged on the server without anything about it leaving the server.

Names are matched after the same clean-up on both sides (lower case, no punctuation, single spaces). A Latin name must be a
whole word ("Gol" does not match "Golden"); a Bangla name matches as the start of a word, because Bangla adds endings to
nouns ("গুলশানের" is "of Gulshan"). A name that two entities share ("Lake") is ignored rather than guessed.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

MIN_VARIANT_CHARS = 4  # "Gol" alone would match too much; "Ramna" and "রমনা" are long enough

# Words that name a kind of water body rather than one in particular. "Gulshan Lake" is also found as "Gulshan".
GENERIC_WORDS = frozenset(
    """lake pond canal river wetland jheel jhil talab khal park the of and
    লেক পুকুর খাল নদী তালাব ঝিল হ্রদ""".split()
)
_PART_SPLIT = re.compile(r"\s*(?:[-–—/]|\band\b|ও)\s*", re.IGNORECASE)
_BANGLA = re.compile("[ঀ-৿]")


def normalise(text: str) -> str:
    """Lower case, one script form, punctuation and hyphens as spaces, single spaces. "Gulshan-Baridhara Lake!" and
    "gulshan baridhara lake" are the same string. Letters, digits and the vowel signs of Bangla are kept."""
    out = []
    for ch in unicodedata.normalize("NFC", text).casefold():
        category = unicodedata.category(ch)
        if ch.isalnum() or category.startswith("M"):
            out.append(ch)
        elif category != "Cf":  # zero-width joiners sit inside Bangla words: drop them, do not split the word
            out.append(" ")
    return " ".join("".join(out).split())


def entity_key(name: str) -> str:
    """What makes two spellings one entity."""
    return normalise(name)


@dataclass(frozen=True)
class Entity:
    id: int
    kind: str
    name: str
    name_bn: str | None = None
    aliases: tuple[str, ...] = field(default_factory=tuple)


def _strip_generic(text: str) -> str:
    return " ".join(word for word in normalise(text).split() if word not in GENERIC_WORDS)


def variants(entity: Entity) -> set[str]:
    """Every normalised string that names this entity: its names, its aliases, and for a lake the parts of a compound
    name without the generic word ("Gulshan-Baridhara Lake" gives "gulshan" and "baridhara")."""
    found: set[str] = set()
    for name in (entity.name, entity.name_bn, *entity.aliases):
        if not name:
            continue
        full = normalise(name)
        if full:
            found.add(full)
        if entity.kind == "lake":
            for part in _PART_SPLIT.split(name):
                stripped = _strip_generic(part)
                if stripped:
                    found.add(stripped)
    return {v for v in found if len(v) >= MIN_VARIANT_CHARS}


class TagMatcher:
    """Matches a fixed list of entities against any number of texts."""

    def __init__(self, entities: list[Entity]):
        owners: dict[str, set[int]] = {}
        for entity in entities:
            for variant in variants(entity):
                owners.setdefault(variant, set()).add(entity.id)
        # A string that names two different entities is ambiguous: better to tag nothing than the wrong lake.
        self._owner = {variant: next(iter(ids)) for variant, ids in owners.items() if len(ids) == 1}
        self._latin = self._compile([v for v in self._owner if not _BANGLA.search(v)], whole_word=True)
        self._bangla = self._compile([v for v in self._owner if _BANGLA.search(v)], whole_word=False)

    @staticmethod
    def _compile(names: list[str], *, whole_word: bool) -> re.Pattern | None:
        if not names:
            return None
        alternatives = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        return re.compile(rf"(?<= )(?:{alternatives})" + (r"(?= )" if whole_word else ""))

    def match(self, text: str) -> dict[int, int]:
        """{entity id: how many times it is mentioned} for the entities named in `text`."""
        padded = f" {normalise(text)} "
        counts: Counter[int] = Counter()
        for pattern in (self._latin, self._bangla):
            if pattern is None:
                continue
            for found in pattern.finditer(padded):
                counts[self._owner[found.group(0)]] += 1
        return dict(counts)
