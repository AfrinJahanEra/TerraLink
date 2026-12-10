-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- The team, and who may sign in (BACKEND_PLAN.md §1a, §2b). A Supabase Auth user alone is never enough: the API loads
-- this row by auth_user_id and refuses the request unless sign-in is on and the member is not deactivated.
create table team_members (
  id uuid primary key default gen_random_uuid(),
  -- The Supabase Auth user. No foreign key: the auth schema belongs to Supabase, and a member can exist before it.
  auth_user_id uuid unique,
  name text not null check (char_length(btrim(name)) >= 2),
  initials text not null check (char_length(initials) between 1 and 3),
  email text not null check (email = lower(btrim(email)) and email like '%_@_%'),
  job_title text not null check (job_title in
    ('Project Manager', 'Field Coordinator', 'Office Operator', 'GIS Analyst', 'Finance Officer')),
  app_role text check (app_role in ('admin', 'manager', 'coordinator')),
  can_sign_in boolean not null default false,
  deactivated_at timestamptz,
  added_by uuid references team_members (id),
  availability text not null default 'available' check (availability in ('available', 'limited', 'leave')),
  -- Most open tasks at once. The service sets it for coordinators only; the dialog allows 1 to 20.
  capacity integer check (capacity between 1 and 20),
  created_at timestamptz not null default now(),
  -- Signing in needs a role, and a deactivated member cannot sign in.
  constraint sign_in_needs_a_role check (not can_sign_in or app_role is not null),
  constraint deactivated_cannot_sign_in check (deactivated_at is null or not can_sign_in)
);
create unique index team_members_email_key on team_members (email);

-- What happened to an account, never edited: added, sign-in turned on or off, role changed, password reset, ...
create table account_events (
  id bigint generated always as identity primary key,
  member_id uuid not null references team_members (id),
  action text not null check (action in
    ('added', 'sign_in_enabled', 'sign_in_disabled', 'role_changed', 'password_reset', 'invite_sent', 'deactivated')),
  by_member_id uuid references team_members (id),
  at timestamptz not null default now(),
  detail jsonb
);
create index account_events_member_idx on account_events (member_id, at desc);

-- Drives the unread number on the notification bell.
create table user_inbox_state (
  member_id uuid primary key references team_members (id),
  last_opened_at timestamptz not null default now()
);
