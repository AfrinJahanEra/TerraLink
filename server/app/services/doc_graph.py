"""Cleans the links Gemini reads from passages and ties their names to entities (docs/DOCUMENT_SEARCH.md, "Graph").

Gemini's list is untrusted input. Here it is checked (a link must cite a passage it was shown, names must be real names, not
sentences or pronouns), and every name is resolved to an entity without another model call: the same spelling is one entity,
and a name that is a known lake or organisation becomes that entity. Names that mean the same thing but are spelled
differently ("Department of Environment" and "DoE") stay two entities unless one is an alias, which is the known limit of
doing this without a model; it is listed in the docs.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.integrations.gemini_graph import RawRelation
from app.services.doc_tags import Entity, TagMatcher, entity_key

MAX_PER_PASSAGE = 8
MAX_NAME_WORDS = 8
MAX_NAME_CHARS = 120
MAX_PREDICATE_WORDS = 8
MAX_PREDICATE_CHARS = 80
MAX_WORDS_FOR_NAME_MATCH = 4  # "Gulshan Lake" can be the lake; a whole clause that happens to contain its name cannot

# Things that are not names. Gemini sometimes lists "it" or "the authority" for a subject it could not resolve.
NOT_NAMES = frozenset(
    {
        "it", "they", "them", "he", "she", "we", "this", "that", "these", "those", "which", "who", "there", "here",
        "such", "the authority", "the government", "the committee", "the person", "the owner", "any person",
        "every person", "someone", "anyone",
    }
)  # fmt: skip

Ref = int | tuple[str, str]  # the id of an entity that exists, or (kind, key) of one to create


@dataclass(frozen=True)
class Link:
    chunk_id: int
    subject: str
    subject_kind: str
    predicate: str
    object: str
    object_kind: str


@dataclass(frozen=True)
class ResolvedLink:
    chunk_id: int
    subject: Ref
    predicate: str
    object: Ref


def _tidy(text: str) -> str:
    return " ".join(text.split()).strip(" .,;:\"'“”‘’()[]")


def _name_ok(name: str) -> bool:
    key = entity_key(name)
    return (
        2 <= len(key)
        and len(name) <= MAX_NAME_CHARS
        and len(key.split()) <= MAX_NAME_WORDS
        and key not in NOT_NAMES
        and not key.isdigit()
    )


def clean_links(raw: Sequence[RawRelation], labels: Mapping[str, int]) -> list[Link]:
    """The links that are usable: they cite a passage Gemini was shown (`labels` maps p1.. to chunk ids), have real names
    and a short verb phrase, are not about one thing twice, and are at most MAX_PER_PASSAGE per passage."""
    kept: list[Link] = []
    seen: set[tuple[int, str, str, str]] = set()
    per_passage: dict[int, int] = {}
    for item in raw:
        chunk_id = labels.get(item.passage.strip().lower())
        subject, obj, predicate = _tidy(item.subject), _tidy(item.object), _tidy(item.predicate)
        if chunk_id is None or per_passage.get(chunk_id, 0) >= MAX_PER_PASSAGE:
            continue
        if not (_name_ok(subject) and _name_ok(obj)) or entity_key(subject) == entity_key(obj):
            continue
        if not 2 <= len(predicate) <= MAX_PREDICATE_CHARS or len(predicate.split()) > MAX_PREDICATE_WORDS:
            continue
        signature = (chunk_id, entity_key(subject), predicate.casefold(), entity_key(obj))
        if signature in seen:
            continue
        seen.add(signature)
        per_passage[chunk_id] = per_passage.get(chunk_id, 0) + 1
        kept.append(Link(chunk_id, subject, item.subject_kind, predicate, obj, item.object_kind))
    return kept


class EntityIndex:
    """Looks a name up among the entities that exist."""

    def __init__(self, entities: Sequence[Entity]):
        self._entities = {e.id: e for e in entities}
        self._by_kind_key = {(e.kind, entity_key(e.name)): e.id for e in entities}
        by_key: dict[str, set[int]] = {}
        for e in entities:
            by_key.setdefault(entity_key(e.name), set()).add(e.id)
        self._by_key = by_key
        self._matcher = TagMatcher(list(entities))

    def find(self, name: str, kind: str) -> int | None:
        key = entity_key(name)
        if (kind, key) in self._by_kind_key:
            return self._by_kind_key[(kind, key)]
        same_name = self._by_key.get(key, set())
        if len(same_name) == 1:  # the same name under another kind: Gemini's kind label is a guess, the name is not
            return next(iter(same_name))
        if len(key.split()) <= MAX_WORDS_FOR_NAME_MATCH:
            matched = [i for i in self._matcher.match(name) if self._entities[i].kind == kind]
            if len(matched) == 1:
                return matched[0]
        return None


def resolve_links(links: Sequence[Link], index: EntityIndex) -> tuple[list[ResolvedLink], dict[tuple[str, str], str]]:
    """Ties every name to an entity. Returns the links, and the entities to create: {(kind, key): name}."""
    to_create: dict[tuple[str, str], str] = {}

    def ref(name: str, kind: str) -> Ref:
        found = index.find(name, kind)
        if found is not None:
            return found
        key = entity_key(name)
        to_create.setdefault((kind, key), name)
        return (kind, key)

    resolved: list[ResolvedLink] = []
    seen: set[tuple[int, Ref, str, Ref]] = set()
    for link in links:
        subject, obj = ref(link.subject, link.subject_kind), ref(link.object, link.object_kind)
        signature = (link.chunk_id, subject, link.predicate.casefold(), obj)
        if subject == obj or signature in seen:
            continue
        seen.add(signature)
        resolved.append(ResolvedLink(link.chunk_id, subject, link.predicate, obj))
    return resolved, to_create
