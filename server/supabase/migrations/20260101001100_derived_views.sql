-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Derived state (BACKEND_PLAN.md §2): what domain/siteState.js and domain/budget.js compute in the browser today, once,
-- in SQL, so the API, the Discord bot, the PDF reports and the assistant all say the same thing about a task or a lake.
-- tests/db/test_derived_views.py runs the real JavaScript beside these views on the same data and compares the answers.
-- "Today" is the Asia/Dhaka calendar date everywhere (BACKEND_PLAN.md §2a).

-- A task's money: the estimate plus approved top-ups is its budget; accepted expenses are its actual cost.
create view v_tasks with (security_invoker = true) as
select
  t.*,
  coalesce(tp.extra, 0) as extra_budget,
  t.estimated_cost + coalesce(tp.extra, 0) as budget,
  coalesce(ex.actual, 0) as actual_cost,
  coalesce(ex.pending, 0) as pending_cost,
  t.estimated_cost + coalesce(tp.extra, 0) - coalesce(ex.actual, 0) as remaining_budget,
  (t.due_date is not null
    and t.status not in ('completed', 'cancelled')
    and t.due_date < (now() at time zone 'Asia/Dhaka')::date) as overdue
from tasks t
left join (
  select task_id, sum(amount) as extra from task_budget_topups group by task_id
) tp on tp.task_id = t.id
left join (
  select task_id,
         sum(amount) filter (where approval_status = 'approved') as actual,
         sum(amount) filter (where approval_status = 'pending') as pending
  from expenses where task_id is not null group by task_id
) ex on ex.task_id = t.id;

-- A report is resolved once a task opened from it is completed with the outcome "resolved". `stage` is the resident's
-- five-step tracker (ReportProgress.jsx): action_taken means a verified report with a linked task that has not been
-- cancelled. A task on a report that is only under review is a field check: the stage stays "being checked".
create view v_reports with (security_invoker = true) as
select
  r.*,
  x.resolved,
  x.task_count,
  case
    when r.status = 'rejected' then 'rejected'
    when x.resolved then 'resolved'
    when r.status = 'verified' and x.task_count > 0 then 'action_taken'
    when r.status = 'verified' then 'verified'
    when r.status = 'under_review' then 'under_review'
    else 'submitted'
  end as stage
from community_reports r
cross join lateral (
  select
    exists (select 1 from tasks t
            where t.report_id = r.id and t.status = 'completed' and t.resolution ->> 'outcome' = 'resolved') as resolved,
    (select count(*) from tasks t where t.report_id = r.id and t.status <> 'cancelled') as task_count
) x;

-- Each lake with its shown status. Precedence, as siteState.js has it: a manager decision, then open community reports,
-- then the latest measurement, then the starting status. One addition over the JavaScript (BACKEND_PLAN.md §2a): a
-- decision covers the comparison it was made on, so a reliable decrease saved after it puts the lake back to
-- needs_review instead of staying hidden behind the old decision.
create view v_sites with (security_invoker = true) as
with decision as (
  select distinct on (site_id) * from site_decisions order by site_id, decided_at desc, id desc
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
      and not (c.id is not null and c.saved_at > d.decided_at and c.verdict = 'decrease' and c.reliable)) as decision_stands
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

-- One row per lake for the budget page (buildSiteBudgetRows in domain/budget.js). A lake's actual is the actual of its
-- tasks plus approved expenses booked to the lake without a task of its own.
create view v_site_budgets with (security_invoker = true) as
with task_actual as (
  select site_id, sum(actual_cost) as actual, count(*) as task_count from v_tasks group by site_id
), direct as (
  select e.site_id, sum(e.amount) as amount
  from expenses e
  where e.approval_status = 'approved'
    and (e.task_id is null or not exists (select 1 from tasks t where t.id = e.task_id and t.site_id = e.site_id))
  group by e.site_id
)
select
  s.id as site_id,
  s.name,
  s.location,
  coalesce(b.planned, 0) as planned,
  coalesce(ta.actual, 0) + coalesce(d.amount, 0) as actual,
  coalesce(b.planned, 0) - (coalesce(ta.actual, 0) + coalesce(d.amount, 0)) as remaining,
  coalesce(ta.actual, 0) + coalesce(d.amount, 0) > coalesce(b.planned, 0) as over_budget,
  coalesce(ta.task_count, 0) as task_count
from sites s
left join site_budgets b on b.site_id = s.id
left join task_actual ta on ta.site_id = s.id
left join direct d on d.site_id = s.id;

-- Views are tables to the privilege system: keep the browser roles out, as links_and_security.sql did for the tables.
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on v_tasks, v_reports, v_sites, v_site_budgets from anon';
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    execute 'revoke all on v_tasks, v_reports, v_sites, v_site_budgets from authenticated';
  end if;
end
$$;
