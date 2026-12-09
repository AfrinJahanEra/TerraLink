-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Water bodies (BACKEND_PLAN.md §2, §2b).
create table sites (
  id text primary key check (id ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  name text not null check (char_length(btrim(name)) >= 2),
  name_bn text,
  location text not null check (char_length(btrim(location)) >= 2),
  type text not null check (type in ('lake', 'pond', 'canal', 'river', 'wetland')),
  authority text[] not null default '{}',
  osm_ref text,
  area_ha numeric(10, 2) not null check (area_ha >= 0.01),
  boundary geometry(Polygon, 4326) not null,
  center geometry(Point, 4326) not null,
  bbox jsonb not null,
  image_box jsonb,
  -- The status before any decision or measurement. The shown status is derived (decision > measurement > reports > this).
  base_status text not null check (base_status in
    ('needs_review', 'reported_issue', 'confirmed', 'inconclusive', 'no_change', 'insufficient_data')),
  review_note text,
  boundary_source text,
  boundary_verified boolean not null default false,
  is_custom boolean not null default false,
  baseline_media_id uuid references media (id),
  created_by uuid references team_members (id),
  created_at timestamptz not null default now()
);
create unique index sites_name_key on sites (lower(name));
create index sites_boundary_idx on sites using gist (boundary);

create table site_budgets (
  site_id text primary key references sites (id),
  planned numeric(12, 2) not null default 0 check (planned >= 0),
  updated_by uuid references team_members (id),
  updated_at timestamptz not null default now()
);

-- Edits to the plan, and money added when a top-up request is approved. expense_id is linked in a later migration.
create table site_budget_changes (
  id bigint generated always as identity primary key,
  site_id text not null references sites (id),
  kind text not null check (kind in ('plan_edit', 'topup_approved')),
  amount_before numeric(12, 2) not null,
  amount_after numeric(12, 2) not null,
  reason text,
  expense_id text,
  by_member_id uuid references team_members (id),
  at timestamptz not null default now()
);
create index site_budget_changes_site_idx on site_budget_changes (site_id, at desc);
