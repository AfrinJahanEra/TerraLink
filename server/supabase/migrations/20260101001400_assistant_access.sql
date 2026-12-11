-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- The assistant answers from this database only (BACKEND_PLAN.md §4d), so there are no official guides to keep, and an
-- answer is backed by the query that ran rather than by citations.
drop table assistant_sources;
alter table assistant_messages drop column citations;
alter table assistant_messages add column sql text;
alter table assistant_messages add column row_count integer check (row_count >= 0);

-- The login the assistant's queries will run as. It is its own login, not SET ROLE from the API's connection, so a query
-- has no stronger role to switch back to. It is granted nothing here: the views it may read arrive with phase 7.
-- It cannot sign in until `python -m app.db.assistant_login` gives it a password, so no password is kept in git.
do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'terralink_assistant') then
    create role terralink_assistant nologin noinherit;
  end if;
end
$$;
alter role terralink_assistant set default_transaction_read_only = on;
alter role terralink_assistant set statement_timeout = '5s';
