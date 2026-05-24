CREATE EXTENSION IF NOT EXISTS vector;

------ TABLES ------

-- storing tacks with embedding and metadata
CREATE TABLE tracks (
    track_uri text primary key,
    track_name text,
    artist_name text,
    artist_uri text,
    album_uri text,
    popularity real,
    x_coord real,
    y_coord real,
    embedding vector(128)
);

-- storing regions 
CREATE TABLE regions(
    region_id int primary key,
    label text,
    centroid_x real,
    centroid_y real
);


-- representing relation
CREATE TABLE tracks_regions(
    track_uri text references tracks(track_uri),
    region_id int references regions(region_id)
);

------ INDICES ------

-- full text search index
CREATE INDEX tracks_fts_idx ON tracks 
  USING gin(to_tsvector('simple', 
    coalesce(track_name, '') || ' ' || coalesce(artist_name, '')
  ));

-- vector index HNSW
CREATE INDEX tracks_embedding_idx ON tracks 
  USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);