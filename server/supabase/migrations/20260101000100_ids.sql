-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Readable ids the UI already shows: RPT-001, TL-001, EXP-001, MTG-001, CMP-001 (BACKEND_PLAN.md §2).
-- A counter row per prefix, bumped in the same transaction that inserts the record, so two people saving at once
-- never get the same id. This replaces withFreeId() in AppProvider.jsx, which only worked inside one browser.
create table id_counters (
  prefix text primary key check (prefix ~ '^[A-Z]{2,4}$'),
  last_value integer not null default 0 check (last_value >= 0)
);

create function next_id(p_prefix text) returns text
language plpgsql as $$
declare
  n integer;
begin
  insert into id_counters (prefix, last_value) values (p_prefix, 1)
  on conflict (prefix) do update set last_value = id_counters.last_value + 1
  returning last_value into n;
  -- Not lpad(): it would cut 1000 down to '100'. Pad short numbers to three digits, leave longer ones whole.
  return p_prefix || '-' || repeat('0', greatest(3 - length(n::text), 0)) || n::text;
end;
$$;
