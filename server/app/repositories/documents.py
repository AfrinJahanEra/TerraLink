"""Database access for the document library and its passages (docs/DOCUMENT_SEARCH.md)."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from uuid import UUID

from app.schemas.documents import DocumentOut

COLUMNS = """id, title, publisher, source_url, licence, language, file_name, page_count, status, error, chunk_count,
             added_at, ready_at"""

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
    ) -> None:
        """Swaps in the passages of a document and marks it ready, together. Run inside a transaction: a job that is
        repeated (after a crash, or a retry) leaves exactly one set of passages, never half of two."""
        await self.db.execute("delete from document_chunks where document_id = $1", document_id)
        await self.db.executemany(
            """insert into document_chunks (document_id, ordinal, page_start, page_end, heading, body, token_estimate,
                                            embedding)
               values ($1, $2, $3, $4, $5, $6, $7, $8::text::vector)""",
            [(document_id, o, ps, pe, heading, body, tokens, vector_literal(v)) for o, ps, pe, heading, body, tokens, v in rows],
        )  # fmt: skip
        await self.db.execute(
            """update documents set status = 'ready', error = null, chunk_count = $2, page_count = $3,
                      embedding_model = $4, ready_at = now() where id = $1""",
            document_id, len(rows), page_count, model,
        )  # fmt: skip

    async def delete(self, document_id: UUID) -> tuple[str, str] | None:
        row = await self.db.fetchrow("delete from documents where id = $1 returning bucket, path", document_id)
        return (row["bucket"], row["path"]) if row else None

    async def search(self, embedding: list[float], question: str, *, pool: int = 30, limit: int = 8) -> list[Hit]:
        """The passages that best match a question, by meaning and by word, merged by reciprocal rank fusion.

        Each method ranks its `pool` best passages. A passage's score is the sum of 1 / (60 + rank) over the rankings
        it appears in, so one that both methods like beats one that only a single method likes, and neither method's
        raw scores (which are on different scales) have to be compared. The similarity is returned separately because
        the caller needs an honest "how close is this" to decide whether the documents answer the question at all.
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
            fused as (
              select coalesce(m.id, w.id) as id,
                     coalesce(1.0 / (60 + m.rank), 0) + coalesce(1.0 / (60 + w.rank), 0) as score
              from by_meaning m full join by_word w on w.id = m.id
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
        )
        return [Hit(**row) for row in rows]
