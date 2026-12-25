-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Comparisons saved before the water layers had to agree (compare_observations in app/integrations/satellite.py) can still
-- say a lake lost water when NDWI and ESA's own water layer agree on less than half of it. A new comparison of the same two
-- images is refused as not reliable, so the saved ones are corrected to say the same. The measured numbers are kept.
-- `result` and `warnings` may hold a JSON string that itself contains the JSON, so both forms are read.
with disagreeing as (
  select id
  from satellite_observations
  where (case when jsonb_typeof(result) = 'string' then (result #>> '{}')::jsonb else result end ->> 'agreement')::float8 < 0.5
), stale as (
  select c.id,
         case when jsonb_typeof(c.warnings) = 'string' then (c.warnings #>> '{}')::jsonb else c.warnings end as warnings
  from comparisons c
  where c.verdict <> 'not_reliable'
    and (c.earlier_obs in (select id from disagreeing) or c.later_obs in (select id from disagreeing))
)
update comparisons c
set verdict = 'not_reliable',
    reliable = false,
    warnings = jsonb_build_array(
      'NDWI and ESA''s water layer strongly disagree on at least one image (under 50% agreement), '
      'which happens on narrow tree-lined or algae-covered lakes. The change is not reported.'
    ) || coalesce(
      (select jsonb_agg(w) from jsonb_array_elements(stale.warnings) w
       where w #>> '{}' not like 'At least one image is of limited quality%'),
      '[]'::jsonb
    )
from stale
where c.id = stale.id;
