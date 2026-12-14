-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Document search for the assistant (docs/DOCUMENT_SEARCH.md). An admin adds public PDFs (laws, official guides, open
-- reports). A job cuts each one into passages, turns every passage into a vector, and the assistant finds the passages
-- that match a question by meaning (vector) and by word (keyword), then answers from them with the page number.
--
-- Only public documents belong here: the passages are sent to Google's Gemini to write the answer.
create extension if not exists vector with schema extensions;

create table documents (
  id uuid primary key default gen_random_uuid(),
  title text not null check (char_length(btrim(title)) between 2 and 200),
  publisher text check (publisher is null or char_length(btrim(publisher)) between 2 and 120),
  source_url text check (source_url is null or source_url ~* '^https?://'),
  licence text check (licence is null or char_length(btrim(licence)) between 2 and 120),
  language text not null default 'en' check (language in ('en', 'bn', 'mixed')),
  file_name text not null,
  bucket text not null default 'documents',
  path text not null,
  -- The same file is never added twice.
  sha256 text not null unique check (sha256 ~ '^[0-9a-f]{64}$'),
  size_bytes integer not null check (size_bytes > 0),
  page_count integer check (page_count > 0),
  -- queued: waiting for the worker. processing: being read. ready: searchable. failed: `error` says why.
  status text not null default 'queued' check (status in ('queued', 'processing', 'ready', 'failed')),
  error text,
  chunk_count integer not null default 0 check (chunk_count >= 0),
  -- Which model made the vectors, so a later change of model knows what to re-read.
  embedding_model text,
  added_by uuid references team_members (id) on delete set null,
  added_at timestamptz not null default now(),
  ready_at timestamptz,
  check ((status = 'ready') = (ready_at is not null)),
  check (status <> 'failed' or error is not null)
);
create index documents_status_idx on documents (status, added_at desc);

-- One passage of a document: about 450 words, never spanning more than the pages it names.
create table document_chunks (
  id bigint generated always as identity primary key,
  document_id uuid not null references documents (id) on delete cascade,
  ordinal integer not null check (ordinal >= 0),
  page_start integer not null check (page_start >= 1),
  page_end integer not null,
  heading text,
  body text not null check (char_length(btrim(body)) > 0),
  token_estimate integer not null check (token_estimate > 0),
  -- Keyword search. The `simple` configuration splits on spaces and drops nothing, which suits Bangla: Postgres has no
  -- Bangla stemmer, and an English one would cut English words wrongly in mixed documents.
  fts tsvector generated always as (to_tsvector('simple', coalesce(heading, '') || ' ' || body)) stored,
  -- 768 numbers from gemini-embedding-001, scaled to length 1 (so the cosine distance is a plain dot product).
  embedding vector(768) not null,
  unique (document_id, ordinal),
  check (page_end >= page_start)
);
create index document_chunks_fts_idx on document_chunks using gin (fts);
create index document_chunks_embedding_idx on document_chunks using hnsw (embedding vector_cosine_ops);

-- Row level security, as on every other table: only the server's own login reads these. The read-only login of the
-- assistant's SQL (terralink_assistant) gets nothing here either: document search is a second path with no SQL in it.
alter table documents enable row level security;
alter table document_chunks enable row level security;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on documents, document_chunks from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on documents, document_chunks from authenticated;
  end if;
end
$$;
