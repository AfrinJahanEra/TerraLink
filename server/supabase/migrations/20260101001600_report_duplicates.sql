-- Duplicate reports (docs: the "same problem?" step of the report form).
--
-- A resident whose photo shows a problem already reported nearby can add the photo to that report instead of opening a
-- new one. They become a follower: their own tracking token follows the existing report, and their contact details are
-- kept for the "fixed" update. What they wrote is kept too, so the report shows every resident's description. A manager
-- can also merge a report into another one later: its reporter becomes a follower, with the report's description.

create table report_followers (
  id bigint generated always as identity primary key,
  report_id text not null references community_reports (id) on delete cascade,
  tracking_token_hash text unique,
  name text,
  contact text,
  email text,
  description text,
  -- When this resident reported it: for a merged report, when that report was sent.
  created_at timestamptz not null default now()
);
create index report_followers_report_idx on report_followers (report_id);

-- The resident said "this is a different problem" although an open report was close by: a hint for the manager.
alter table community_reports add column possible_duplicate_of text references community_reports (id) on delete set null;
-- Merged into another report by a manager. Its status becomes rejected (so it leaves every list and count) and its
-- photos and tracking move to the report it was merged into.
alter table community_reports add column merged_into text references community_reports (id);
alter table community_reports add constraint not_merged_into_itself check (merged_into is distinct from id);

-- Same defence in depth as every other table (20260101001000_links_and_security.sql).
alter table report_followers enable row level security;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on report_followers from anon';
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    execute 'revoke all on report_followers from authenticated';
  end if;
end
$$;
