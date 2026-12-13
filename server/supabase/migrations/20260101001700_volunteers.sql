-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Volunteers (docs/VOLUNTEERS.md). A volunteer signs up, fills a form, and asks the admin to approve them. Once
-- approved, the project manager can assign them to a lake they said they are available or interested to work at, and
-- the admin issues certificates for the tasks they contributed to.
--
-- Volunteers are rows of team_members with the role `volunteer`, so sign-in, deactivation and the account history work
-- as for everyone else. Everything specific to them lives in the tables below.

alter table team_members drop constraint team_members_job_title_check;
alter table team_members add constraint team_members_job_title_check check (job_title in
  ('Project Manager', 'Field Coordinator', 'Office Operator', 'GIS Analyst', 'Finance Officer', 'Volunteer'));
alter table team_members drop constraint team_members_app_role_check;
alter table team_members add constraint team_members_app_role_check check (app_role in
  ('admin', 'manager', 'coordinator', 'volunteer'));
-- A volunteer is never also staff: the role and the title always go together.
alter table team_members add constraint volunteer_title_matches_role check ((app_role = 'volunteer') = (job_title = 'Volunteer'));

alter table account_events drop constraint account_events_action_check;
alter table account_events add constraint account_events_action_check check (action in
  ('added', 'sign_in_enabled', 'sign_in_disabled', 'role_changed', 'password_reset', 'invite_sent', 'deactivated',
   'manager_changed', 'volunteer_signed_up', 'volunteer_requested', 'volunteer_approved', 'volunteer_rejected',
   'volunteer_suspended', 'volunteer_reinstated', 'certificate_issued'));

-- The form. `status` is where the volunteer is in the process:
--   draft     signed up, has not asked yet (or has not finished the form)
--   pending   asked, waiting for the admin
--   approved  added to the system by the admin
--   rejected  the admin said no, with a note; the volunteer can edit and ask again
--   suspended the admin stopped their access
create table volunteer_profiles (
  member_id uuid primary key references team_members (id) on delete cascade,
  phone text check (phone is null or char_length(btrim(phone)) between 6 and 30),
  district text check (district is null or char_length(btrim(district)) between 2 and 80),
  area text check (area is null or char_length(btrim(area)) between 2 and 120),
  -- Null until they answer "have you volunteered before?". `false` (no experience) is a valid answer.
  has_experience boolean,
  experience text check (experience is null or char_length(experience) <= 2000),
  status text not null default 'draft' check (status in ('draft', 'pending', 'approved', 'rejected', 'suspended')),
  requested_at timestamptz,
  reviewed_by uuid references team_members (id),
  reviewed_at timestamptz,
  review_note text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index volunteer_profiles_status_idx on volunteer_profiles (status);

-- Where they can or want to work. They add and remove these at any time, also after they are approved.
create table volunteer_sites (
  member_id uuid not null references team_members (id) on delete cascade,
  site_id text not null references sites (id),
  kind text not null check (kind in ('available', 'interested')),
  note text check (note is null or char_length(note) <= 300),
  created_at timestamptz not null default now(),
  primary key (member_id, site_id)
);
create index volunteer_sites_site_idx on volunteer_sites (site_id);

-- Each time they asked, with the form exactly as it was then, so a later edit never changes what the admin reviewed.
create table volunteer_requests (
  id bigint generated always as identity primary key,
  member_id uuid not null references team_members (id) on delete cascade,
  snapshot jsonb not null,
  submitted_at timestamptz not null default now(),
  decision text not null default 'pending' check (decision in ('pending', 'approved', 'rejected')),
  decided_by uuid references team_members (id),
  decided_at timestamptz,
  note text
);
create index volunteer_requests_member_idx on volunteer_requests (member_id, submitted_at desc);
-- One open request per volunteer.
create unique index volunteer_requests_one_open on volunteer_requests (member_id) where decision = 'pending';

-- The project manager puts a volunteer on a lake, optionally on one task there. The manager confirms afterwards
-- whether the volunteer contributed; only a contributed task counts towards certificates.
create table volunteer_assignments (
  id bigint generated always as identity primary key,
  volunteer_id uuid not null references team_members (id),
  site_id text not null references sites (id),
  task_id text references tasks (id),
  assigned_by uuid not null references team_members (id),
  note text check (note is null or char_length(note) <= 500),
  status text not null default 'offered' check (status in ('offered', 'accepted', 'declined', 'completed', 'cancelled')),
  contributed boolean,
  created_at timestamptz not null default now(),
  responded_at timestamptz,
  completed_at timestamptz,
  completed_by uuid references team_members (id),
  constraint contributed_only_when_completed check (contributed is null or status = 'completed'),
  constraint completed_says_if_contributed check (status <> 'completed' or contributed is not null)
);
create index volunteer_assignments_volunteer_idx on volunteer_assignments (volunteer_id, created_at desc);
create index volunteer_assignments_site_idx on volunteer_assignments (site_id);
-- The same volunteer is not offered the same task twice while it is still open.
create unique index volunteer_assignments_one_open_task on volunteer_assignments (volunteer_id, task_id)
  where task_id is not null and status in ('offered', 'accepted');

-- Certificates. One for each task a volunteer contributed to, and one more when the count reaches a milestone. Both
-- start `pending`; the admin issues them, which gives them a code anyone can check on the public verify page.
create table certificates (
  id bigint generated always as identity primary key,
  volunteer_id uuid not null references team_members (id),
  kind text not null check (kind in ('contribution', 'milestone')),
  assignment_id bigint references volunteer_assignments (id),
  -- How many tasks the volunteer had contributed to when this was made.
  tasks_count integer not null check (tasks_count >= 1),
  title text not null,
  status text not null default 'pending' check (status in ('pending', 'issued')),
  code text unique,
  issued_by uuid references team_members (id),
  issued_at timestamptz,
  created_at timestamptz not null default now(),
  constraint issued_has_a_code check (status = 'pending' or (code is not null and issued_at is not null)),
  constraint contribution_has_an_assignment check (kind <> 'contribution' or assignment_id is not null)
);
create index certificates_volunteer_idx on certificates (volunteer_id, created_at desc);
create unique index certificates_one_per_assignment on certificates (assignment_id) where kind = 'contribution';
create unique index certificates_one_per_milestone on certificates (volunteer_id, tasks_count) where kind = 'milestone';

-- Row level security, as on every other table (links_and_security): only the server's own login reads these.
alter table volunteer_profiles enable row level security;
alter table volunteer_sites enable row level security;
alter table volunteer_requests enable row level security;
alter table volunteer_assignments enable row level security;
alter table certificates enable row level security;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on volunteer_profiles, volunteer_sites, volunteer_requests, volunteer_assignments, certificates from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on volunteer_profiles, volunteer_sites, volunteer_requests, volunteer_assignments, certificates from authenticated;
  end if;
end
$$;
