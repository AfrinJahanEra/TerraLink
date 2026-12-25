-- Set search_path as every migration does.
set search_path = public, extensions;

-- Tags for document passages (docs/DOCUMENT_SEARCH.md, "Tags"). A tag says "this passage mentions that lake or that
-- organisation", found by matching names, with no language model. A question that names a lake ranks the passages tagged
-- with it higher, so "what must be done about Gulshan Lake" finds the passages about Gulshan before the generic ones.
--
-- An entity is something a passage can be about. Lakes and the authorities that run them are copied from `sites` when a
-- document is read, so they are exactly the names TerraLink already uses. Later stages may add entities found in the text.
create table doc_entities (
  id bigint generated always as identity primary key,
  kind text not null check (kind in ('lake', 'organisation', 'law', 'place', 'concept')),
  name text not null check (char_length(btrim(name)) between 2 and 120),
  name_bn text,
  -- Other ways the text names it ("Gulshan", "Hatir Jheel"). Names are also matched without a generic word like "Lake".
  aliases text[] not null default '{}',
  -- The name in a normalised form (lower case, no punctuation, single spaces): two spellings that differ only in case
  -- or punctuation are one entity.
  key text not null check (char_length(key) >= 2),
  site_id text references sites (id) on delete cascade,
  source text not null default 'site' check (source in ('site', 'extracted')),
  created_at timestamptz not null default now(),
  unique (kind, key)
);
create index doc_entities_site_idx on doc_entities (site_id) where site_id is not null;

-- Which entities a passage mentions, and how many times.
create table document_chunk_tags (
  chunk_id bigint not null references document_chunks (id) on delete cascade,
  entity_id bigint not null references doc_entities (id) on delete cascade,
  mentions integer not null default 1 check (mentions >= 1),
  primary key (chunk_id, entity_id)
);
create index document_chunk_tags_entity_idx on document_chunk_tags (entity_id, mentions desc);

alter table doc_entities enable row level security;
alter table document_chunk_tags enable row level security;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on doc_entities, document_chunk_tags from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on doc_entities, document_chunk_tags from authenticated;
  end if;
end
$$;
