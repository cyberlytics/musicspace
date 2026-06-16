CREATE EXTENSION IF NOT EXISTS vector;

------ TABLES ------

CREATE TABLE tracks (
    track_uri       text PRIMARY KEY,
    track_uri_apple BIGINT,
    track_name      text,
    album_uri       text,
    album_name      text,
    artwork_hash    text,
    popularity      SMALLINT,
    x_coord         REAL,
    y_coord         REAL,
    embedding       vector(40)
);

CREATE TABLE artists (
    artist_uri  text PRIMARY KEY,
    artist_name text
);

CREATE TABLE track_artists (
    track_uri  text REFERENCES tracks(track_uri),
    artist_uri text REFERENCES artists(artist_uri),
    PRIMARY KEY (track_uri, artist_uri)
);

CREATE TABLE regions (
    region_id  int PRIMARY KEY,
    label      text,
    centroid_x REAL,
    centroid_y REAL
);

CREATE TABLE tracks_regions (
    track_uri text REFERENCES tracks(track_uri),
    region_id int  REFERENCES regions(region_id)
);

------ INDICES ------

CREATE INDEX tracks_fts_idx ON tracks
  USING gin(to_tsvector('simple', coalesce(track_name, '')));

CREATE INDEX artists_fts_idx ON artists
  USING gin(to_tsvector('simple', coalesce(artist_name, '')));

CREATE INDEX tracks_embedding_idx ON tracks
  USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);
