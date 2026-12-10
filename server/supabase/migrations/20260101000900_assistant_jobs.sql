-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Saved progress reports (PDF + the numbers behind them).
create table saved_reports (
  id uuid primary key default gen_random_uuid(),
  params jsonb not null,
  snapshot jsonb not null,
  pdf_media_id uuid references media (id),
  created_by uuid not null references team_members (id),
  created_at timestamptz not null default now(),
  sent_to text[] not null default '{}'
);

-- The assistant (BACKEND_PLAN.md §4d): the official guides it may quote, and its conversations.
create table assistant_sources (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  publisher text not null,
  url text,
  media_id uuid references media (id),
  anthropic_file_id text,
  created_at timestamptz not null default now()
);

create table assistant_conversations (
  id uuid primary key default gen_random_uuid(),
  member_id uuid not null references team_members (id),
  title text,
  created_at timestamptz not null default now()
);

create table assistant_messages (
  id bigint generated always as identity primary key,
  conversation_id uuid not null references assistant_conversations (id),
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  citations jsonb not null default '[]',
  created_at timestamptz not null default now()
);
create index assistant_messages_conversation_idx on assistant_messages (conversation_id, id);

-- Background work for the worker: satellite runs, waste scans, emails, scheduled monitoring (BACKEND_PLAN.md §1).
-- The worker claims a row with FOR UPDATE SKIP LOCKED, so two workers never take the same job.
create table jobs (
  id bigint generated always as identity primary key,
  type text not null,
  payload jsonb not null default '{}',
  status text not null default 'queued' check (status in ('queued', 'running', 'succeeded', 'failed')),
  attempts integer not null default 0 check (attempts >= 0),
  max_attempts integer not null default 3 check (max_attempts >= 1),
  run_after timestamptz not null default now(),
  locked_at timestamptz,
  result jsonb,
  error text,
  created_at timestamptz not null default now(),
  finished_at timestamptz,
  constraint running_is_locked check ((status = 'running') = (locked_at is not null))
);
create index jobs_ready_idx on jobs (run_after) where status = 'queued';
