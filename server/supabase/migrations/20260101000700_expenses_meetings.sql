-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

create table expenses (
  id text primary key default next_id('EXP'),
  -- Null for a lake-level expense that belongs to no task.
  task_id text references tasks (id),
  site_id text not null references sites (id),
  category text not null check (category in ('labor', 'transport', 'equipment', 'waste_disposal', 'other')),
  amount numeric(12, 2) not null check (amount > 0),
  date date not null,
  description text not null check (char_length(btrim(description)) >= 3),
  receipt_media_id uuid references media (id),
  receipt_note text,
  approval_status text not null default 'pending' check (approval_status in ('pending', 'approved', 'rejected')),
  auto_approved boolean not null default false,
  -- Set when the amount takes the task over its budget: the coordinator asks for this much more, and why.
  topup_amount numeric(12, 2) check (topup_amount > 0),
  topup_reason text,
  reviewed_by uuid references team_members (id),
  reviewed_at timestamptz,
  review_note text,
  -- How much the lake budget was raised when this expense was approved over the plan.
  lake_budget_added numeric(12, 2) check (lake_budget_added > 0),
  created_by uuid references team_members (id),
  created_at timestamptz not null default now(),
  constraint auto_approved_is_approved check (not auto_approved or approval_status = 'approved'),
  constraint decided_has_a_reviewer check (
    approval_status = 'pending' or auto_approved or (reviewed_by is not null and reviewed_at is not null)
  ),
  constraint rejection_has_a_note check (
    approval_status <> 'rejected' or char_length(btrim(coalesce(review_note, ''))) >= 5
  )
);
create index expenses_task_idx on expenses (task_id);
create index expenses_site_idx on expenses (site_id, approval_status);

-- Meetings with a Google Meet link the browser created (BACKEND_PLAN.md §2b, §5).
create table meetings (
  id text primary key default next_id('MTG'),
  title text not null check (char_length(btrim(title)) >= 3),
  agenda text,
  date date not null,
  start_time time not null,
  duration_minutes integer not null check (duration_minutes in (15, 30, 45, 60, 90, 120)),
  site_id text references sites (id),
  task_id text references tasks (id),
  organizer_id uuid not null references team_members (id),
  meet_url text,
  calendar_url text,
  -- One meeting per Google Calendar event, so saving the same event twice cannot send the invitations twice.
  google_event_id text unique,
  status text not null default 'scheduled' check (status in ('scheduled', 'cancelled')),
  created_at timestamptz not null default now()
);
create index meetings_date_idx on meetings (date, start_time);

create table meeting_attendees (
  meeting_id text not null references meetings (id),
  member_id uuid not null references team_members (id),
  primary key (meeting_id, member_id)
);

-- Guests who are not on the team, by email address.
create table meeting_guests (
  meeting_id text not null references meetings (id),
  email text not null check (email = lower(btrim(email)) and email like '%_@_%'),
  primary key (meeting_id, email)
);

-- The communication history: every email, calendar invite, Meet link and Discord post, sent or failed.
create table notification_logs (
  id bigint generated always as identity primary key,
  channel text not null check (channel in ('email', 'calendar', 'meet', 'discord')),
  status text not null check (status in ('sent', 'failed')),
  reason text,
  task_id text references tasks (id),
  meeting_id text references meetings (id),
  report_id text references community_reports (id),
  recipients text[] not null default '{}',
  subject text,
  at timestamptz not null default now(),
  constraint failure_has_a_reason check (status <> 'failed' or reason is not null)
);
create index notification_logs_task_idx on notification_logs (task_id, at desc);
create index notification_logs_meeting_idx on notification_logs (meeting_id, at desc);
