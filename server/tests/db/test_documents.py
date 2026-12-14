"""Document search on a real database with pgvector: the tables, the hybrid search, adding a PDF and having the worker read
it, who may do what, and a question answered with citations (docs/DOCUMENT_SEARCH.md).

Gemini is replaced by a bag-of-words embedder and a scripted answerer (tests/doc_fakes.py); everything else is real: the
PDF is parsed, cut up, stored, searched in Postgres and cited."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import asyncpg
import pytest

from app.core.config import Settings
from app.integrations.embeddings import DIMENSIONS, EmbeddingUnavailable
from app.integrations.gemini import AssistantPlan
from app.integrations.gemini_docs import DocAnswer
from app.integrations.gemini_graph import GraphUnavailable
from app.integrations.storage import DiskStorage
from app.repositories.documents import DocumentsRepository, keyword_query, vector_literal
from app.repositories.jobs import Job
from app.repositories.team import TeamRepository
from app.schemas.assistant import AskIn
from app.services.assistant import AssistantService, _MemberRateLimiter
from app.services.documents import DocumentsService
from tests.db.conftest import fails
from tests.doc_fakes import BagOfWordsEmbedder, ScriptedAnswerer, ScriptedGraph, link, make_pdf, sentences

QUESTION = "how is the matter of permit handled in practice"


def pdf_about(topic, pages=3, on_page=None):
    """A PDF whose pages are all about `topic`, or only page `on_page` is (the rest are about something else)."""
    return make_pdf([sentences(topic if on_page in (None, number) else "filler", 4) for number in range(1, pages + 1)])


# --- the tables ----------------------------------------------------------------------------------------------------


async def insert_document(db, title="Water Act 2013", sha=None, status="ready"):
    return await db.fetchval(
        """insert into documents (title, file_name, path, sha256, size_bytes, status, ready_at, error)
           values ($1, 'act.pdf', $2, $3, 1000, $4, case when $4 = 'ready' then now() end,
                   case when $4 = 'failed' then 'x' end) returning id""",
        title, f"{uuid4()}.pdf", sha or uuid4().hex * 2, status,
    )  # fmt: skip


async def insert_chunk(db, document, ordinal, body, *, pages=(1, 1), embedding=None):
    vector = vector_literal(embedding or BagOfWordsEmbedder.vector(body))
    return await db.fetchval(
        """insert into document_chunks (document_id, ordinal, page_start, page_end, body, token_estimate, embedding)
           values ($1, $2, $3, $4, $5, 10, $6::text::vector) returning id""",
        document, ordinal, pages[0], pages[1], body, vector,
    )  # fmt: skip


async def test_the_vector_extension_and_the_768_number_column_are_there(db):
    assert await db.fetchval("select count(*) from pg_extension where extname = 'vector'") == 1
    size = await db.fetchval(
        "select atttypmod from pg_attribute where attrelid = 'document_chunks'::regclass and attname = 'embedding'"
    )
    assert size == DIMENSIONS == 768
    index = await db.fetchval("select indexdef from pg_indexes where indexname = 'document_chunks_embedding_idx'")
    assert "hnsw" in index and "vector_cosine_ops" in index


async def test_the_same_file_cannot_be_added_twice(db):
    sha = "a" * 64
    await insert_document(db, sha=sha)
    await fails(db, "insert into documents (title, file_name, path, sha256, size_bytes) values ('Other', 'o.pdf', 'o', $1, 5)",
                sha, kind=asyncpg.UniqueViolationError)  # fmt: skip


async def test_a_document_is_ready_exactly_when_it_says_when_and_a_failure_says_why(db):
    row = "insert into documents (title, file_name, path, sha256, size_bytes, status, ready_at, error) values ('T', 'f', 'p', $1, 5, $2, $3, $4)"
    await fails(db, row, "b" * 64, "ready", None, None)
    await fails(db, row, "c" * 64, "queued", datetime.now(UTC), None)
    await fails(db, row, "d" * 64, "failed", None, None)


async def test_a_passage_must_have_the_right_number_of_numbers_and_sane_pages(db):
    document = await insert_document(db)
    insert = "insert into document_chunks (document_id, ordinal, page_start, page_end, body, token_estimate, embedding) values ($1, 0, $2, $3, 'text', 5, $4::text::vector)"
    await fails(db, insert, document, 1, 1, "[1,2,3]", kind=asyncpg.DataError)  # 3 numbers, not 768
    await fails(
        db, insert, document, 3, 2, vector_literal(BagOfWordsEmbedder.vector("x"))
    )  # page_end before page_start


async def test_removing_a_document_removes_its_passages(db):
    document = await insert_document(db)
    await insert_chunk(db, document, 0, "some text")
    await db.execute("delete from documents where id = $1", document)
    assert await db.fetchval("select count(*) from document_chunks") == 0


async def test_only_the_server_can_read_the_library_never_the_browser_or_the_assistants_sql(db):
    for role in ("anon", "authenticated", "terralink_assistant"):
        for table in ("documents", "document_chunks"):
            for privilege in ("select", "insert", "update", "delete"):
                assert not await db.fetchval(
                    "select has_table_privilege($1, $2, $3)", role, f"public.{table}", privilege
                )


# --- search --------------------------------------------------------------------------------------------------------


async def test_the_passage_about_the_question_comes_first_and_an_unrelated_question_finds_nothing_close(db):
    document = await insert_document(db)
    await insert_chunk(db, document, 0, " ".join(sentences("permit", 3)), pages=(2, 2))
    await insert_chunk(db, document, 1, " ".join(sentences("river", 3)), pages=(5, 5))
    await insert_chunk(db, document, 2, " ".join(sentences("waste", 3)), pages=(9, 9))
    repo = DocumentsRepository(db)
    hits = await repo.search(BagOfWordsEmbedder.vector(QUESTION), QUESTION)
    assert hits[0].page_start == 2 and hits[0].similarity > 0.6 and hits[0].title == "Water Act 2013"
    far = await repo.search(BagOfWordsEmbedder.vector("volcano magma"), "volcano magma")
    assert all(h.similarity < 0.3 for h in far)  # whatever is returned, none of it is close: the service drops it


async def test_a_rare_word_finds_its_passage_by_keyword_even_when_the_meaning_match_is_weak(db):
    document = await insert_document(db)
    for ordinal in range(40):  # more passages than the meaning search keeps (30), so the word match has to carry it
        await insert_chunk(
            db, document, ordinal, f"{' '.join(sentences('filler', 2))} number {ordinal}", pages=(ordinal + 1,) * 2
        )
    needle = await insert_chunk(
        db,
        document,
        40,
        "Ramsar designation applies to this wetland " + " ".join(sentences("filler", 2)),
        pages=(41, 41),
    )
    hits = await DocumentsRepository(db).search(BagOfWordsEmbedder.vector("zzz"), "Ramsar", limit=8)
    assert needle in [h.chunk_id for h in hits]


async def test_keyword_search_works_on_bangla_words(db):
    document = await insert_document(db)
    bangla = await insert_chunk(db, document, 0, "লেকের পাড়ে নির্মাণ নিষিদ্ধ করা হয়েছে এবং জলাভূমি ভরাট করা যাবে না।")
    await insert_chunk(db, document, 1, "Unrelated English text about something else entirely.")
    found = await db.fetch(
        "select id from document_chunks where fts @@ to_tsquery('simple', $1)", keyword_query("নির্মাণ নিষিদ্ধ")
    )
    assert [row["id"] for row in found] == [bangla]


async def test_a_hostile_query_string_is_only_ever_data(db):
    document = await insert_document(db)
    await insert_chunk(db, document, 0, "plain text about lakes")
    hits = await DocumentsRepository(db).search([0.0] * (DIMENSIONS - 1) + [1.0], "x'); drop table documents; -- | & !")
    assert isinstance(hits, list) and await db.fetchval("select count(*) from documents") == 1


# --- the whole thing through the service and the API ----------------------------------------------------------------


@pytest.fixture
async def lib(api, tmp_path):
    """The API on a real database with a folder for files and fake Gemini clients. Returns the pieces tests need."""
    api.app.state.storage = DiskStorage(tmp_path)
    api.app.state.embedder = BagOfWordsEmbedder()
    api.app.state.doc_answerer = ScriptedAnswerer(DocAnswer(answer="Filling a lake needs a permit [c1].", used=["c1"]))
    admin_id, admin_auth = await api.add_member("Admin Docs", "admin")
    manager_id, manager_auth = await api.add_member("Manager Docs", "manager")
    _, coordinator_auth = await api.add_member("Field Docs", "coordinator")
    _, volunteer_auth = await api.add_member("Volly Docs", "volunteer", job_title="Volunteer")
    service = DocumentsService(
        api.app.state.pool, api.app.state.storage, api.app.state.embedder, api.app.state.doc_answerer
    )

    class Lib:
        pass

    lib = Lib()
    lib.api, lib.service, lib.admin_id, lib.manager_id = api, service, admin_id, manager_id
    lib.manager_auth = manager_auth
    lib.admin, lib.manager = api.headers(admin_auth), api.headers(manager_auth)
    lib.coordinator, lib.volunteer = api.headers(coordinator_auth), api.headers(volunteer_auth)
    lib.pool, lib.storage = api.app.state.pool, api.app.state.storage
    return lib


async def add(lib, pdf, title="Water Act 2013", headers=None, **form):
    return await lib.api.client.post(
        "/api/v1/admin/documents",
        headers=headers or lib.admin,
        files={"file": ("act.pdf", pdf, "application/pdf")},
        data={"title": title, "publisher": "Government of Bangladesh", "language": "en", **form},
    )


async def read(lib, response):
    """Has the worker read the document that `add` returned; returns the document as the library lists it."""
    document_id = UUID(response.json()["id"])
    await lib.service.ingest(document_id)
    return await lib.service.get(document_id)


async def test_an_admin_adds_a_pdf_and_the_worker_makes_it_searchable_with_its_pages(lib):
    response = await add(lib, pdf_about("permit", pages=3, on_page=2), source_url="https://example.org/act.pdf")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "queued" and body["title"] == "Water Act 2013" and body["chunk_count"] == 0
    queued = await lib.api.db.fetchval(
        "select count(*) from jobs where type = 'ingest_document' and payload->>'document_id' = $1", body["id"]
    )
    assert queued == 1

    document = await read(lib, response)
    assert document.status == "ready" and document.page_count == 3 and document.chunk_count >= 1
    assert document.ready_at is not None and document.error is None
    hits = await lib.service.search(QUESTION)
    assert hits and hits[0].title == "Water Act 2013" and hits[0].page_start <= 2 <= hits[0].page_end


async def test_reading_a_document_twice_leaves_one_set_of_passages(lib):
    response = await add(lib, pdf_about("permit"))
    first = await read(lib, response)
    second = await read(lib, response)
    count = await lib.api.db.fetchval("select count(*) from document_chunks where document_id = $1", first.id)
    assert count == first.chunk_count == second.chunk_count


async def test_a_question_is_answered_from_the_best_passages_with_the_page_to_open(lib):
    await read(lib, await add(lib, pdf_about("permit", pages=2), title="Water Act 2013"))
    await read(lib, await add(lib, pdf_about("river", pages=2), title="River Guide"))
    answer = await lib.service.answer("Is a permit needed to fill a lake?", QUESTION)
    assert answer.found and answer.text == "Filling a lake needs a permit [1]."
    citation = answer.citations[0]
    assert citation.title == "Water Act 2013" and citation.page_start >= 1 and citation.excerpt.startswith("Clause")
    shown = lib.service.answerer.seen[0][1]  # what Gemini was shown: passages only, the best one first
    assert shown[0].label == "c1" and "Water Act 2013" in shown[0].source and "permit" in shown[0].text


async def test_a_question_the_documents_do_not_touch_says_so_without_asking_gemini(lib):
    await read(lib, await add(lib, pdf_about("permit")))
    answer = await lib.service.answer("volcano magma eruption")
    assert answer.found is False and "could not find" in answer.text
    assert lib.service.answerer.seen == []


async def test_an_empty_library_says_there_is_nothing_yet(lib):
    await lib.api.db.execute("delete from documents")
    answer = await lib.service.answer("anything at all")
    assert answer.found is False and "No documents have been added" in answer.text


async def test_the_assistant_answers_a_law_question_from_the_library_end_to_end(lib):
    await read(lib, await add(lib, pdf_about("permit", pages=2)))
    plan = AssistantPlan(doc_query=QUESTION, title="Water Act")

    class Planner:
        def plan(self, **_):
            return plan

    svc = AssistantService(
        lib.pool,
        Settings(_env_file=None, gemini_api_key="k", assistant_db_password="x" * 20),
        planner=Planner(),
        executor=AsyncMock(side_effect=AssertionError("the database must not be queried")),
        rate_limiter=_MemberRateLimiter(max_requests=10),
        documents=lib.service,
    )
    manager = await TeamRepository(lib.pool).by_auth_user_id(lib.manager_auth)
    out = await svc.ask(manager, AskIn(question="Is a permit needed to fill a lake?"))
    assert out.display == "document" and out.document.found and out.document.citations[0].title == "Water Act 2013"
    messages = await lib.api.db.fetch("select role, content, sql from assistant_messages order by id desc limit 2")
    assert [m["role"] for m in messages] == ["assistant", "user"] and messages[0]["sql"] is None


async def test_who_may_add_list_and_open_documents(lib):
    pdf = pdf_about("permit")
    assert (await add(lib, pdf, headers=lib.manager)).status_code == 403  # the admin curates the library
    assert (await add(lib, pdf, headers=lib.coordinator)).status_code == 403
    added = await add(lib, pdf)
    document_id = added.json()["id"]
    await read(lib, added)

    client = lib.api.client
    for headers in (lib.admin, lib.manager, lib.coordinator):
        listing = await client.get("/api/v1/documents", headers=headers)
        assert [d["id"] for d in listing.json()] == [document_id]
    assert (await client.get("/api/v1/documents", headers=lib.volunteer)).status_code == 403  # no assistant, no library
    assert (await client.get("/api/v1/documents")).status_code == 401

    opened = await client.get(f"/api/v1/documents/{document_id}/file", headers=lib.coordinator)
    assert opened.status_code == 200 and opened.headers["content-type"] == "application/pdf" and opened.content == pdf


async def test_a_document_still_being_read_is_hidden_from_everyone_but_the_admin(lib):
    added = await add(lib, pdf_about("permit"))  # queued, not read yet
    document_id = added.json()["id"]
    client = lib.api.client
    assert (await client.get("/api/v1/documents", headers=lib.manager)).json() == []
    assert (await client.get(f"/api/v1/documents/{document_id}/file", headers=lib.manager)).status_code == 404
    assert [d["status"] for d in (await client.get("/api/v1/documents", headers=lib.admin)).json()] == ["queued"]
    assert (await client.get(f"/api/v1/documents/{document_id}/file", headers=lib.admin)).status_code == 200


async def test_the_same_pdf_twice_and_files_that_are_not_pdfs_are_refused(lib):
    pdf = pdf_about("permit")
    assert (await add(lib, pdf)).status_code == 201
    twice = await add(lib, pdf, title="Same file again")
    assert twice.status_code == 409 and "already in the library as" in twice.json()["error"]["message"]
    not_a_pdf = await add(lib, b"just some words", title="Not a PDF")
    assert not_a_pdf.status_code == 422 and not_a_pdf.json()["error"]["code"] == "not_a_pdf"
    assert (await add(lib, pdf_about("river"), title="x")).status_code == 422  # a title of one letter
    assert (await add(lib, pdf_about("waste"), source_url="ftp://nope")).status_code == 422
    # A refused file leaves nothing behind in storage.
    stored = list((lib.storage.root / "documents").glob("*.pdf"))
    assert len(stored) == 1


async def test_a_pdf_over_the_size_limit_is_refused(lib, monkeypatch):
    monkeypatch.setattr("app.services.documents.MAX_BYTES", 500)
    big = await add(lib, pdf_about("permit"))
    assert big.status_code == 422 and big.json()["error"]["code"] == "too_big"


async def test_a_scan_fails_with_a_reason_and_can_be_read_again_after_it_is_fixed(lib):
    scanned = await add(lib, make_pdf([["x"], ["y"], ["z"]]), title="Scanned guide")
    document = await read(lib, scanned)
    assert document.status == "failed" and "OCR" in document.error and document.chunk_count == 0
    document_id = scanned.json()["id"]

    client = lib.api.client
    assert (await client.post(f"/api/v1/admin/documents/{document_id}/retry", headers=lib.manager)).status_code == 403
    retried = await client.post(f"/api/v1/admin/documents/{document_id}/retry", headers=lib.admin)
    assert retried.status_code == 200 and retried.json()["status"] == "queued" and retried.json()["error"] is None
    assert (await client.post(f"/api/v1/admin/documents/{document_id}/retry", headers=lib.admin)).status_code == 409
    assert (await client.post(f"/api/v1/admin/documents/{uuid4()}/retry", headers=lib.admin)).status_code == 404


async def test_a_quota_problem_is_tried_again_and_only_the_last_failure_marks_the_document(lib):
    added = await add(lib, pdf_about("permit"))
    document_id = UUID(added.json()["id"])

    def refuse(texts):
        raise EmbeddingUnavailable("quota")

    lib.service.embedder.embed_documents = refuse
    with pytest.raises(EmbeddingUnavailable):
        await lib.service.ingest(document_id, final_attempt=False)
    assert (await lib.service.get(document_id)).status == "processing"  # the worker will try again later
    with pytest.raises(EmbeddingUnavailable):
        await lib.service.run_ingest_job(Job(1, "ingest_document", {"document_id": str(document_id)}, 3, 3))
    failed = await lib.service.get(document_id)
    assert failed.status == "failed" and "quota" in failed.error and failed.chunk_count == 0


async def test_without_a_gemini_key_a_document_says_so_instead_of_waiting_forever(lib):
    added = await add(lib, pdf_about("permit"))
    keyless = DocumentsService(lib.pool, lib.storage, None, None)
    result = await keyless.ingest(UUID(added.json()["id"]))
    assert "Gemini key" in result["failed"]
    assert (await keyless.answer("anything")).found is False


async def test_removing_a_document_removes_its_passages_and_its_file(lib):
    added = await add(lib, pdf_about("permit"))
    document = await read(lib, added)
    document_id = added.json()["id"]
    client = lib.api.client
    assert (await client.delete(f"/api/v1/admin/documents/{document_id}", headers=lib.manager)).status_code == 403
    assert (await client.delete(f"/api/v1/admin/documents/{document_id}", headers=lib.admin)).status_code == 204
    assert await lib.api.db.fetchval("select count(*) from document_chunks where document_id = $1", document.id) == 0
    assert not list((lib.storage.root / "documents").glob("*.pdf"))
    assert (await client.delete(f"/api/v1/admin/documents/{document_id}", headers=lib.admin)).status_code == 404
    assert (await lib.service.ingest(UUID(document_id)))["skipped"]  # a job that was still queued finds nothing to do


@patch("app.services.documents.extract_pages", side_effect=OSError("disk gone"))
async def test_an_unexpected_error_marks_the_document_failed_on_the_last_try(_extract, lib):
    added = await add(lib, pdf_about("permit"))
    with pytest.raises(OSError):
        await lib.service.ingest(UUID(added.json()["id"]), final_attempt=True)
    assert (await lib.service.get(UUID(added.json()["id"]))).status == "failed"


# --- tags: which lakes and organisations a passage mentions ----------------------------------------------------------


async def test_tags_are_server_only_and_one_entity_per_kind_and_name(db):
    insert = "insert into doc_entities (kind, name, key) values ('lake', 'Zorbak Lake', 'gulshan lake')"
    await db.execute("delete from doc_entities")
    await db.execute(insert)
    await fails(db, insert, kind=asyncpg.UniqueViolationError)
    await fails(db, "insert into doc_entities (kind, name, key) values ('river', 'Buriganga', 'buriganga')")
    for role in ("anon", "authenticated", "terralink_assistant"):
        if await db.fetchval("select exists (select 1 from pg_roles where rolname = $1)", role):
            assert not await db.fetchval("select has_table_privilege($1, 'doc_entities', 'select')", role)
            assert not await db.fetchval("select has_table_privilege($1, 'document_chunk_tags', 'select')", role)
    await db.execute("delete from doc_entities")


async def test_every_lake_and_authority_becomes_an_entity_and_syncing_again_adds_nothing(lib):
    await lib.api.add_site("zz-zorbak-lake", "Zorbak-Quillon Lake")
    await lib.api.db.execute("update sites set authority = array['DNCC', 'DoE'] where id = 'zz-zorbak-lake'")
    repo = DocumentsRepository(lib.api.db)
    await repo.sync_site_entities()
    first = await repo.entities()
    await repo.sync_site_entities()
    assert len(await repo.entities()) == len(first)
    kinds = {(e.kind, e.name) for e in first}
    assert {("lake", "Zorbak-Quillon Lake"), ("organisation", "DNCC"), ("organisation", "DoE")} <= kinds
    lake = next(e for e in first if e.name == "Zorbak-Quillon Lake")
    assert await lib.api.db.fetchval("select site_id from doc_entities where id = $1", lake.id) == "zz-zorbak-lake"


async def test_a_renamed_lake_keeps_its_entity_row_for_the_new_name_and_old_tags_stay_until_retagged(lib):
    await lib.api.add_site("zz-zorbak-lake", "Zorbak Lake")
    repo = DocumentsRepository(lib.api.db)
    await repo.sync_site_entities()
    await lib.api.db.execute("update sites set name = 'Zorbak Quillon Lake' where id = 'zz-zorbak-lake'")
    await repo.sync_site_entities()
    names = {e.name for e in await repo.entities() if e.kind == "lake"}
    assert "Zorbak Quillon Lake" in names


def pdf_with(*page_texts):
    return make_pdf([[text] for text in page_texts])


async def test_reading_a_document_tags_each_passage_with_the_lakes_it_names(lib):
    await lib.api.add_site("zz-zorbak-lake", "Zorbak Lake")
    await lib.api.add_site("zz-vantro-lake", "Vantro Lake")
    text = " ".join(f"Clause {i} says Zorbak Lake needs a permit before work starts." for i in range(40))
    response = await add(lib, pdf_with(text, "General rules apply to every water body in the city."))
    document = await read(lib, response)
    rows = await lib.api.db.fetch(
        """select c.page_start, e.name, t.mentions from document_chunk_tags t
           join document_chunks c on c.id = t.chunk_id join doc_entities e on e.id = t.entity_id
           where c.document_id = $1 order by c.ordinal""",
        document.id,
    )
    assert rows and {r["name"] for r in rows} == {"Zorbak Lake"}  # Vantro Lake is never named
    assert all(r["page_start"] == 1 and r["mentions"] >= 1 for r in rows)  # the general page has no tag


async def test_reading_a_document_twice_leaves_one_set_of_tags(lib):
    await lib.api.add_site("zz-zorbak-lake", "Zorbak Lake")
    response = await add(lib, pdf_with("Zorbak Lake needs a permit. " * 20))
    document = await read(lib, response)
    count = "select count(*) from document_chunk_tags where chunk_id in (select id from document_chunks where document_id = $1)"
    first = await lib.api.db.fetchval(count, document.id)
    await read(lib, response)
    assert first >= 1 and await lib.api.db.fetchval(count, document.id) == first


async def test_a_passage_tagged_with_the_lake_in_the_question_ranks_above_an_equal_untagged_one(db):
    await db.execute("delete from doc_entities")
    entity = await db.fetchval(
        "insert into doc_entities (kind, name, key) values ('lake', 'Zorbak Lake', 'gulshan lake') returning id"
    )
    document = await insert_document(db)
    body = "a permit is needed before any work on the water body"
    first = await insert_chunk(db, document, 0, body)
    second = await insert_chunk(db, document, 1, body)
    vector = BagOfWordsEmbedder.vector(body)
    repo = DocumentsRepository(db)
    plain = [h.chunk_id for h in await repo.search(vector, body)]
    assert plain[:2] == [first, second]  # a tie falls back to the order they were stored in
    await db.execute(
        "insert into document_chunk_tags (chunk_id, entity_id, mentions) values ($1, $2, 3)", second, entity
    )
    boosted = [h.chunk_id for h in await repo.search(vector, body, entity_ids=[entity])]
    assert boosted[:2] == [second, first]
    await db.execute("delete from doc_entities")


async def test_a_question_naming_a_lake_looks_up_that_lakes_tags(lib):
    await lib.api.add_site("zz-zorbak-lake", "Zorbak Lake")
    response = await add(lib, pdf_with("Zorbak Lake needs a permit. " * 20))
    await read(lib, response)
    seen = []
    original = DocumentsRepository.search

    async def spy(self, *args, **kwargs):
        seen.append(kwargs.get("entity_ids"))
        return await original(self, *args, **kwargs)

    with patch.object(DocumentsRepository, "search", spy):
        await lib.service.search("what does the law say about Zorbak Lake")
        await lib.service.search("what does the law say about wetlands")
    assert seen[0] and seen[1] == []


async def test_retagging_gives_older_documents_the_names_of_lakes_added_since(lib):
    response = await add(lib, pdf_with("Vantro Lake needs a permit before any work. " * 20))
    document = await read(lib, response)
    tags = "select count(*) from document_chunk_tags where chunk_id in (select id from document_chunks where document_id = $1)"
    assert await lib.api.db.fetchval(tags, document.id) == 0  # Vantro Lake was not in TerraLink yet
    await lib.api.add_site("zz-vantro-lake", "Vantro Lake")

    denied = await lib.api.client.post("/api/v1/admin/documents/retag", headers=lib.manager)
    assert denied.status_code == 403
    result = await lib.api.client.post("/api/v1/admin/documents/retag", headers=lib.admin)
    assert result.status_code == 200 and result.json()["documents"] >= 1 and result.json()["tags"] >= 1
    assert await lib.api.db.fetchval(tags, document.id) >= 1


# --- the graph: links between the things the documents name ----------------------------------------------------------

PLAN = "wetland management plan"
RAMSAR_TEXT = "The Ramsar convention requires a wetland management plan for every listed wetland. " * 12
DOE_TEXT = "The Department of Environment approves every wetland management plan before work starts. " * 12
RULES = [
    ("Ramsar convention", link("Ramsar convention", "requires", PLAN, subject_kind="law")),
    ("Department of Environment", link("Department of Environment", "approves", PLAN)),
]


def graph_service(lib, graph, **kwargs):
    kwargs.setdefault("min_similarity", 0.3)
    return DocumentsService(
        lib.pool, lib.storage, lib.api.app.state.embedder, lib.api.app.state.doc_answerer,
        graph=graph, graph_enabled=True, **kwargs,
    )  # fmt: skip


async def add_two_documents(lib):
    first = await read(lib, await add(lib, pdf_with(RAMSAR_TEXT), title="Ramsar handbook"))
    second = await read(lib, await add(lib, pdf_with(DOE_TEXT), title="Environment rules"))
    return first, second


async def test_links_are_server_only_need_two_different_ends_and_go_with_their_passage(db):
    for role in ("anon", "authenticated", "terralink_assistant"):
        if await db.fetchval("select exists (select 1 from pg_roles where rolname = $1)", role):
            assert not await db.fetchval("select has_table_privilege($1, 'doc_relations', 'select')", role)
    await db.execute("delete from doc_entities")
    one = await db.fetchval("insert into doc_entities (kind, name, key) values ('law', 'Act', 'act') returning id")
    two = await db.fetchval(
        "insert into doc_entities (kind, name, key) values ('concept', 'Permit', 'permit') returning id"
    )
    document = await insert_document(db)
    chunk = await insert_chunk(db, document, 0, "text")
    add_link = "insert into doc_relations (subject_id, predicate, object_id, chunk_id) values ($1, $2, $3, $4)"
    await db.execute(add_link, one, "requires", two, chunk)
    await fails(db, add_link, one, "requires", two, chunk, kind=asyncpg.UniqueViolationError)
    await fails(db, add_link, one, "requires", one, chunk)  # a thing linked to itself
    await db.execute("delete from documents where id = $1", document)
    assert await db.fetchval("select count(*) from doc_relations") == 0  # no link without its evidence
    await db.execute("delete from doc_entities")


async def test_reading_links_stores_them_with_their_passages_and_a_second_reading_changes_nothing(lib):
    graph = ScriptedGraph(RULES)
    service = graph_service(lib, graph)
    first, _ = await add_two_documents(lib)
    result = await service.extract_graph(first.id)
    assert result["links"] == 1 and graph.seen  # the passages of this document went, in batches
    rows = await lib.api.db.fetch(
        """select s.name as subject, r.predicate, o.name as object, o.source from doc_relations r
           join doc_entities s on s.id = r.subject_id join doc_entities o on o.id = r.object_id"""
    )
    assert [(r["subject"], r["predicate"], r["object"], r["source"]) for r in rows] == [
        ("Ramsar convention", "requires", PLAN, "extracted")
    ]
    await service.extract_graph(first.id)
    assert await lib.api.db.fetchval("select count(*) from doc_relations") == 1
    listed = await lib.service.get(first.id)
    assert listed.graph_ready and listed.relation_count == 1


async def test_a_name_that_is_a_lake_in_terralink_links_to_that_lake_not_a_copy(lib):
    await lib.api.add_site("zz-zorbak-lake", "Zorbak Lake")
    graph = ScriptedGraph([("Zorbak", link("Zorbak lake", "needs", "a permit", subject_kind="lake"))])
    document = await read(lib, await add(lib, pdf_with("Zorbak Lake needs a permit. " * 20)))
    await graph_service(lib, graph).extract_graph(document.id)
    lakes = await lib.api.db.fetch(
        "select name, site_id, source from doc_entities where kind = 'lake' and name ilike 'zorbak%'"
    )
    assert [(r["name"], r["site_id"], r["source"]) for r in lakes] == [("Zorbak Lake", "zz-zorbak-lake", "site")]


async def test_a_graph_failure_never_changes_the_document_and_is_tried_again(lib):
    document = await read(lib, await add(lib, pdf_with(RAMSAR_TEXT)))
    broken = graph_service(lib, ScriptedGraph([], error=GraphUnavailable("quota")))
    with pytest.raises(GraphUnavailable):
        await broken.extract_graph(document.id)
    listed = await lib.service.get(document.id)
    assert listed.status == "ready" and not listed.graph_ready and listed.relation_count == 0


async def test_a_question_reaches_the_passage_that_the_found_one_is_linked_to(lib):
    first, second = await add_two_documents(lib)
    graph = ScriptedGraph(RULES)
    plain = graph_service(lib, graph, graph_extra=0)
    for document in (first, second):
        await plain.extract_graph(document.id)
    question = "what does the Ramsar convention require"
    titles = [hit.title for hit in await plain.search(question)]
    assert titles == ["Ramsar handbook"]  # the passage about who approves is not about this question

    linked = [hit.title for hit in await graph_service(lib, graph).search(question)]
    assert linked == ["Ramsar handbook", "Environment rules"]  # it is found through the plan both passages name


async def test_the_graph_is_not_used_when_it_is_off(lib):
    first, second = await add_two_documents(lib)
    graph = ScriptedGraph(RULES)
    for document in (first, second):
        await graph_service(lib, graph).extract_graph(document.id)
    off = DocumentsService(lib.pool, lib.storage, lib.api.app.state.embedder, None, min_similarity=0.3)
    assert [hit.title for hit in await off.search("what does the Ramsar convention require")] == ["Ramsar handbook"]


async def link_three_passages(db):
    """Three passages in a chain: A names X and Y, B names Y and Z, C names Z and W. Returns their ids."""
    await db.execute("delete from doc_entities")
    entities = {}
    for name in "XYZW":
        entities[name] = await db.fetchval(
            "insert into doc_entities (kind, name, key, source) values ('concept', $1, lower($1), 'extracted') returning id",
            f"Thing {name}",
        )
    document = await insert_document(db)
    chunks = [await insert_chunk(db, document, n, f"passage {n}") for n in range(3)]
    for (a, b), chunk in zip([("X", "Y"), ("Y", "Z"), ("Z", "W")], chunks, strict=True):
        await db.execute(
            "insert into doc_relations (subject_id, predicate, object_id, chunk_id) values ($1, 'relates to', $2, $3)",
            entities[a], entities[b], chunk,
        )  # fmt: skip
    return chunks


async def test_each_hop_reaches_one_step_further_nearest_first(db):
    a, b, c = await link_three_passages(db)
    repo = DocumentsRepository(db)
    vector = BagOfWordsEmbedder.vector("passage")
    assert [h.chunk_id for h in await repo.graph_expand([a], vector, hops=1, limit=5)] == [b]
    assert [h.chunk_id for h in await repo.graph_expand([a], vector, hops=2, limit=5)] == [b, c]
    assert [h.chunk_id for h in await repo.graph_expand([a], vector, hops=2, limit=1)] == [b]
    assert await repo.graph_expand([], vector, hops=2, limit=5) == []
    await db.execute("delete from doc_entities")


async def test_an_entity_linked_to_everything_is_not_followed(db):
    a, b, _ = await link_three_passages(db)
    repo = DocumentsRepository(db)
    vector = BagOfWordsEmbedder.vector("passage")
    # "Thing Y" is in two links; with a limit of one link per entity it connects nothing.
    assert await repo.graph_expand([a], vector, hops=2, limit=5, hub_degree=1) == []
    await db.execute("delete from doc_entities")


async def test_only_the_admin_can_queue_links_and_nothing_runs_while_the_graph_is_off(lib):
    await read(lib, await add(lib, pdf_with(RAMSAR_TEXT)))
    assert (await lib.api.client.post("/api/v1/admin/documents/graph", headers=lib.manager)).status_code == 403
    off = await lib.api.client.post("/api/v1/admin/documents/graph", headers=lib.admin)
    assert off.status_code == 422 and off.json()["error"]["code"] == "graph_off"
    queued = await lib.api.db.fetchval("select count(*) from jobs where type = 'extract_graph'")
    assert queued == 0


async def test_reading_a_document_queues_its_links_only_when_the_graph_is_on(lib):
    response = await add(lib, pdf_with(RAMSAR_TEXT), title="First")
    await read(lib, response)
    assert await lib.api.db.fetchval("select count(*) from jobs where type = 'extract_graph'") == 0
    on = graph_service(lib, ScriptedGraph(RULES))
    second = await add(lib, pdf_with(DOE_TEXT), title="Second")
    await on.ingest(UUID(second.json()["id"]))
    assert await lib.api.db.fetchval("select count(*) from jobs where type = 'extract_graph'") == 1
    assert (await on.queue_missing_graphs()) == {"queued": 2}  # both documents still lack links
