-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Who a field coordinator reports to (BACKEND_PLAN.md §4d). The admin sets it. Empty means every manager sees them,
-- so a team with one manager needs no setup.
alter table team_members add column manager_id uuid references team_members (id);
alter table team_members add constraint not_their_own_manager check (manager_id <> id);
create index team_members_manager_idx on team_members (manager_id) where manager_id is not null;

alter table account_events drop constraint account_events_action_check;
alter table account_events add constraint account_events_action_check check (action in
  ('added', 'sign_in_enabled', 'sign_in_disabled', 'role_changed', 'password_reset', 'invite_sent', 'deactivated',
   'manager_changed'));
