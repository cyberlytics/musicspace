CREATE EXTENSION IF NOT EXISTS vector;

------ TABLES ------

CREATE TABLE albums (
    album_uri    text PRIMARY KEY,
    album_name   text,
    artwork_hash text
);

CREATE TABLE tracks (
    track_uri       text NOT NULL,
    track_uri_apple BIGINT,
    isrc            CHAR(12) NOT NULL,
    track_name      text,
    album_uri       text REFERENCES albums(album_uri),
    popularity      SMALLINT,
    x_coord         REAL,
    y_coord         REAL,
    tile_depth      SMALLINT NOT NULL DEFAULT -1,
    embedding       vector(40),
    PRIMARY KEY (isrc, track_uri),
    UNIQUE (track_uri),
    UNIQUE (isrc)
);

CREATE TABLE track_aliases (
    alias_uri  text PRIMARY KEY,
    track_uri  text NOT NULL REFERENCES tracks(track_uri) ON DELETE CASCADE
);

CREATE TABLE artists (
    artist_uri  text PRIMARY KEY,
    artist_name text
);

CREATE TABLE track_artists (
    track_uri  text REFERENCES tracks(track_uri),
    artist_uri text REFERENCES artists(artist_uri),
    position   SMALLINT NOT NULL,
    PRIMARY KEY (track_uri, position)
);

CREATE TABLE regions (
    region_id  int PRIMARY KEY,
    label      text,
    popularity SMALLINT,
    centroid_x REAL,
    centroid_y REAL,
    tile_depth SMALLINT NOT NULL DEFAULT 0
);

CREATE TABLE tracks_region (
    track_uri text REFERENCES tracks(track_uri),
    region_id int  REFERENCES regions(region_id)
);

------ INDICES ------

CREATE INDEX tracks_fts_idx ON tracks
  USING gin(to_tsvector('simple', coalesce(track_name, '')));

CREATE INDEX artists_fts_idx ON artists
  USING gin(to_tsvector('simple', coalesce(artist_name, '')));

CREATE INDEX albums_fts_idx ON albums
  USING gin(to_tsvector('simple', coalesce(album_name, '')));

CREATE INDEX tracks_embedding_idx ON tracks
  USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);

CREATE INDEX tracks_album_uri_idx ON tracks(album_uri);

CREATE INDEX track_artists_artist_uri_idx ON track_artists(artist_uri);
