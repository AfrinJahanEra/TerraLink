-- Every migration starts like this so PostGIS types resolve the same way on Supabase and on a plain Postgres.
set search_path = public, extensions;

-- Every stored file. The bytes live in Supabase Storage (bucket + path); this row says what the file is and what it is
-- attached to. A resident's photos are uploaded and scanned before the report exists, so they start unattached;
-- a daily job removes unattached public uploads older than 24 hours.
create table media (
  id uuid primary key default gen_random_uuid(),
  bucket text not null check (bucket in ('media', 'documents')),
  path text not null,
  kind text not null check (kind in
    ('report', 'annotated', 'completion', 'receipt', 'baseline', 'sat_rgb', 'sat_mask', 'pdf', 'guide')),
  mime text not null,
  bytes bigint not null check (bytes > 0),
  sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$'),
  width integer,
  height integer,
  -- GPS read from the photo's EXIF before it is stripped from the public copy. Server-side only.
  exif_lat double precision check (exif_lat between -90 and 90),
  exif_lon double precision check (exif_lon between -180 and 180),
  uploaded_by uuid references team_members (id),
  linked_table text,
  linked_id text,
  attached_at timestamptz,
  created_at timestamptz not null default now(),
  unique (bucket, path),
  constraint attached_means_linked check ((attached_at is null) = (linked_table is null))
);
create index media_unattached_idx on media (created_at) where attached_at is null;
create index media_linked_idx on media (linked_table, linked_id);

-- The result of scanning one photo with the waste detector.
create table waste_analyses (
  id uuid primary key default gen_random_uuid(),
  media_id uuid not null unique references media (id),
  model text not null,
  model_version text not null,
  has_waste boolean not null,
  score real not null check (score between 0 and 1),
  detections jsonb not null default '[]',
  coverage real not null default 0 check (coverage between 0 and 1),
  severity text check (severity in ('low', 'medium', 'high')),
  types text[] not null default '{}',
  summary text,
  recommendation text,
  annotated_media_id uuid references media (id),
  created_at timestamptz not null default now()
);
