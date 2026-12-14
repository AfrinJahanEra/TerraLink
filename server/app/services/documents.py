"""The document library and the assistant's answers from it (docs/DOCUMENT_SEARCH.md).

Adding a PDF is quick: the file is checked, stored, and a job is queued. The worker then reads it, cuts it into passages,
embeds them and marks the document ready. A question is answered by finding the best passages, asking Gemini to answer
from those passages alone, and keeping only citations that point at passages it was actually shown.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID, uuid4

import asyncpg

from app.core.errors import Conflict, Invalid, NotFound
from app.integrations.embeddings import Embedder, EmbeddingUnavailable
from app.integrations.gemini_docs import DocAnswer, DocumentAnswerer, Passage
from app.integrations.gemini_graph import PASSAGES_PER_CALL, GraphExtractor, GraphPassage
from app.integrations.storage import Storage
from app.repositories.documents import DocumentsRepository, Hit
from app.repositories.jobs import Job, JobsRepository
from app.schemas.documents import Citation, DocumentAnswer, DocumentOut
from app.services.doc_chunker import Chunk, chunk_pages
from app.services.doc_extract import DocumentUnreadable, extract_pages
from app.services.doc_graph import EntityIndex, clean_links, resolve_links
from app.services.doc_tags import TagMatcher

log = logging.getLogger("terralink.documents")

BUCKET = "documents"
MAX_BYTES = 25 * 1024 * 1024  # the same limit as the storage bucket in supabase/config.toml
PASSAGES_FOR_ANSWER = 6
EXCERPT_CHARS = 240

NOT_FOUND_TEXT = "I could not find that in the documents I have."
EMPTY_LIBRARY_TEXT = "No documents have been added yet. An admin can add public PDFs on the Documents page."
NOT_SET_UP_TEXT = "Document search is not set up on this server: it needs a Gemini key."

_BRACKET = re.compile(r"\[([^\[\]]+)\]")
_LABEL = re.compile(r"c\d+")


def embedding_text(title: str, chunk: Chunk) -> str:
    """What is embedded for a passage: its body with the document title and heading in front. A passage that says
    "the permit is required" means little alone; with "Water Act 2013 — Section 5" in front, a search for that law
    finds it."""
    head = f"{title} — {chunk.heading}" if chunk.heading else title
    return f"{head}\n\n{chunk.body}"


def tag_rows(matcher: TagMatcher, texts: Sequence[tuple[int, str]]) -> list[tuple[int, int, int]]:
    """(passage ordinal, entity id, mentions) for every lake or organisation each passage names."""
    return [(ordinal, entity, mentions) for ordinal, text in texts for entity, mentions in matcher.match(text).items()]


def source_label(hit: Hit) -> str:
    pages = f"p. {hit.page_start}" if hit.page_start == hit.page_end else f"pp. {hit.page_start}–{hit.page_end}"
    return f"{hit.title}, {pages}"


def excerpt_of(body: str) -> str:
    flat = " ".join(body.split())
    if len(flat) <= EXCERPT_CHARS:
        return flat
    return flat[:EXCERPT_CHARS].rsplit(" ", 1)[0] + "…"


def not_found(text: str = NOT_FOUND_TEXT) -> DocumentAnswer:
    return DocumentAnswer(text=text, found=False)


def resolve_citations(raw: DocAnswer, hits: Sequence[Hit]) -> DocumentAnswer:
    """Turns the model's answer into one the reader can trust to point at real passages.

    The model cites with labels (c1, c2) of the passages it was shown. Here each label is checked against those
    passages and renumbered in the order it first appears ([1], [2]), a label it invented is dropped, and an answer that
    ends up citing nothing is replaced by "not found": an answer with no source is not shown."""
    if raw.not_found or not raw.answer.strip():
        return not_found()
    valid = {f"c{i}": hit for i, hit in enumerate(hits, 1)}
    order: list[str] = []

    def renumber(match: re.Match) -> str:
        tokens = [token.strip().lower() for token in match.group(1).split(",")]
        if not all(_LABEL.fullmatch(token) for token in tokens):
            return match.group(0)  # not a citation ("[sic]", "[Section 5]"): leave it as the author wrote it
        marks = []
        for token in tokens:
            if token in valid:
                if token not in order:
                    order.append(token)
                marks.append(f"[{order.index(token) + 1}]")
        return "".join(marks)

    text = _BRACKET.sub(renumber, raw.answer)
    text = re.sub(r"\s+([.,;:।])", r"\1", re.sub(r"[ \t]{2,}", " ", text)).strip()  # tidy what a dropped label left
    for label in (label.strip().lower() for label in raw.used):  # relied on, but not marked in the text
        if label in valid and label not in order:
            order.append(label)
    if not order:
        return not_found()
    citations = [
        Citation(
            n=n,
            chunk_id=valid[label].chunk_id,
            document_id=valid[label].document_id,
            title=valid[label].title,
            publisher=valid[label].publisher,
            page_start=valid[label].page_start,
            page_end=valid[label].page_end,
            excerpt=excerpt_of(valid[label].body),
        )
        for n, label in enumerate(order, 1)
    ]
    return DocumentAnswer(text=text, found=True, citations=citations)


class DocumentsService:
    def __init__(
        self,
        pool: asyncpg.Pool,
        storage: Storage,
        embedder: Embedder | None,
        answerer: DocumentAnswerer | None,
        *,
        min_similarity: float = 0.45,
        graph: GraphExtractor | None = None,
        graph_enabled: bool = False,
        graph_hops: int = 2,
        graph_extra: int = 3,
    ):
        self.pool = pool
        self.storage = storage
        self.embedder = embedder
        self.answerer = answerer
        self.min_similarity = min_similarity
        self.graph = graph
        self.graph_enabled = graph_enabled
        self.graph_hops = graph_hops
        self.graph_extra = graph_extra

    # --- the library --------------------------------------------------------------------------------------------

    async def upload(
        self,
        added_by: UUID,
        *,
        filename: str,
        data: bytes,
        title: str,
        publisher: str | None,
        source_url: str | None,
        licence: str | None,
        language: str,
    ) -> DocumentOut:
        """Checks and stores a PDF and queues it for reading. The file and its row are made together, or neither."""
        title = title.strip()
        source_url = (source_url or "").strip() or None
        if not 2 <= len(title) <= 200:
            raise Invalid("Give the document a title of 2 to 200 characters.", code="bad_title")
        if source_url and not re.match(r"^https?://\S+$", source_url, re.IGNORECASE):
            raise Invalid("The source link must start with http:// or https://.", code="bad_link")
        if not data.startswith(b"%PDF-"):
            raise Invalid("That file is not a PDF.", code="not_a_pdf")
        if len(data) > MAX_BYTES:
            raise Invalid(f"A PDF can be at most {MAX_BYTES // (1024 * 1024)} MB. Split it into parts.", code="too_big")
        digest = hashlib.sha256(data).hexdigest()
        document_id = uuid4()
        path = f"{document_id}.pdf"
        # The file is written first: if the row then fails (a duplicate, a lost connection), the file is removed again.
        await self.storage.put(BUCKET, path, data)
        try:
            async with self.pool.acquire() as connection, connection.transaction():
                repo = DocumentsRepository(connection)
                existing = await repo.by_hash(digest)
                if existing is not None:
                    known = await repo.get(existing)
                    raise Conflict(
                        f"This PDF is already in the library as “{known.title if known else 'another document'}”."
                    )
                await repo.insert(
                    document_id, title=title, publisher=(publisher or "").strip() or None, source_url=source_url,
                    licence=(licence or "").strip() or None,
                    language=language, file_name=Path(filename or "document.pdf").name[:200], bucket=BUCKET, path=path,
                    sha256=digest, size_bytes=len(data), added_by=added_by,
                )  # fmt: skip
                await JobsRepository(connection).enqueue("ingest_document", {"document_id": str(document_id)})
        except BaseException:
            await self.storage.remove(BUCKET, [path])
            raise
        document = await self.get(document_id)
        assert document is not None
        return document

    async def get(self, document_id: UUID) -> DocumentOut | None:
        async with self.pool.acquire() as connection:
            return await DocumentsRepository(connection).get(document_id)

    async def listing(self, *, everything: bool) -> list[DocumentOut]:
        """The library. People who manage it see every document and why a file failed; everyone else, the ready ones."""
        async with self.pool.acquire() as connection:
            return await DocumentsRepository(connection).listing(only_ready=not everything)

    async def file(self, document_id: UUID, *, everything: bool) -> tuple[bytes, str]:
        """The stored PDF and its file name, for the reader behind a citation."""
        async with self.pool.acquire() as connection:
            where = await DocumentsRepository(connection).location(document_id)
        if where is None or (where[3] != "ready" and not everything):
            raise NotFound("No such document.")
        data = await self.storage.get(where[0], where[1])
        if data is None:
            raise NotFound("The file of this document is missing.")
        return data, where[2]

    async def retry(self, document_id: UUID) -> DocumentOut:
        async with self.pool.acquire() as connection, connection.transaction():
            repo = DocumentsRepository(connection)
            if not await repo.mark_queued(document_id):
                if await repo.get(document_id) is None:
                    raise NotFound("No such document.")
                raise Conflict("Only a document that failed can be read again.")
            await JobsRepository(connection).enqueue("ingest_document", {"document_id": str(document_id)})
        document = await self.get(document_id)
        assert document is not None
        return document

    async def remove(self, document_id: UUID) -> None:
        async with self.pool.acquire() as connection:
            gone = await DocumentsRepository(connection).delete(document_id)  # its passages go with it (cascade)
        if gone is None:
            raise NotFound("No such document.")
        await self.storage.remove(gone[0], [gone[1]])

    # --- reading a document (the worker) -----------------------------------------------------------------------

    async def run_ingest_job(self, job: Job) -> dict:
        return await self.ingest(UUID(job.payload["document_id"]), final_attempt=job.attempts >= job.max_attempts)

    async def ingest(self, document_id: UUID, *, final_attempt: bool = True) -> dict:
        """Reads a document, cuts it up, embeds it and marks it ready. Safe to run twice: the passages are replaced.

        A file that cannot be read is marked failed with the reason and the job ends. A problem that may pass (the
        embedding quota, a dropped connection) raises, so the worker tries again later; only when the last try also
        fails does the document go to failed."""
        async with self.pool.acquire() as connection:
            repo = DocumentsRepository(connection)
            doc = await repo.source(document_id)
            if doc is None:
                return {"skipped": "the document was removed"}
            if self.embedder is None:
                await repo.mark_failed(document_id, NOT_SET_UP_TEXT)
                return {"failed": NOT_SET_UP_TEXT}
            await repo.mark_processing(document_id)
        try:
            data = await self.storage.get(doc["bucket"], doc["path"])
            if data is None:
                raise DocumentUnreadable("The stored file is missing. Remove this document and add it again.")
            pages = await asyncio.to_thread(extract_pages, data, doc["language"])
            chunks = chunk_pages(pages)
            if not chunks:
                raise DocumentUnreadable("No text could be found in this PDF.")
            vectors = await asyncio.to_thread(
                self.embedder.embed_documents, [embedding_text(doc["title"], chunk) for chunk in chunks]
            )
            rows = [
                (c.ordinal, c.page_start, c.page_end, c.heading, c.body, c.tokens, vector)
                for c, vector in zip(chunks, vectors, strict=True)
            ]
            async with self.pool.acquire() as connection:
                matcher = await self._matcher(DocumentsRepository(connection))
            tags = tag_rows(matcher, [(c.ordinal, f"{c.heading or ''} {c.body}") for c in chunks])
            async with self.pool.acquire() as connection, connection.transaction():
                await DocumentsRepository(connection).replace_chunks(
                    document_id, rows, model=self.embedder.model, page_count=len(pages), tags=tags
                )
        except DocumentUnreadable as error:
            await self._fail(document_id, str(error))
            return {"failed": str(error)}
        except Exception as error:
            if final_attempt:
                reason = (
                    "Gemini could not be reached, or its quota ran out. Try again later."
                    if isinstance(error, EmbeddingUnavailable)
                    else "Something went wrong while reading this file."
                )
                await self._fail(document_id, reason)
            raise
        log.info("document %s ready: %s pages, %s passages", document_id, len(pages), len(chunks))
        if self.graph_enabled and self.graph is not None:
            await self._queue_graph(document_id)
        return {"pages": len(pages), "chunks": len(chunks)}

    async def _fail(self, document_id: UUID, reason: str) -> None:
        async with self.pool.acquire() as connection:
            await DocumentsRepository(connection).mark_failed(document_id, reason)

    # --- the graph ---------------------------------------------------------------------------------------------

    async def _queue_graph(self, document_id: UUID) -> None:
        async with self.pool.acquire() as connection:
            await JobsRepository(connection).enqueue("extract_graph", {"document_id": str(document_id)})

    async def queue_missing_graphs(self) -> dict:
        """Queues the reading of links for every ready document that has none yet (the ones added before the graph was
        turned on, or whose reading failed)."""
        if not self.graph_enabled or self.graph is None:
            raise Invalid(
                "The graph is turned off. Set DOCS_GRAPH_ENABLED=true (and a Gemini key) and restart the server.",
                code="graph_off",
            )
        async with self.pool.acquire() as connection:
            ids = await DocumentsRepository(connection).documents_without_graph()
        for document_id in ids:
            await self._queue_graph(document_id)
        return {"queued": len(ids)}

    async def run_graph_job(self, job: Job) -> dict:
        return await self.extract_graph(UUID(job.payload["document_id"]))

    async def extract_graph(self, document_id: UUID) -> dict:
        """Reads the links each passage states and stores them. Safe to run twice: the links are replaced. A problem raises,
        so the worker tries again later; it never changes the document's own status, which already says ready."""
        if self.graph is None:
            return {"skipped": "the graph needs a Gemini key"}
        async with self.pool.acquire() as connection:
            passages = await DocumentsRepository(connection).graph_chunks(document_id)
        if not passages:
            return {"skipped": "the document has no passages (it was removed)"}
        raw = []
        for start in range(0, len(passages), PASSAGES_PER_CALL):
            batch = passages[start : start + PASSAGES_PER_CALL]
            labels = {f"p{n}": chunk_id for n, (chunk_id, _) in enumerate(batch, 1)}
            asked = [GraphPassage(label, text) for label, (_, text) in zip(labels, batch, strict=True)]
            found = await asyncio.to_thread(self.graph.extract, asked)
            raw.extend(clean_links(found, labels))
        async with self.pool.acquire() as connection, connection.transaction():
            repo = DocumentsRepository(connection)
            if await repo.source(document_id) is None:
                return {"skipped": "the document was removed"}
            await repo.sync_site_entities()
            resolved, to_create = resolve_links(raw, EntityIndex(await repo.entities()))
            created = {
                (kind, key): await repo.upsert_extracted_entity(kind, name, key)
                for (kind, key), name in to_create.items()
            }
            rows = [
                (
                    created[link.subject] if isinstance(link.subject, tuple) else link.subject,
                    link.predicate,
                    created[link.object] if isinstance(link.object, tuple) else link.object,
                    link.chunk_id,
                )
                for link in resolved
            ]
            await repo.replace_relations(document_id, rows)
        log.info("document %s: %s links read from %s passages", document_id, len(rows), len(passages))
        return {"passages": len(passages), "links": len(rows)}

    async def _matcher(self, repo: DocumentsRepository) -> TagMatcher:
        """A matcher over today's lakes and organisations (re-read from `sites`, so a new lake is known at once)."""
        await repo.sync_site_entities()
        return TagMatcher(await repo.entities())

    async def retag_all(self) -> dict:
        """Tags every ready document again from its stored passages: no PDF is read and nothing is sent to Gemini. Run
        after lakes were added or renamed, or entities were changed, so older documents know the new names."""
        async with self.pool.acquire() as connection:
            repo = DocumentsRepository(connection)
            matcher = await self._matcher(repo)
            ids = await repo.ready_document_ids()
        tagged = 0
        for document_id in ids:
            async with self.pool.acquire() as connection, connection.transaction():
                repo = DocumentsRepository(connection)
                rows = tag_rows(matcher, await repo.chunk_texts(document_id))
                await repo.replace_tags(document_id, rows)
                tagged += len(rows)
        return {"documents": len(ids), "tags": tagged}

    # --- answering ---------------------------------------------------------------------------------------------

    async def search(self, text: str, *, limit: int = PASSAGES_FOR_ANSWER) -> list[Hit]:
        """The passages that match `text` and are close enough to count. Empty when nothing is."""
        if self.embedder is None or not text.strip():
            return []
        vector = await asyncio.to_thread(self.embedder.embed_query, text)
        async with self.pool.acquire() as connection:
            repo = DocumentsRepository(connection)
            named = TagMatcher(await repo.entities()).match(text)  # the lakes and organisations the question names
            hits = await repo.search(vector, text, limit=limit + 4, entity_ids=list(named))
            close = [hit for hit in hits if hit.similarity >= self.min_similarity][:limit]
            if close and self.graph_enabled and self.graph_extra > 0:
                # Passages linked to the found ones through the things they name: for questions that need two passages.
                close += await repo.graph_expand(
                    [hit.chunk_id for hit in close], vector, hops=self.graph_hops, limit=self.graph_extra
                )
        return close

    async def answer(self, question: str, search_text: str | None = None) -> DocumentAnswer:
        """An answer to `question` from the documents, with citations; or "not found". `search_text` is what to look for
        when it differs from the question (the planner writes a short search phrase)."""
        if self.embedder is None or self.answerer is None:
            return not_found(NOT_SET_UP_TEXT)
        hits = await self.search(search_text or question)
        if not hits:
            async with self.pool.acquire() as connection:
                empty = not await connection.fetchval("select exists (select 1 from documents where status = 'ready')")
            return not_found(EMPTY_LIBRARY_TEXT if empty else NOT_FOUND_TEXT)
        passages = [Passage(f"c{i}", source_label(hit), hit.body) for i, hit in enumerate(hits, 1)]
        raw = await asyncio.to_thread(self.answerer.answer, question=question, passages=passages)
        return resolve_citations(raw, hits)
