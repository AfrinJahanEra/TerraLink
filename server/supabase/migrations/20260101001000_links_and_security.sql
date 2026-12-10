-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Links that point at a table created later in the order, now that every table exists.
alter table sites add constraint sites_baseline_media_fk foreign key (baseline_media_id) references media (id);
alter table site_budget_changes add constraint site_budget_changes_expense_fk foreign key (expense_id) references expenses (id);
alter table task_budget_topups add constraint task_budget_topups_expense_fk foreign key (expense_id) references expenses (id);
alter table tasks add constraint tasks_satellite_detection_fk
  foreign key (satellite_detection_id) references satellite_waste_detections (id);
alter table tasks add constraint satellite_origin_needs_a_detection check (origin <> 'satellite_waste' or satellite_detection_id is not null);

-- Defence in depth (BACKEND_PLAN.md §1): the API is the only writer and connects with a role that bypasses row security.
-- Turning it on with no policies means the browser's own keys (anon, authenticated) can read and write nothing.
do $$
declare
  t record;
begin
  for t in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', t.tablename);
  end loop;
  -- Supabase grants new tables to its browser roles by default; take that away too. The roles do not exist on a plain Postgres.
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on all tables in schema public from anon';
    execute 'revoke all on all functions in schema public from anon';
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    execute 'revoke all on all tables in schema public from authenticated';
    execute 'revoke all on all functions in schema public from authenticated';
  end if;
end
$$;
