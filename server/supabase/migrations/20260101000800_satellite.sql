-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Satellite scenes, measurements, saved comparisons, the manager's decisions, and the waste findings (BACKEND_PLAN.md §2, §4).
create table satellite_scenes (
  id uuid primary key default gen_random_uuid(),
  site_id text not null references sites (id),
  -- The scene's id in the Earth Search catalogue.
  stac_id text not null,
  captured_at timestamptz not null,
  cloud_cover real check (cloud_cover between 0 and 100),
  -- Reflectance offset detected for this scene (0 or -0.1); the waste scan reuses it so both read the same image.
  reflectance_offset real not null default 0,
  properties jsonb,
  created_at timestamptz not null default now(),
  unique (site_id, stac_id)
);

-- One water measurement of one lake in one scene: every field of observe() in the browser today.
create table satellite_observations (
  id uuid primary key default gen_random_uuid(),
  site_id text not null references sites (id),
  scene_id uuid not null references satellite_scenes (id),
  method text not null,
  water_area_m2 numeric(14, 1),
  uncertainty_m2 numeric(14, 1),
  valid_percent real check (valid_percent between 0 and 100),
  quality text not null,
  -- A third estimate from Dynamic World (phase 5b); null until then.
  dw_water_area_m2 numeric(14, 1),
  rgb_media_id uuid references media (id),
  mask_media_id uuid references media (id),
  -- Share of usable lake pixels per waste class, plus the model version; null until the scan has run.
  waste_summary jsonb,
  result jsonb not null,
  created_by uuid references team_members (id),
  created_at timestamptz not null default now(),
  unique (site_id, scene_id, method)
);

create table comparisons (
  id text primary key default next_id('CMP'),
  site_id text not null references sites (id),
  earlier_obs uuid not null references satellite_observations (id),
  later_obs uuid not null references satellite_observations (id),
  delta_m2 numeric(14, 1) not null,
  percent real,
  uncertainty_m2 numeric(14, 1) not null,
  verdict text not null,
  reliable boolean not null,
  season_gap_days integer,
  warnings jsonb not null default '[]',
  saved_by uuid references team_members (id),
  saved_at timestamptz not null default now(),
  constraint two_different_observations check (earlier_obs <> later_obs)
);
create index comparisons_site_idx on comparisons (site_id, saved_at desc);

-- Append-only; the current decision is the latest row. The panel offers only these three outcomes.
create table site_decisions (
  id bigint generated always as identity primary key,
  site_id text not null references sites (id),
  status text not null check (status in ('needs_review', 'confirmed', 'inconclusive')),
  reason text not null check (char_length(btrim(reason)) >= 1),
  decided_by uuid not null references team_members (id),
  decided_at timestamptz not null default now(),
  -- The latest saved comparison when the decision was made; a newer comparison supersedes it (BACKEND_PLAN.md §2a).
  comparison_id text references comparisons (id)
);
create index site_decisions_site_idx on site_decisions (site_id, decided_at desc);

-- Findings of the satellite waste model (§4c). Leads for the manager, never automatic status changes.
create table satellite_waste_detections (
  id uuid primary key default gen_random_uuid(),
  site_id text not null references sites (id),
  observation_id uuid not null references satellite_observations (id),
  class text not null check (class in ('debris', 'floating_vegetation', 'oil')),
  geometry geometry(Polygon, 4326) not null,
  area_m2 numeric(12, 1) not null check (area_m2 > 0),
  pixel_count integer not null check (pixel_count >= 1),
  mean_prob real not null check (mean_prob between 0 and 1),
  max_prob real not null check (max_prob between 0 and 1),
  model_version text not null,
  status text not null default 'new' check (status in ('new', 'confirmed', 'dismissed')),
  reviewed_by uuid references team_members (id),
  reviewed_at timestamptz,
  review_note text,
  task_id text references tasks (id),
  created_at timestamptz not null default now(),
  constraint reviewed_means_a_reviewer check ((status = 'new') = (reviewed_by is null and reviewed_at is null)),
  constraint dismissal_has_a_note check (status <> 'dismissed' or char_length(btrim(coalesce(review_note, ''))) >= 1),
  constraint mean_not_above_max check (mean_prob <= max_prob)
);
create index satellite_waste_site_idx on satellite_waste_detections (site_id, status);
create index satellite_waste_geometry_idx on satellite_waste_detections using gist (geometry);
