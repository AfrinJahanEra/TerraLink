-- Extensions the schema relies on. Supabase keeps them in the `extensions` schema.

-- Lake outlines, report locations and satellite findings are real geometries (BACKEND_PLAN.md §2).
create extension if not exists postgis with schema extensions;
