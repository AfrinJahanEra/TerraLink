"""Database access for the document library and its passages (docs/DOCUMENT_SEARCH.md)."""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from app.schemas.documents import DocumentOut
from app.services.doc_tags import Entity, entity_key

COLUMNS = """id, title, publisher, source_url, licence, language, file_name, page_count, status, error, chunk_count,
             (select count(*) from doc_relations r join document_chunks c on c.id = r.chunk_id
               where c.document_id = documents.id)::int as relation_count,
             graph_extracted_at is not null as graph_ready, added_at, ready_at"""

# Words that match nearly every passage and so say nothing about the question (English, and a few Bangla ones).
STOPWORDS = frozenset(
    """a an the of in on at to for and or is are was were be been what which who whom how does do did say says said
    about with from by as it its this that these those can may must shall any all there their under into
    এই এর কি কী কোন ও এবং যে থেকে জন্য সম্পর্কে কি""".split()
)
MAX_QUERY_TERMS = 12


@dataclass(frozen=True)
class Hit:
    """A passage a search found, with how close its meaning is to the question (1 is identical)."""

    chunk_id: int
    document_id: UUID
    title: str
    publisher: str | None
    page_start: int
    page_end: int
    heading: str | None
    body: str
    similarity: float


def vector_literal(vector: list[float]) -> str:
    """pgvector's text form. It goes in as text and is cast in SQL, so no extra database driver codec is needed."""
    return "[" + ",".join(f"{x:.7g}" for x in vector) + "]"


def keyword_query(text: str) -> str:
    """The words of a question as a to_tsquery OR-list: 'flood | lake | permit'.

    OR, not AND: a natural-language question never has all its words in one passage, and ranking puts the passages with
    the most matching words first. Only letters, marks (the vowel signs of Bangla) and digits survive, so nothing the
    user types can become query syntax. Empty when no real word is left."""
    terms: list[str] = []
    for word in text.lower().split():
        cleaned = "".join(ch for ch in word if ch.isalnum() or unicodedata.category(ch).startswith("M"))
        if len(cleaned) >= 2 and cleaned not in STOPWORDS and cleaned not in terms:
            terms.append(cleaned)
    return " | ".join(terms[:MAX_QUERY_TERMS])


class DocumentsRepository:
    def __init__(self, db):
        self.db = db

    async def insert(
        self,
        document_id: UUID,
        *,
        title: str,
        publisher: str | None,
        source_url: str | None,
        licence: str | None,
        language: str,
        file_name: str,
        bucket: str,
        path: str,
        sha256: str,
        size_bytes: int,
        added_by: UUID | None,
    ) -> None:
        await self.db.execute(
            """insert into documents (id, title, publisher, source_url, licence, language, file_name, bucket, path,
                                      sha256, size_bytes, added_by)
               values ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)""",
            document_id, title, publisher, source_url, licence, language, file_name, bucket, path, sha256,
            size_bytes, added_by,
        )  # fmt: skip

    async def by_hash(self, sha256: str) -> UUID | None:
        return await self.db.fetchval("select id from documents where sha256 = $1", sha256)

    async def get(self, document_id: UUID) -> DocumentOut | None:
        row = await self.db.fetchrow(f"select {COLUMNS} from documents where id = $1", document_id)
        return DocumentOut(**row) if row else None

    async def listing(self, *, only_ready: bool) -> list[DocumentOut]:
        rows = await self.db.fetch(
            f"select {COLUMNS} from documents where ($1 = false or status = 'ready') order by added_at desc", only_ready
        )
        return [DocumentOut(**row) for row in rows]

    async def location(self, document_id: UUID) -> tuple[str, str, str, str] | None:
        """(bucket, path, file name, status) of the stored PDF."""
        row = await self.db.fetchrow("select bucket, path, file_name, status from documents where id = $1", document_id)
        return (row["bucket"], row["path"], row["file_name"], row["status"]) if row else None

    async def source(self, document_id: UUID) -> dict | None:
        row = await self.db.fetchrow(
            "select bucket, path, language, title, status from documents where id = $1", document_id
        )
        return dict(row) if row else None

    async def mark_processing(self, document_id: UUID) -> None:
        await self.db.execute(
            "update documents set status = 'processing', error = null, ready_at = null where id = $1", document_id
        )

    async def mark_failed(self, document_id: UUID, error: str) -> None:
        await self.db.execute(
            "update documents set status = 'failed', error = $2, ready_at = null where id = $1",
            document_id,
            error[:500],
        )

    async def mark_queued(self, document_id: UUID) -> bool:
        """Back in the queue after a failure. False when the document is not failed (nothing to retry)."""
        tag = await self.db.execute(
            "update documents set status = 'queued', error = null where id = $1 and status = 'failed'", document_id
        )
        return tag.endswith(" 1")

    async def replace_chunks(
        self,
        document_id: UUID,
        rows: list[tuple[int, int, int, str | None, str, int, list[float]]],
        *,
        model: str,
        page_count: int,
        tags: Sequence[tuple[int, int, int]] = (),
    ) -> None:
        """Swaps in the passages of a document (and their tags, as (ordinal, entity id, mentions)) and marks it ready,
        together. Run inside a transaction: a job that is repeated (after a crash, or a retry) leaves exactly one set of
        passages, never half of two."""
        await self.db.execute("delete from document_chunks where document_id = $1", document_id)
        await self.db.executemany(
            """insert into document_chunks (document_id, ordinal, page_start, page_end, heading, body, token_estimate,
                                            embedding)
               values ($1, $2, $3, $4, $5, $6, $7, $8::text::vector)""",
            [(document_id, o, ps, pe, heading, body, tokens, vector_literal(v)) for o, ps, pe, heading, body, tokens, v in rows],
        )  # fmt: skip
        await self.replace_tags(document_id, tags)
        await self.db.execute(
            """update documents set status = 'ready', error = null, chunk_count = $2, page_count = $3,
                      embedding_model = $4, ready_at = now() where id = $1""",
            document_id, len(rows), page_count, model,
        )  # fmt: skip

    # --- tags ------------------------------------------------------------------------------------------------------

    async def sync_site_entities(self) -> None:
        """Makes sure every lake, and every authority that runs one, is an entity. Names come from `sites`, so a lake
        added to TerraLink is taggable the next time a document is read (or the library is re-tagged)."""
        sites = await self.db.fetch("select id, name, name_bn, authority from sites")
        lakes = [(site["name"], site["name_bn"], entity_key(site["name"]), site["id"]) for site in sites]
        await self.db.executemany(
            """insert into doc_entities (kind, name, name_bn, key, site_id, source) values ('lake', $1, $2, $3, $4, 'site')
               on conflict (kind, key) do update set name = excluded.name, name_bn = excluded.name_bn,
                                                     site_id = excluded.site_id""",
            [lake for lake in lakes if len(lake[2]) >= 2],
        )
        authorities = {a.strip() for site in sites for a in site["authority"] if a and len(a.strip()) >= 2}
        await self.db.executemany(
            """insert into doc_entities (kind, name, key, source) values ('organisation', $1, $2, 'site')
               on conflict (kind, key) do nothing""",
            [(a, entity_key(a)) for a in sorted(authorities) if len(entity_key(a)) >= 2],
        )

    async def entities(self) -> list[Entity]:
        rows = await self.db.fetch("select id, kind, name, name_bn, aliases from doc_entities order by id")
        return [Entity(r["id"], r["kind"], r["name"], r["name_bn"], tuple(r["aliases"])) for r in rows]

    async def replace_tags(self, document_id: UUID, tags: Sequence[tuple[int, int, int]]) -> None:
        """Swaps in the tags of a document's passages: (passage ordinal, entity id, mentions)."""
        await self.db.execute(
            "delete from document_chunk_tags where chunk_id in (select id from document_chunks where document_id = $1)",
            document_id,
        )
        await self.db.executemany(
            """insert into document_chunk_tags (chunk_id, entity_id, mentions)
               select c.id, $3, $4 from document_chunks c where c.document_id = $1 and c.ordinal = $2""",
            [(document_id, ordinal, entity_id, mentions) for ordinal, entity_id, mentions in tags],
        )

    async def chunk_texts(self, document_id: UUID) -> list[tuple[int, str]]:
        """(ordinal, heading and body) of every passage of a document, to tag them again without reading the PDF."""
        rows = await self.db.fetch(
            "select ordinal, coalesce(heading, '') || ' ' || body as text from document_chunks where document_id = $1 order by ordinal",
            document_id,
        )
        return [(r["ordinal"], r["text"]) for r in rows]

    async def ready_document_ids(self) -> list[UUID]:
        return [
            r["id"] for r in await self.db.fetch("select id from documents where status = 'ready' order by added_at")
        ]

    # --- graph -----------------------------------------------------------------------------------------------------

    async def graph_chunks(self, document_id: UUID) -> list[tuple[int, str]]:
        """(passage id, heading and body) of every passage of a document, for reading its links."""
        rows = await self.db.fetch(
            "select id, coalesce(heading, '') || ' ' || body as text from document_chunks where document_id = $1 order by ordinal",
            document_id,
        )
        return [(r["id"], r["text"]) for r in rows]

    async def upsert_extracted_entity(self, kind: str, name: str, key: str) -> int:
        return await self.db.fetchval(
            """insert into doc_entities (kind, name, key, source) values ($1, $2, $3, 'extracted')
               on conflict (kind, key) do update set name = doc_entities.name returning id""",
            kind, name[:120], key,
        )  # fmt: skip

    async def replace_relations(self, document_id: UUID, rows: Sequence[tuple[int, str, int, int]]) -> None:
        """Swaps in the links of a document, as (subject id, predicate, object id, passage id), and notes when."""
        await self.db.execute(
            "delete from doc_relations where chunk_id in (select id from document_chunks where document_id = $1)",
            document_id,
        )
        await self.db.executemany(
            """insert into doc_relations (subject_id, predicate, object_id, chunk_id) values ($1, $2, $3, $4)
               on conflict do nothing""",
            list(rows),
        )
        await self.db.execute("update documents set graph_extracted_at = now() where id = $1", document_id)

    async def documents_without_graph(self) -> list[UUID]:
        rows = await self.db.fetch(
            "select id from documents where status = 'ready' and graph_extracted_at is null order by added_at"
        )
        return [r["id"] for r in rows]

    async def graph_expand(
        self, seed_chunk_ids: Sequence[int], embedding: list[float], *, hops: int, limit: int, hub_degree: int = 40
    ) -> list[Hit]:
        """Passages linked to the ones a search found, through the things they name.

        Starting from the entities of the found passages (what their links connect, and what they are tagged with), it
        walks the links up to `hops` steps in either direction and returns the passages that state a link it touched,
        nearest first, then the ones reached by most links. Entities with more than `hub_degree` links are not used: "Dhaka"
        or "the Government" would connect everything to everything. The found passages themselves are left out. The
        similarity is returned for display only: a linked passage is not required to resemble the question."""
        if not seed_chunk_ids or limit <= 0:
            return []
        rows = await self.db.fetch(
            """
            with recursive
            degree as (
              select entity_id, count(*) as n
              from (select subject_id as entity_id from doc_relations union all select object_id from doc_relations) ends
              group by entity_id
            ),
            usable as (select entity_id from degree where n <= $4),
            seed_entities as (
              select entity_id from (
                select subject_id as entity_id from doc_relations where chunk_id = any($1)
                union select object_id from doc_relations where chunk_id = any($1)
                union select entity_id from document_chunk_tags where chunk_id = any($1)
              ) s where entity_id in (select entity_id from usable)
            ),
            walk(entity_id, depth) as (
              select entity_id, 0 from seed_entities
              union
              select case when r.subject_id = w.entity_id then r.object_id else r.subject_id end, w.depth + 1
              from walk w
              join doc_relations r on r.subject_id = w.entity_id or r.object_id = w.entity_id
              where w.depth < $3
                and (case when r.subject_id = w.entity_id then r.object_id else r.subject_id end)
                    in (select entity_id from usable)
            ),
            reached as (select entity_id, min(depth) as depth from walk group by entity_id),
            candidates as (
              select r.chunk_id, min(reached.depth) as depth, count(*) as links
              from doc_relations r
              join reached on reached.entity_id = r.subject_id or reached.entity_id = r.object_id
              where reached.depth < $3 and r.chunk_id <> all($1)
              group by r.chunk_id
            )
            select c.id as chunk_id, c.document_id, d.title, d.publisher, c.page_start, c.page_end, c.heading, c.body,
                   1 - (c.embedding <=> $2::text::vector) as similarity
            from candidates k
            join document_chunks c on c.id = k.chunk_id
            join documents d on d.id = c.document_id
            order by k.depth, k.links desc, c.id
            limit $5
            """,
            list(seed_chunk_ids), vector_literal(embedding), hops, hub_degree, limit,
        )  # fmt: skip
        return [Hit(**row) for row in rows]

    async def delete(self, document_id: UUID) -> tuple[str, str] | None:
        row = await self.db.fetchrow("delete from documents where id = $1 returning bucket, path", document_id)
        return (row["bucket"], row["path"]) if row else None

    async def search(
        self,
        embedding: list[float],
        question: str,
        *,
        pool: int = 30,
        limit: int = 8,
        entity_ids: Sequence[int] = (),
    ) -> list[Hit]:
        """The passages that best match a question, by meaning and by word, merged by reciprocal rank fusion.

        Each method ranks its `pool` best passages. A passage's score is the sum of 1 / (60 + rank) over the rankings
        it appears in, so one that both methods like beats one that only a single method likes, and neither method's
        raw scores (which are on different scales) have to be compared. The similarity is returned separately because
        the caller needs an honest "how close is this" to decide whether the documents answer the question at all.
        A third ranking counts too: the passages tagged with the lakes or organisations the question names (`entity_ids`),
        most mentions first. It boosts and never filters: a general passage that fits the question still ranks, and a
        tagged passage the question does not resemble is still dropped by the caller's similarity check.
        Passages are only stored for ready documents, so no status check is needed here."""
        rows = await self.db.fetch(
            """
            with by_meaning as (
              select id, row_number() over (order by embedding <=> $1::text::vector) as rank
              from document_chunks
              order by embedding <=> $1::text::vector
              limit $3
            ),
            by_word as (
              select c.id, row_number() over (order by ts_rank_cd(c.fts, q.query) desc, c.id) as rank
              from document_chunks c, (select to_tsquery('simple', $2) as query) q
              where $2 <> '' and c.fts @@ q.query
              order by ts_rank_cd(c.fts, q.query) desc, c.id
              limit $3
            ),
            by_tag as (
              select t.chunk_id as id, row_number() over (order by sum(t.mentions) desc, t.chunk_id) as rank
              from document_chunk_tags t
              where t.entity_id = any($5::bigint[])
              group by t.chunk_id
              order by sum(t.mentions) desc, t.chunk_id
              limit $3
            ),
            fused as (
              select id, sum(1.0 / (60 + rank)) as score
              from (select * from by_meaning union all select * from by_word union all select * from by_tag) ranked
              group by id
            )
            select c.id as chunk_id, c.document_id, d.title, d.publisher, c.page_start, c.page_end, c.heading, c.body,
                   1 - (c.embedding <=> $1::text::vector) as similarity
            from fused f
            join document_chunks c on c.id = f.id
            join documents d on d.id = c.document_id
            order by f.score desc, c.id
            limit $4
            """,
            vector_literal(embedding),
            keyword_query(question),
            pool,
            limit,
            list(entity_ids),
        )
        return [Hit(**row) for row in rows]
