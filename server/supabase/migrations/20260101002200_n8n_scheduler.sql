-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- n8n is TerraLink's scheduler (n8n/README.md): at set times it starts jobs the worker already knows how to run. It signs
-- in as a login of its own that may do exactly one thing: call scheduler.start_job() with the name of one of the jobs
-- below. It cannot read or change a table, and cannot queue an email of its own. It cannot sign in until
-- `python -m app.db.scheduler_login` gives it a password, so no password is kept in git.
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'terralink_scheduler') then
    create role terralink_scheduler nologin noinherit;
  end if;
end
$$;
alter role terralink_scheduler set statement_timeout = '5s';

create schema if not exists scheduler;

create or replace function scheduler.start_job(job_type text)
returns bigint
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  found bigint;
begin
  if job_type is null or job_type not in (
    'remind_due_tasks',       -- 08:00 every day: tasks due tomorrow or overdue
    'remind_meetings',        -- 07:00 every day: today's meetings
    'weekly_digest',          -- Sunday 09:00: the week's summary for each manager
    'purge_unattached_media', -- 02:00 every night: photos never attached to a report
    'monthly_monitoring'      -- 1st of the month: the satellite check of every lake
  ) then
    raise exception 'Not a job n8n may start: %', coalesce(job_type, 'null') using errcode = '22023';
  end if;
  -- Started twice (n8n retried, or two schedules overlap): the waiting job is the answer, not a second one.
  perform pg_advisory_xact_lock(hashtext('scheduler.start_job:' || job_type));
  select id into found from jobs where type = job_type and status in ('queued', 'running') order by id limit 1;
  if found is null then
    insert into jobs (type) values (job_type) returning id into found;
  end if;
  return found;
end
$$;

revoke all on schema scheduler from public;
revoke all on all functions in schema scheduler from public;
grant usage on schema scheduler to terralink_scheduler;
grant execute on function scheduler.start_job(text) to terralink_scheduler;
revoke all on schema public from terralink_scheduler;

-- On Supabase, keep the browser's own keys away from the new schema too.
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on schema scheduler from anon';
    execute 'revoke all on all functions in schema scheduler from anon';
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    execute 'revoke all on schema scheduler from authenticated';
    execute 'revoke all on all functions in schema scheduler from authenticated';
  end if;
end
$$;

-- A resident's WhatsApp update, sent through n8n after the manager pressed Send, is kept in the same history as the
-- emails (the number itself is not: the row points at the report).
alter table notification_logs drop constraint notification_logs_channel_check;
alter table notification_logs add constraint notification_logs_channel_check
  check (channel in ('email', 'calendar', 'meet', 'discord', 'whatsapp'));
