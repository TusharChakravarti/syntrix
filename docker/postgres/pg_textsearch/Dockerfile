FROM pgvector/pgvector:pg17

COPY pg-textsearch-postgresql-17_1.7.0-1_amd64.deb /tmp/pg_textsearch.deb

RUN apt-get update \
    && apt-get install -y --no-install-recommends /tmp/pg_textsearch.deb \
    && rm -rf /var/lib/apt/lists/* /tmp/pg_textsearch.deb