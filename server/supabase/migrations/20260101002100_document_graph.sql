set search_path = public, extensions;

-- A graph of what the documents say (docs/DOCUMENT_SEARCH.md, "Graph"): "Department of Environment — approves —
-- wetland management plan", each link pointing at the passage that states it. It helps questions that need two passages
-- joined ("who approves the plans that the Ramsar handbook requires?"), which meaning and word search find only by luck.
--
-- Entities are the same `doc_entities` the tags use. The links are found by Gemini reading each passage (public text only,
-- like every other call in document search), and only when DOCS_GRAPH_ENABLED is on: it costs about one call per six passages.
create table doc_relations (
  id bigint generated always as identity primary key,
  subject_id bigint not null references doc_entities (id) on delete cascade,
  predicate text not null check (char_length(btrim(predicate)) between 2 and 80),
  object_id bigint not null references doc_entities (id) on delete cascade,
  -- The passage that states it: this is what an answer cites, so a link never exists without its evidence.
  chunk_id bigint not null references document_chunks (id) on delete cascade,
  check (subject_id <> object_id),
  unique (subject_id, predicate, object_id, chunk_id)
);
create index doc_relations_subject_idx on doc_relations (subject_id);
create index doc_relations_object_idx on doc_relations (object_id);
create index doc_relations_chunk_idx on doc_relations (chunk_id);

-- When the links of a document were last read, so a document is not read twice and the admin can see what is missing.
alter table documents add column graph_extracted_at timestamptz;

alter table doc_relations enable row level security;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on doc_relations from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on doc_relations from authenticated;
  end if;
end
$$;
