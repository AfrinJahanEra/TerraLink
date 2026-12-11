-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Phase 7 AI Assistant read-only schema & row filters (BACKEND_PLAN.md §4d).
-- Enforces role-scoped access inside Postgres so neither the model nor any generated SQL can read
-- base tables, secrets, or another role's data.

create schema if not exists assistant_internal;
create schema if not exists assistant;

-- Written by the API's own connection before each assistant query and deleted immediately after.
-- The assistant login cannot read or write this table, so a query can never spoof its identity.
create table assistant_internal.session_context (
  backend_pid integer primary key,
  member_id uuid not null references public.team_members (id) on delete cascade,
  app_role text not null check (app_role in ('admin', 'manager', 'coordinator')),
  expires_at timestamptz not null
);

-- Lookup the active caller for the current Postgres backend connection.
create or replace function assistant_internal.caller()
returns table (member_id uuid, app_role text)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  select sc.member_id, sc.app_role
  from assistant_internal.session_context sc
  where sc.backend_pid = pg_backend_pid()
    and sc.expires_at > now();
$$;

-- 1. Members (no auth_user_id).
--    Admin: everyone. Manager: self + field coordinators whose manager_id is self or null. Coordinator: self.
create or replace function assistant_internal.fn_members()
returns table (
  id uuid,
  name text,
  initials text,
  email text,
  job_title text,
  app_role text,
  can_sign_in boolean,
  deactivated boolean,
  availability text,
  capacity integer,
  manager_id uuid
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select m.id, m.name, m.initials, m.email, m.job_title, m.app_role, m.can_sign_in,
         (m.deactivated_at is not null) as deactivated, m.availability, m.capacity, m.manager_id
  from public.team_members m
  cross join me
  where me.app_role = 'admin'
     or (me.app_role = 'manager'
         and (m.id = me.member_id
              or (m.app_role = 'coordinator' and (m.manager_id is null or m.manager_id = me.member_id))))
     or (me.app_role = 'coordinator' and m.id = me.member_id);
$$;

-- 2. Account events: admin only.
create or replace function assistant_internal.fn_account_events()
returns table (
  id bigint,
  member_id uuid,
  member_name text,
  action text,
  actor_name text,
  at timestamptz
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select e.id, e.member_id, m.name as member_name, e.action, a.name as actor_name, e.at
  from public.account_events e
  join public.team_members m on m.id = e.member_id
  left join public.team_members a on a.id = e.by_member_id
  cross join me
  where me.app_role = 'admin';
$$;

-- 3. Sites: manager sees all; coordinator sees sites of their own tasks; admin sees none.
create or replace function assistant_internal.fn_sites()
returns table (
  id text,
  name text,
  location text,
  type text,
  area_ha double precision,
  status text,
  public_group text,
  open_reports integer,
  review_note text
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select s.id, s.name, s.location, s.type, s.area_ha::float8 as area_ha,
         s.status, s.public_group, s.open_reports::int as open_reports, s.review_note
  from public.v_sites s
  cross join me
  where me.app_role = 'manager'
     or (me.app_role = 'coordinator'
         and exists (select 1 from public.tasks t where t.site_id = s.id and t.assignee_id = me.member_id));
$$;

-- 4. Site budgets: manager only.
create or replace function assistant_internal.fn_site_budgets()
returns table (
  site_id text,
  site_name text,
  location text,
  planned numeric(12, 2),
  actual numeric(12, 2),
  remaining numeric(12, 2),
  over_budget boolean,
  task_count bigint
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select b.site_id, b.name as site_name, b.location, b.planned, b.actual, b.remaining, b.over_budget, b.task_count
  from public.v_site_budgets b
  cross join me
  where me.app_role = 'manager';
$$;

-- 5. Tasks: manager sees all; coordinator sees tasks assigned to them; admin sees none.
create or replace function assistant_internal.fn_tasks()
returns table (
  id text,
  title text,
  site_id text,
  site_name text,
  report_id text,
  origin text,
  assignee_id uuid,
  assignee_name text,
  due_date date,
  priority text,
  status text,
  overdue boolean,
  estimated_cost numeric(12, 2),
  budget numeric(12, 2),
  actual_cost numeric(12, 2),
  remaining_budget numeric(12, 2),
  completed_at timestamptz,
  created_at timestamptz
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select t.id, t.title, t.site_id, s.name as site_name, t.report_id, t.origin,
         t.assignee_id, a.name as assignee_name, t.due_date, t.priority, t.status, t.overdue,
         t.estimated_cost, t.budget, t.actual_cost, t.remaining_budget, t.completed_at, t.created_at
  from public.v_tasks t
  join public.sites s on s.id = t.site_id
  left join public.team_members a on a.id = t.assignee_id
  cross join me
  where me.app_role = 'manager'
     or (me.app_role = 'coordinator' and t.assignee_id = me.member_id);
$$;

-- 6. Expenses: manager sees all; coordinator sees expenses on their own tasks; admin sees none.
create or replace function assistant_internal.fn_expenses()
returns table (
  id text,
  task_id text,
  site_id text,
  site_name text,
  category text,
  amount numeric(12, 2),
  expense_date date,
  description text,
  approval_status text,
  auto_approved boolean,
  topup_amount numeric(12, 2),
  created_at timestamptz
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select e.id, e.task_id, e.site_id, s.name as site_name, e.category, e.amount, e.date as expense_date,
         e.description, e.approval_status, e.auto_approved, e.topup_amount, e.created_at
  from public.expenses e
  join public.sites s on s.id = e.site_id
  left join public.tasks t on t.id = e.task_id
  cross join me
  where me.app_role = 'manager'
     or (me.app_role = 'coordinator' and (t.assignee_id = me.member_id or e.created_by = me.member_id));
$$;

-- 7. Community reports (no tracking_token_hash).
--    Manager: all with reporter details. Coordinator: linked to own tasks only, reporter details nulled.
create or replace function assistant_internal.fn_reports()
returns table (
  id text,
  site_id text,
  site_name text,
  category text,
  description text,
  observed_at date,
  status text,
  stage text,
  resolved boolean,
  submitted_via text,
  reporter_name text,
  reporter_email text,
  reporter_contact text,
  created_at timestamptz
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select r.id, r.site_id, s.name as site_name, r.category, r.description, r.observed_at,
         r.status, r.stage, r.resolved, r.submitted_via,
         case when me.app_role = 'manager' then r.reporter_name else null end as reporter_name,
         case when me.app_role = 'manager' then r.reporter_email else null end as reporter_email,
         case when me.app_role = 'manager' then r.reporter_contact else null end as reporter_contact,
         r.created_at
  from public.v_reports r
  left join public.sites s on s.id = r.site_id
  cross join me
  where me.app_role = 'manager'
     or (me.app_role = 'coordinator'
         and exists (select 1 from public.tasks t where t.report_id = r.id and t.assignee_id = me.member_id));
$$;

-- 8. Meetings: manager sees all; coordinator sees ones they attend; admin sees none.
create or replace function assistant_internal.fn_meetings()
returns table (
  id text,
  title text,
  meeting_date date,
  start_time time,
  duration_minutes integer,
  site_id text,
  task_id text,
  status text,
  created_at timestamptz
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select mt.id, mt.title, mt.date as meeting_date, mt.start_time, mt.duration_minutes,
         mt.site_id, mt.task_id, mt.status, mt.created_at
  from public.meetings mt
  cross join me
  where me.app_role = 'manager'
     or (me.app_role = 'coordinator'
         and exists (select 1 from public.meeting_attendees a
                     where a.meeting_id = mt.id and a.member_id = me.member_id));
$$;

-- 9. Satellite comparisons: manager only.
create or replace function assistant_internal.fn_comparisons()
returns table (
  id text,
  site_id text,
  site_name text,
  delta_m2 double precision,
  percent real,
  uncertainty_m2 double precision,
  verdict text,
  reliable boolean,
  season_gap_days integer,
  saved_at timestamptz
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select c.id, c.site_id, s.name as site_name, c.delta_m2::float8 as delta_m2, c.percent,
         c.uncertainty_m2::float8 as uncertainty_m2, c.verdict, c.reliable, c.season_gap_days, c.saved_at
  from public.comparisons c
  join public.sites s on s.id = c.site_id
  cross join me
  where me.app_role = 'manager';
$$;

-- 10. Satellite waste findings: manager only.
create or replace function assistant_internal.fn_satellite_waste()
returns table (
  id uuid,
  site_id text,
  site_name text,
  waste_class text,
  area_m2 double precision,
  pixel_count integer,
  mean_prob real,
  status text,
  task_id text,
  created_at timestamptz
)
language sql
stable
security definer
set search_path = public, assistant_internal
as $$
  with me as (select * from assistant_internal.caller())
  select d.id, d.site_id, s.name as site_name, d.class as waste_class, d.area_m2::float8 as area_m2,
         d.pixel_count, d.mean_prob, d.status, d.task_id, d.created_at
  from public.satellite_waste_detections d
  join public.sites s on s.id = d.site_id
  cross join me
  where me.app_role = 'manager';
$$;

-- Public-to-assistant views over the SECURITY DEFINER functions.
create or replace view assistant.members as select * from assistant_internal.fn_members();
create or replace view assistant.account_events as select * from assistant_internal.fn_account_events();
create or replace view assistant.sites as select * from assistant_internal.fn_sites();
create or replace view assistant.site_budgets as select * from assistant_internal.fn_site_budgets();
create or replace view assistant.tasks as select * from assistant_internal.fn_tasks();
create or replace view assistant.expenses as select * from assistant_internal.fn_expenses();
create or replace view assistant.reports as select * from assistant_internal.fn_reports();
create or replace view assistant.meetings as select * from assistant_internal.fn_meetings();
create or replace view assistant.comparisons as select * from assistant_internal.fn_comparisons();
create or replace view assistant.satellite_waste as select * from assistant_internal.fn_satellite_waste();

-- Lock down permissions: terralink_assistant may ONLY select from assistant.* views.
revoke all on schema public from terralink_assistant;
revoke all on schema assistant_internal from public, terralink_assistant;
revoke all on all tables in schema assistant_internal from public, terralink_assistant;
revoke all on all functions in schema assistant_internal from public;

grant usage on schema assistant to terralink_assistant;
grant select on all tables in schema assistant to terralink_assistant;
grant execute on function
  assistant_internal.fn_members(),
  assistant_internal.fn_account_events(),
  assistant_internal.fn_sites(),
  assistant_internal.fn_site_budgets(),
  assistant_internal.fn_tasks(),
  assistant_internal.fn_expenses(),
  assistant_internal.fn_reports(),
  assistant_internal.fn_meetings(),
  assistant_internal.fn_comparisons(),
  assistant_internal.fn_satellite_waste()
to terralink_assistant;

-- Keep browser roles out of both schemas.
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on schema assistant, assistant_internal from anon';
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    execute 'revoke all on schema assistant, assistant_internal from authenticated';
  end if;
end
$$;
