-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Tasks and everything that happens to them (BACKEND_PLAN.md §2, §2a). Assignees are ids, not names.
create table tasks (
  id text primary key default next_id('TL'),
  title text not null check (char_length(btrim(title)) >= 3),
  description text,
  site_id text not null references sites (id),
  report_id text references community_reports (id),
  origin text not null default 'manual' check (origin in ('report', 'site_review', 'satellite_waste', 'manual')),
  -- Linked to satellite_waste_detections in a later migration.
  satellite_detection_id uuid,
  assignee_id uuid references team_members (id),
  assigned_by_id uuid references team_members (id),
  assigned_at timestamptz,
  due_date date,
  priority text not null default 'Medium' check (priority in ('Low', 'Medium', 'High', 'Urgent')),
  estimated_cost numeric(12, 2) not null default 0 check (estimated_cost >= 0),
  status text not null default 'open' check (status in
    ('open', 'in_progress', 'blocked', 'awaiting_verification', 'completed', 'cancelled')),
  blocked_reason text,
  cancel_reason text,
  notify_email boolean not null default false,
  notify_calendar boolean not null default false,
  -- How the work ended (resolved, partial, not_resolved) and the last return note, set when the manager decides.
  resolution jsonb,
  last_return jsonb,
  completed_at timestamptz,
  created_by uuid references team_members (id),
  created_at timestamptz not null default now(),
  constraint blocked_needs_a_reason check (status <> 'blocked' or char_length(btrim(coalesce(blocked_reason, ''))) >= 5),
  constraint cancelled_needs_a_reason check (status <> 'cancelled' or char_length(btrim(coalesce(cancel_reason, ''))) >= 5),
  constraint completed_has_a_time check (status <> 'completed' or completed_at is not null),
  constraint origin_report_needs_a_report check (origin <> 'report' or report_id is not null)
);
create index tasks_assignee_idx on tasks (assignee_id, status);
create index tasks_site_idx on tasks (site_id, status);
create index tasks_report_idx on tasks (report_id);

-- Append-only: one row per thing that happened (created, assigned, started, blocked, submitted, returned, ...).
create table task_activity (
  id bigint generated always as identity primary key,
  task_id text not null references tasks (id),
  kind text not null,
  by_member_id uuid references team_members (id),
  at timestamptz not null default now(),
  detail jsonb
);
create index task_activity_task_idx on task_activity (task_id, at);

create table task_comments (
  id bigint generated always as identity primary key,
  task_id text not null references tasks (id),
  author_id uuid not null references team_members (id),
  body text not null check (char_length(btrim(body)) >= 1),
  at timestamptz not null default now()
);
create index task_comments_task_idx on task_comments (task_id, at);

-- Each time the coordinator submits completion proof is one round. Rounds are never overwritten, so the manager can see
-- every attempt and every returned note (the photo-proof loop in docs/userflow.md).
create table task_submissions (
  id bigint generated always as identity primary key,
  task_id text not null references tasks (id),
  round integer not null check (round >= 1),
  summary text not null check (char_length(btrim(summary)) >= 1),
  completed_on date,
  follow_up text,
  expenses_status text,
  location jsonb,
  -- The AI check of each after-photo against the before-photo, kept as it was at submission.
  ai_precheck jsonb,
  submitted_by uuid not null references team_members (id),
  submitted_at timestamptz not null default now(),
  decision text not null default 'pending' check (decision in ('pending', 'approved', 'returned')),
  review_note text,
  reviewed_by uuid references team_members (id),
  reviewed_at timestamptz,
  unique (task_id, round),
  -- A return must say what is wrong; an approval or return names the reviewer.
  constraint return_has_a_reason check (decision <> 'returned' or char_length(btrim(coalesce(review_note, ''))) >= 5),
  constraint decided_has_a_reviewer check ((decision = 'pending') = (reviewed_by is null))
);

-- The 1 to 3 after-photos of a round. The count is checked by the service (a CHECK cannot count other rows).
create table task_submission_media (
  submission_id bigint not null references task_submissions (id),
  media_id uuid not null references media (id),
  position smallint not null check (position between 1 and 3),
  primary key (submission_id, media_id),
  unique (submission_id, position)
);

-- Money added to a task's budget when an over-budget expense is approved. expense_id is linked in a later migration.
create table task_budget_topups (
  id bigint generated always as identity primary key,
  task_id text not null references tasks (id),
  expense_id text,
  amount numeric(12, 2) not null check (amount > 0),
  reason text,
  at timestamptz not null default now()
);

-- The before/after photo comparison that judges whether the lake spot was really cleaned.
create table cleanup_checks (
  id bigint generated always as identity primary key,
  task_id text not null references tasks (id),
  before_media_id uuid references media (id),
  after_media_id uuid references media (id),
  before_score real check (before_score between 0 and 1),
  after_score real check (after_score between 0 and 1),
  verdict text not null,
  thresholds jsonb,
  at timestamptz not null default now()
);
create index cleanup_checks_task_idx on cleanup_checks (task_id, at desc);
