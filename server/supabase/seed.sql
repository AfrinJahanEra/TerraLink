-- Demo data for local development. Runs on `supabase db reset`, never in production (BACKEND_PLAN.md §1a).
set search_path = public, extensions;

-- The seeded admin: user123@iut-dhaka.edu / 123. LOCAL AND DEMO USE ONLY.
-- The password is bcrypt-hashed straight into auth.users, which is how Supabase's own seeding docs do it. That skips
-- the 6-character minimum of the sign-up API, so a 3-character password works here. A password set later through
-- POST /admin/accounts/{id}/password must be at least 8 characters.
-- Before real staff use: change this password, or remove the account and create a real admin in Supabase Studio.
do $$
declare
  admin_id constant uuid := '00000000-0000-4000-8000-0000000000a1';
  admin_email constant text := 'user123@iut-dhaka.edu';
begin
  -- A plain Postgres (used by the tests) has no auth schema; on Supabase it always does.
  if to_regclass('auth.users') is not null then
    insert into auth.users (
      instance_id, id, aud, role, email, encrypted_password, email_confirmed_at,
      raw_app_meta_data, raw_user_meta_data, created_at, updated_at,
      confirmation_token, recovery_token, email_change_token_new, email_change
    ) values (
      '00000000-0000-0000-0000-000000000000', admin_id, 'authenticated', 'authenticated', admin_email,
      extensions.crypt('123', extensions.gen_salt('bf')), now(),
      '{"provider": "email", "providers": ["email"]}', '{"name": "TerraLink Admin"}', now(), now(),
      '', '', '', ''
    ) on conflict (id) do nothing;

    insert into auth.identities (id, user_id, provider_id, provider, identity_data, last_sign_in_at, created_at, updated_at)
    values (
      gen_random_uuid(), admin_id, admin_id::text, 'email',
      jsonb_build_object('sub', admin_id::text, 'email', admin_email, 'email_verified', true),
      now(), now(), now()
    ) on conflict do nothing;
  end if;

  -- The team row that lets this login through the API's gate (§1a).
  insert into public.team_members (id, auth_user_id, name, initials, email, job_title, app_role, can_sign_in)
  values (admin_id, admin_id, 'TerraLink Admin', 'TA', admin_email, 'Office Operator', 'admin', true)
  on conflict (email) do nothing;
end
$$;

-- The five pilot lakes are not here any more: they are in migrations/20260101002500_reference_lakes.sql, so a database
-- that never runs this demo seed has them too. (This file is only demo data and a known admin password.)
