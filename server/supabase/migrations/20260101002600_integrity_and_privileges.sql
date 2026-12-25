-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Integrity and privilege hardening found in the audit. Nothing here changes what the app does with good data; it makes
-- bad data (NaN, impossible dates, a lake counted twice) and forgotten grants impossible to create in the first place.
--
-- Safe to run again, and safe on a database that already holds data:
--   * Every CHECK and foreign key is added NOT VALID: it is enforced for every new or changed row, and the old rows are
--     not rescanned, so one old oddity cannot make the migration fail.
--   * Every unique index is created only when no duplicate exists yet, and says so (a NOTICE) when it is skipped.

create or replace function pg_temp.ensure_constraint(tbl regclass, cname text, definition text) returns void
language plpgsql as $$
begin
  if not exists (select 1 from pg_constraint where conname = cname and conrelid = tbl) then
    execute format('alter table %s add constraint %I %s', tbl, cname, definition);
  end if;
end
$$;

create or replace function pg_temp.ensure_unique_index(iname text, tbl regclass, columns text, predicate text, dup_sql text)
returns void language plpgsql as $$
declare
  has_duplicates boolean;
begin
  if to_regclass(iname) is not null then
    return;
  end if;
  execute format('select exists (%s)', dup_sql) into has_duplicates;
  if has_duplicates then
    raise notice 'Skipped unique index %: the table already holds duplicates. Clean them up, then create it by hand.', iname;
  else
    execute format('create unique index %I on %s (%s)%s', iname, tbl, columns,
                   case when predicate = '' then '' else ' where ' || predicate end);
  end if;
end
$$;

-- 1. Numbers. Postgres numeric stores NaN, and NaN is "greater than" every number, so `amount > 0` and `planned >= 0`
--    pass it, and one NaN poisons every sum() in the budget views. Amounts also stop at one billion, well inside the
--    numeric(12, 2) column, so an absurd amount is refused instead of failing with an overflow.
select pg_temp.ensure_constraint('expenses', 'expenses_amount_sane',
  $c$check (amount <> 'NaN' and amount <= 1000000000) not valid$c$);
select pg_temp.ensure_constraint('expenses', 'expenses_topup_sane',
  $c$check (topup_amount is null or (topup_amount <> 'NaN' and topup_amount <= 1000000000)) not valid$c$);
select pg_temp.ensure_constraint('expenses', 'expenses_lake_added_sane',
  $c$check (lake_budget_added is null or lake_budget_added <> 'NaN') not valid$c$);
select pg_temp.ensure_constraint('tasks', 'tasks_estimate_sane',
  $c$check (estimated_cost <> 'NaN' and estimated_cost <= 1000000000) not valid$c$);
select pg_temp.ensure_constraint('site_budgets', 'site_budgets_planned_sane',
  $c$check (planned <> 'NaN' and planned <= 1000000000) not valid$c$);
select pg_temp.ensure_constraint('site_budget_changes', 'site_budget_changes_amounts_sane',
  $c$check (amount_before <> 'NaN' and amount_after <> 'NaN') not valid$c$);
select pg_temp.ensure_constraint('task_budget_topups', 'task_budget_topups_amount_sane',
  $c$check (amount <> 'NaN' and amount <= 1000000000) not valid$c$);
select pg_temp.ensure_constraint('sites', 'sites_area_sane', $c$check (area_ha <> 'NaN') not valid$c$);
select pg_temp.ensure_constraint('comparisons', 'comparisons_numbers_sane',
  $c$check (delta_m2 <> 'NaN' and uncertainty_m2 <> 'NaN' and (percent is null or percent <> 'NaN')) not valid$c$);

-- 2. Dates people type. A sighting dated 1950 or a deadline in the year 9999 is a typo, not a record.
select pg_temp.ensure_constraint('community_reports', 'community_reports_observed_sane',
  $c$check (observed_at between date '2000-01-01' and date '2100-12-31') not valid$c$);
select pg_temp.ensure_constraint('tasks', 'tasks_due_sane',
  $c$check (due_date is null or due_date between date '2000-01-01' and date '2100-12-31') not valid$c$);
select pg_temp.ensure_constraint('expenses', 'expenses_date_sane',
  $c$check ("date" between date '2000-01-01' and date '2100-12-31') not valid$c$);
select pg_temp.ensure_constraint('meetings', 'meetings_date_sane',
  $c$check ("date" between date '2000-01-01' and date '2100-12-31') not valid$c$);

-- 3. A before photo and an after photo must be two different photos.
select pg_temp.ensure_constraint('cleanup_checks', 'cleanup_checks_two_photos',
  $c$check (before_media_id is null or after_media_id is null or before_media_id <> after_media_id) not valid$c$);

-- 4. A volunteer has the Volunteer title, and only a volunteer does. The older check used `=` between two booleans, which
--    is NULL (so it passes) when the role is empty: a member with the Volunteer title and no role got through.
select pg_temp.ensure_constraint('team_members', 'volunteer_title_matches_role_strict',
  $c$check ((app_role is not distinct from 'volunteer') = (job_title is not distinct from 'Volunteer')) not valid$c$);

-- 5. Records that name a task and a lake must name the lake the task is at. Otherwise an expense booked to lake B for a
--    task at lake A counts under both lakes in the budget views. (A NULL task id, a lake-level expense, is not checked.)
create unique index if not exists tasks_id_site_key on tasks (id, site_id);
select pg_temp.ensure_constraint('expenses', 'expenses_task_site_fk',
  $c$foreign key (task_id, site_id) references tasks (id, site_id) not valid$c$);
select pg_temp.ensure_constraint('volunteer_assignments', 'volunteer_assignments_task_site_fk',
  $c$foreign key (task_id, site_id) references tasks (id, site_id) not valid$c$);

-- 6. Nothing is counted twice.
--    * Saving the same pair of images twice made two comparisons, and the later one could flip a lake back to "needs
--      review" with identical evidence.
select pg_temp.ensure_unique_index('comparisons_pair_key', 'comparisons', 'earlier_obs, later_obs', '',
  'select 1 from comparisons group by earlier_obs, later_obs having count(*) > 1');
--    * One satellite finding becomes at most one task.
select pg_temp.ensure_unique_index('tasks_one_per_detection', 'tasks', 'satellite_detection_id',
  'satellite_detection_id is not null',
  'select 1 from tasks where satellite_detection_id is not null group by satellite_detection_id having count(*) > 1');
--    * A volunteer is not offered the same lake twice while an offer is open (the task-level rule already exists).
select pg_temp.ensure_unique_index('volunteer_assignments_one_open_lake', 'volunteer_assignments', 'volunteer_id, site_id',
  $p$task_id is null and status in ('offered', 'accepted')$p$,
  $d$select 1 from volunteer_assignments where task_id is null and status in ('offered', 'accepted')
     group by volunteer_id, site_id having count(*) > 1$d$);

-- 7. Indexes on the foreign keys the app joins on (each is used by a view, a repository or the assistant).
create index if not exists comparisons_earlier_idx on comparisons (earlier_obs);
create index if not exists comparisons_later_idx on comparisons (later_obs);
create index if not exists satellite_observations_scene_idx on satellite_observations (scene_id);
create index if not exists satellite_waste_observation_idx on satellite_waste_detections (observation_id);
create index if not exists satellite_waste_task_idx on satellite_waste_detections (task_id) where task_id is not null;
create index if not exists tasks_detection_idx on tasks (satellite_detection_id) where satellite_detection_id is not null;
create index if not exists site_decisions_comparison_idx on site_decisions (comparison_id) where comparison_id is not null;
create index if not exists meeting_attendees_member_idx on meeting_attendees (member_id);
create index if not exists meetings_organizer_idx on meetings (organizer_id);
create index if not exists expenses_receipt_idx on expenses (receipt_media_id) where receipt_media_id is not null;
create index if not exists media_sha256_idx on media (sha256);

-- 8. Privileges. The API connects as the owner, so these tables are never meant to be reached through Supabase's own
--    REST layer (PostgREST). Row level security with no policy already answers "nothing" to anon and authenticated, but
--    it was enabled table by table, and Supabase's default privileges grant every NEW table to those roles.
--
--    8a. What exists today: the identity sequences and the id counter function (the older migrations revoked only the
--    tables).
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on all tables in schema public from anon;
    revoke all on all sequences in schema public from anon;
    revoke execute on function public.next_id(text) from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on all tables in schema public from authenticated;
    revoke all on all sequences in schema public from authenticated;
    revoke execute on function public.next_id(text) from authenticated;
  end if;
  revoke execute on function public.next_id(text) from public;
end
$$;

--    8b. What is created later: from now on a table, sequence or function added to `public` is not reachable by anon or
--    authenticated unless someone grants it on purpose. Changing another role's default privileges needs the right to
--    do so; if the migration role lacks it, this part is skipped with a notice and the project owner can run it once
--    (docs/DEPLOY.md, "Privileges"). It is its own block so a refusal here cannot undo 8a.
do $$
declare
  owner_name text;
  grantee text;
begin
  for owner_name in select rolname from pg_roles where rolname in ('postgres', 'supabase_admin') loop
    for grantee in select rolname from pg_roles where rolname in ('anon', 'authenticated') loop
      execute format('alter default privileges for role %I in schema public revoke all on tables from %I', owner_name, grantee);
      execute format('alter default privileges for role %I in schema public revoke all on sequences from %I', owner_name, grantee);
      execute format('alter default privileges for role %I in schema public revoke all on functions from %I', owner_name, grantee);
    end loop;
  end loop;
exception when insufficient_privilege then
  raise notice 'Could not change default privileges (insufficient privilege). See docs/DEPLOY.md, "Privileges".';
end
$$;
