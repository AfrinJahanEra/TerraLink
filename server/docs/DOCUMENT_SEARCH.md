# Document search: the assistant answers from public PDFs

The assistant used to answer from TerraLink's database only ([BACKEND_PLAN.md](BACKEND_PLAN.md) §4d). It can now also answer
**what a law, guide or report says**, with the page of every source. The admin adds public PDFs; a question such as "What does the
Water Act say about filling a lake?" is answered from them.

```
admin adds a PDF ─► stored, job queued ─► worker reads it ─► passages of ~450 tokens, each with its pages
                                           │                      │
                                           └─ Gemini embeds ──────┴─► Postgres (pgvector + keyword index)

question ─► planner (existing call): records, documents, or both?
documents ─► find passages by meaning AND by word ─► Gemini answers from those passages only ─► server checks the citations
```

It is **hybrid search with citations**, plus [tags](#tags) (free, always on) and an optional [graph](#graph).

## Public documents only

The text of the passages that match a question is sent to Google's Gemini to write the answer, and on the free tier Google may use
what it receives. So **only add public documents**: laws, official guides, open reports. The Documents page says this above the
upload form. Never add a private report, a contract, or anything with names of residents.

A PDF is stored on this server only. People who may ask the assistant can open one from a citation; nobody else can. Check the
licence of what you add (the form has a field for it): the library shows short excerpts, not whole documents, but the file itself
is kept and opened by signed-in staff.

## What is where

| Piece | File |
|---|---|
| Tables, pgvector, indexes | `supabase/migrations/20260101001900_document_search.sql` |
| Reading a PDF, refusing unreadable ones | `app/services/doc_extract.py` |
| Cutting text into passages with page numbers | `app/services/doc_chunker.py` |
| The library, ingest job, search, citation check | `app/services/documents.py`, `app/repositories/documents.py` |
| Embeddings (Gemini) | `app/integrations/embeddings.py` |
| Writing an answer from passages (Gemini) | `app/integrations/gemini_docs.py` |
| The planner's `doc_query` and the routing | `app/integrations/gemini.py`, `app/services/assistant.py` |
| Routes | `app/api/v1/routes/documents.py` |
| The Documents page, the chat's sources | `app/src/features/documents/`, `app/src/features/assistant/` |
| Evaluation | `scripts/docs_eval.py` |

## Set up

1. `GEMINI_API_KEY` in `server/.env` (the same key the assistant already uses). `GEMINI_EMBEDDING_MODEL` and
   `DOCS_MIN_SIMILARITY` are optional; see `.env.example`.
2. Apply the migration (`npx supabase migration up`), then rebuild so the API and worker have `pypdf`:
   `docker compose up --build -d`. Supabase's own Postgres already has pgvector.
3. Sign in as the admin, open **Documents**, add a PDF. It goes Waiting, Reading, Ready (or Failed, with the reason and a
   Try again button).

## Questions and routing

The planner call that already turns a question into SQL also fills `doc_query` when the question is about what a document says.
Three cases:

- **Records only** (`sql` set): exactly as before. The library is never asked.
- **Documents only** (`doc_query` set, no `sql`): the answer comes from passages. No database query runs.
- **Both**: two separate answers, the records card and the documents card. They are never mixed into one sentence.

**No row of the database ever reaches a document call.** The document call receives the redacted question (a person's name is a
placeholder), a search phrase, and public passages. It has no tools and cannot run SQL, so text inside a PDF that tries to give
it orders can at most make one answer wrong. The server also refuses an answer that cites nothing it was shown.

### How a passage is found

- **By meaning:** the question is embedded and compared with every passage (cosine distance, HNSW index).
- **By word:** the question's words are an OR query on a keyword index. The `simple` text-search configuration is used because
  Postgres has no Bangla stemmer. Rare words ("Ramsar") are found even when their meaning match is weak.
- **Merged** by reciprocal rank fusion, so a passage both methods like beats one only a single method likes.
- Passages **below `DOCS_MIN_SIMILARITY`** are dropped. If nothing is left the answer is "I could not find that in the documents I
  have", and Gemini is not asked.

### How citations are kept honest

Gemini sees the passages as `c1`, `c2` and cites with those labels. The server checks every label against the passages it
retrieved, renumbers them `[1]`, `[2]` in order of appearance, drops invented ones, and turns an answer that ends up citing nothing
into "not found". The chat shows each source as `Title, p. 14` with the start of the passage; clicking it opens the PDF at that page.

## Tags

A tag says "this passage mentions that lake or that organisation". Tags are found by **matching names, with no language model**: free,
instant, repeatable, and a question can be tagged on the server without anything about it leaving the server.

- **Where the names come from:** the `sites` table. Every lake is an entity, and so is every authority listed on a lake (DNCC, DoE, ...).
  They are copied into `doc_entities` whenever a document is read, so they are exactly the names TerraLink already uses.
- **How a name is found:** both sides are cleaned the same way (lower case, no punctuation, one script form). A lake is also known by the
  parts of a compound name without the generic word, so "Gulshan-Baridhara Lake" is found as "Gulshan" or "Baridhara". A Latin name must be a
  whole word; a Bangla name matches as the start of a word, because Bangla puts endings on nouns ("গুলশানের"). A name two entities share is
  ignored rather than guessed. Parts shorter than four characters are not used.
- **What it does:** a question that names a lake ranks the passages tagged with it higher, as a third ranking in the same fusion as meaning and
  word. It **boosts and never filters**: general passages (a law that applies to every lake) still rank, and a tagged passage the question does
  not resemble is still dropped by `DOCS_MIN_SIMILARITY`.
- **A lake added later:** older documents do not know it until they are tagged again. `POST /admin/documents/retag` does that in a moment, from
  the stored passages, without reading a PDF or calling Gemini.

## What cannot be read

A file is refused with a reason (the admin sees it and can fix the file) instead of being indexed as noise:

| Problem | Reason shown |
|---|---|
| A scan: pictures of pages, no text layer | Run OCR on it first |
| A broken font table (replacement characters) | Export it again from the original |
| An older Bangla PDF in a legacy font (Bijoy, SutonnyMJ), declared as Bangla | Convert it to Unicode first |
| Password protected | Remove the password |
| More than 600 pages or 25 MB | Split it into parts |

**Bangla is the biggest unknown.** Keyword search on Bangla words is tested, but how a PDF's Bangla text comes out of the reader
depends on the file. Add one real Bangla document first and ask a question about it before adding many.

## Quota and speed

The free Gemini key is shared by the whole team and Google does not publish the limits: read them in AI Studio. Reading a document
sends its passages in batches of 50 and retries with a growing wait on a rate limit (HTTP 429), so a big upload is slow rather than
broken. A job that keeps failing is tried three times, and only then does the document show Failed. A 200-page document is
about 100 to 200 passages. Each question costs one embedding call and, when the documents answer it, one answer call, on top of the
planner call.

## Stage 0: measure before building more

Write the questions you expect people to ask, each with the document and page that holds the answer, then run:

```bash
python -m scripts.docs_eval --questions my_questions.json            # does search find the page? (one embedding call per question)
python -m scripts.docs_eval --questions my_questions.json --answers  # also write answers and check every citation
```

Copy `scripts/docs_eval_questions.json` for the format. It reports, for each kind of question (lookup, multi_step, overview, none),
how often the right page is in the top 8, and a table of how that changes with a stricter or looser `DOCS_MIN_SIMILARITY`, so
the threshold comes from your questions. Aim for: the right page in the top 8 for most lookups, **100% of citations real**, and
"none" questions finding nothing.

## Not built yet

This is held back on purpose, until the evaluation says it is needed:

1. **A graph** of entities and relations in Postgres, followed with recursive queries. It costs one language-model call per passage
   and needs duplicates cleaned up. Build it only if multi-step questions (kind `multi_step`) still fail after tags.
2. **Overview questions** ("main problems across all reports"): store a short summary per document when it is read, and merge
   them on demand. Cheaper than a graph.

## Tests

- `tests/test_doc_chunker.py`: cleaning, passages, page numbers, overlap, reading real PDFs, refusing bad ones.
- `tests/test_documents_rules.py`: citation checking, the keyword query, the Gemini clients' retries (Gemini is a fake).
- `tests/test_assistant_documents.py`: the routing and the privacy rule (no row reaches a document call).
- `tests/test_doc_tags.py`: finding lake and organisation names, in English and Bangla.
- `tests/db/test_documents.py`: pgvector, hybrid search, tags and retagging, Bangla keywords, adding and reading a PDF end to end, who may do what.
- `scripts/test_db.Dockerfile`: the throwaway test database now has pgvector as well as PostGIS.
