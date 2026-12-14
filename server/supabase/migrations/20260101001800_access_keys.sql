-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Personal access keys (docs/MCP.md). A team member makes a key in Settings and puts it in an AI tool such as
-- Claude Code; the tool sends it to the MCP server at /mcp. A key acts as the person who made it, with their role,
-- and only for reading.
--
-- The key itself is shown once and never stored: only its SHA-256 hash is kept. Keys are long random strings, so a
-- plain hash is enough to make a stolen table useless. `hint` is the first characters, so the person can tell their
-- keys apart in the list.
create table access_keys (
  id uuid primary key default gen_random_uuid(),
  member_id uuid not null references team_members (id) on delete cascade,
  name text not null check (char_length(btrim(name)) between 2 and 60),
  hint text not null check (char_length(hint) between 6 and 16),
  key_hash text not null unique check (key_hash ~ '^[0-9a-f]{64}$'),
  scopes text[] not null default '{mcp:read}',
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  last_used_at timestamptz,
  revoked_at timestamptz,
  check (expires_at > created_at)
);
create index access_keys_member_idx on access_keys (member_id, created_at desc);

-- Row level security, as on every other table (links_and_security): only the server's own login reads these.
alter table access_keys enable row level security;
do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    revoke all on access_keys from anon;
  end if;
  if exists (select 1 from pg_roles where rolname = 'authenticated') then
    revoke all on access_keys from authenticated;
  end if;
end
$$;
