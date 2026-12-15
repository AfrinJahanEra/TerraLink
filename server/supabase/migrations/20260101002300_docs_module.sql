-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- The live /docs page (docs/DOCS_MODULE.md): a pitch deck and the technical documentation in one public page that the admin
-- can switch off, schedule and edit. Three small tables hold what the admin controls; the numbers on the page are read from
-- the real tables when the page is opened, so none of them is stored here.

-- Who may see the page and when. Always exactly one row (the `id` can only be true), so "the settings" never means "which one".
-- A page that is on with no dates is open to everyone; a start or an end date narrows it to a window.
create table docs_settings (
  id boolean primary key default true check (id),
  enabled boolean not null default true,
  visible_from timestamptz,
  visible_until timestamptz,
  updated_by uuid references team_members (id) on delete set null,
  updated_at timestamptz not null default now(),
  constraint window_is_in_order check (visible_from is null or visible_until is null or visible_until > visible_from)
);
insert into docs_settings default values;

-- The written sections. `body` is what the public sees; `draft_body` holds edits that are saved but not yet published
-- (null when there are none), so the admin can work on a section without the public seeing half of it.
create table docs_sections (
  id text primary key check (id ~ '^[a-z][a-z0-9-]{1,40}$'),
  title text not null check (char_length(btrim(title)) between 1 and 120),
  group_name text not null check (group_name in ('pitch', 'technical')),
  position integer not null check (position >= 0),
  body text not null default '' check (char_length(body) <= 40000),
  draft_body text check (draft_body is null or char_length(draft_body) <= 40000),
  visible boolean not null default true,
  published_at timestamptz,
  updated_by uuid references team_members (id) on delete set null,
  updated_at timestamptz not null default now()
);
create index docs_sections_order_idx on docs_sections (group_name, position);

-- The people shown in the Team section. These are the people who built TerraLink, not the NGO staff in team_members, and the
-- admin chooses to publish their email. The photo is kept here, already cut to a square and shrunk, so every card looks alike
-- and the photos survive on a host whose disk is wiped on restart.
create table docs_team (
  id uuid primary key default gen_random_uuid(),
  name text not null check (char_length(btrim(name)) between 1 and 80),
  role text not null check (char_length(btrim(role)) between 1 and 80),
  email text not null check (email ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' and char_length(email) <= 200),
  photo bytea check (photo is null or octet_length(photo) <= 200000),
  position integer not null default 0 check (position >= 0),
  updated_by uuid references team_members (id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index docs_team_order_idx on docs_team (position, created_at);

-- Row level security, as on every other table (links_and_security): only the server's own login reads these.
alter table docs_settings enable row level security;
alter table docs_sections enable row level security;
alter table docs_team enable row level security;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on docs_settings, docs_sections, docs_team from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on docs_settings, docs_sections, docs_team from authenticated;
  end if;
end
$$;
