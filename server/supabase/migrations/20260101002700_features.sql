-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Features that needed new columns. Every statement can be run again.

-- 1. A person who was invited but has not opened the invitation yet cannot be given work: they cannot see it, so it
--    would sit unseen. `invite_pending` is set when an invitation is sent and cleared the first time they get in.
alter table team_members add column if not exists invite_pending boolean not null default false;

-- 2. A manager's decision about a lake can be withdrawn. It stays in the history (who, when, why), and the lake goes
--    back to the decision before it, or to its measured state. `decision_stands` also changes: a decision no longer
--    stands once ANY reliable decrease was saved after it. Before, only the very latest comparison counted, so a later
--    "no change" comparison hid the decrease and the old decision came back.
alter table site_decisions add column if not exists revoked_at timestamptz;
alter table site_decisions add column if not exists revoked_by uuid references team_members (id);
alter table site_decisions add column if not exists revoke_reason text;
do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'revoke_is_complete' and conrelid = 'site_decisions'::regclass) then
    alter table site_decisions add constraint revoke_is_complete
      check ((revoked_at is null) = (revoked_by is null)) not valid;
  end if;
end
$$;

-- 2 (continued). The view, with the two changes above and nothing else.
create or replace view v_sites with (security_invoker = true) as
with decision as (
  select distinct on (site_id) * from site_decisions where revoked_at is null
  order by site_id, decided_at desc, id desc
), comparison as (
  select distinct on (site_id) * from comparisons order by site_id, saved_at desc, id desc
), open_reports as (
  select site_id, count(*) as n from v_reports
  where site_id is not null and not resolved and status in ('pending', 'under_review', 'verified')
  group by site_id
), shaped as (
  select
    s.*,
    coalesce(b.planned, 0) as planned_budget,
    d.status as decision_status,
    d.decided_at,
    c.id as latest_comparison_id,
    c.verdict as latest_verdict,
    c.reliable as latest_reliable,
    coalesce(o.n, 0) as open_reports,
    (d.id is not null
      and not exists (
        select 1 from comparisons later
        where later.site_id = s.id and later.saved_at > d.decided_at and later.verdict = 'decrease' and later.reliable
      )) as decision_stands
  from sites s
  left join site_budgets b on b.site_id = s.id
  left join decision d on d.site_id = s.id
  left join comparison c on c.site_id = s.id
  left join open_reports o on o.site_id = s.id
), with_status as (
  select
    shaped.*,
    case
      when decision_stands then decision_status
      when open_reports > 0 then 'reported_issue'
      when latest_comparison_id is not null and latest_verdict = 'decrease' then 'needs_review'
      when latest_comparison_id is not null and latest_reliable and latest_verdict <> 'not_reliable' then 'no_change'
      else base_status
    end as status
  from shaped
)
select
  with_status.*,
  -- The three groups the public map uses (siteGroup() in domain/status.js).
  case
    when status = 'no_change' then 'stable'
    when status in ('needs_review', 'reported_issue', 'confirmed') then 'attention'
    else 'neutral'
  end as public_group
from with_status;

-- 3. A meeting can be changed or cancelled. Reminders and invitations already skip a cancelled meeting.
alter table meetings add column if not exists cancelled_at timestamptz;
alter table meetings add column if not exists cancelled_by uuid references team_members (id);
alter table meetings add column if not exists cancel_reason text;

-- 4. A volunteer assignment says when and where to turn up.
alter table volunteer_assignments add column if not exists starts_at timestamptz;
alter table volunteer_assignments add column if not exists meeting_place text
  check (meeting_place is null or char_length(meeting_place) <= 200);

-- 5. A certificate can be withdrawn (a mistake, or a volunteer who should not have one). It keeps its code, and the
--    public verify page says it was revoked instead of confirming it.
alter table certificates drop constraint if exists certificates_status_check;
alter table certificates add constraint certificates_status_check check (status in ('pending', 'issued', 'revoked'));
alter table certificates add column if not exists revoked_at timestamptz;
alter table certificates add column if not exists revoked_by uuid references team_members (id);
alter table certificates add column if not exists revoke_reason text;

-- 6. Two more things an account can record: a person opening their invitation, and a volunteer erasing their account.
alter table account_events drop constraint account_events_action_check;
alter table account_events add constraint account_events_action_check check (action in
  ('added', 'sign_in_enabled', 'sign_in_disabled', 'role_changed', 'password_reset', 'invite_sent', 'deactivated',
   'manager_changed', 'volunteer_signed_up', 'volunteer_requested', 'volunteer_approved', 'volunteer_rejected',
   'volunteer_suspended', 'volunteer_reinstated', 'certificate_issued',
   'invite_accepted', 'account_erased', 'certificate_revoked'));
