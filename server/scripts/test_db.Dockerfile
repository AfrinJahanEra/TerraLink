# The throwaway database of scripts/with_test_db.sh: PostGIS 15 (as on Supabase) plus pgvector, which the document search
# (docs/DOCUMENT_SEARCH.md) stores its embeddings in. Supabase's own Postgres already has pgvector; the plain PostGIS
# image does not, so this adds it from the PostgreSQL apt repository.
FROM postgis/postgis:15-3.4
# This image is Debian 11, whose packages the PostgreSQL project has moved to its archive.
RUN sed -i 's|apt.postgresql.org/pub/repos/apt|apt-archive.postgresql.org/pub/repos/apt|' /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-15-pgvector \
    && rm -rf /var/lib/apt/lists/*
