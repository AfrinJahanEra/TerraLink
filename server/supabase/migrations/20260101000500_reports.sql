-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Community reports (BACKEND_PLAN.md §2, §2a). Residents never sign in, so a report can come from the web form or be
-- entered by staff for someone without a smartphone.
create table community_reports (
  id text primary key default next_id('RPT'),
  -- Set by the server from the pin (ST_Covers on the lake outline), not by the browser. Null = location-based report.
  site_id text references sites (id),
  category text not null check (category in
    ('waste_dumping', 'water_pollution', 'encroachment', 'water_level', 'other')),
  description text not null check (char_length(btrim(description)) >= 10),
  location geography(Point, 4326) not null,
  -- The day the resident saw it, in Dhaka time. Not after today (checked by the service, which knows the clock).
  observed_at date not null,
  status text not null default 'pending' check (status in ('pending', 'under_review', 'verified', 'rejected')),
  -- Shown to the manager only. The public map says "Reporter".
  reporter_name text,
  reporter_contact text,
  reporter_email text,
  submitted_via text not null default 'web' check (submitted_via in ('web', 'staff')),
  entered_by uuid references team_members (id),
  -- A staff entry may have no photo; such a report needs a completed field check before it can be verified.
  has_photo_evidence boolean not null default true,
  tracking_token_hash text unique,
  is_sample boolean not null default false,
  created_at timestamptz not null default now(),
  constraint staff_entry_names_the_staff_member check ((submitted_via = 'staff') = (entered_by is not null)),
  constraint web_report_has_photo_evidence check (submitted_via = 'staff' or has_photo_evidence)
);
create index community_reports_site_idx on community_reports (site_id, status);
create index community_reports_status_idx on community_reports (status, created_at desc);
create index community_reports_location_idx on community_reports using gist (location);

create table report_history (
  id bigint generated always as identity primary key,
  report_id text not null references community_reports (id),
  status text not null check (status in ('pending', 'under_review', 'verified', 'rejected')),
  by_member_id uuid references team_members (id),
  at timestamptz not null default now(),
  -- A rejection must say why; the service requires at least 5 characters, this is the last line of defence.
  note text,
  constraint rejection_has_a_note check (status <> 'rejected' or char_length(btrim(coalesce(note, ''))) >= 5)
);
create index report_history_report_idx on report_history (report_id, at);
