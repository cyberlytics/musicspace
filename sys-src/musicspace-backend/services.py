from sqlalchemy.orm import Session
from sqlalchemy import text
from schemas import TrackInsert


def insert_track(db: Session, track: TrackInsert):
    # Album
    db.execute(text("""
        INSERT INTO albums (album_uri, album_name, artwork_hash)
        VALUES (:album_uri, :album_name, :artwork_hash)
        ON CONFLICT (album_uri) DO NOTHING
    """), track.album.model_dump())

    # ISRC dedup — if already exists
    existing = db.execute(
        text("SELECT track_uri FROM tracks WHERE isrc = :isrc"),
        {"isrc": track.isrc}
    ).mappings().first()

    if existing:
        db.execute(text("""
            INSERT INTO track_aliases (alias_uri, track_uri)
            VALUES (:alias_uri, :track_uri)
            ON CONFLICT DO NOTHING
        """), {"alias_uri": track.track_uri, "track_uri": existing["track_uri"]})
        return

    # Canonical track
    db.execute(text("""
        INSERT INTO tracks (track_uri, track_uri_apple, isrc, track_name, album_uri, popularity, x_coord, y_coord, embedding)
        VALUES (:track_uri, :track_uri_apple, :isrc, :track_name, :album_uri, :popularity, :x_coord, :y_coord, :embedding)
        ON CONFLICT DO NOTHING
    """), {
        "track_uri":       track.track_uri,
        "track_uri_apple": track.track_uri_apple,
        "isrc":            track.isrc,
        "track_name":      track.track_name,
        "album_uri":       track.album.album_uri,
        "popularity":      track.popularity,
        "x_coord":         track.x_coord,
        "y_coord":         track.y_coord,
        "embedding":       str(track.embedding),
    })

    # Artists
    for position, artist in enumerate(track.artists):
        db.execute(text("""
            INSERT INTO artists (artist_uri, artist_name)
            VALUES (:artist_uri, :artist_name)
            ON CONFLICT (artist_uri) DO NOTHING
        """), artist.model_dump())
        db.execute(text("""
            INSERT INTO track_artists (track_uri, artist_uri, position)
            VALUES (:track_uri, :artist_uri, :position)
            ON CONFLICT DO NOTHING
        """), {"track_uri": track.track_uri, "artist_uri": artist.artist_uri, "position": position})


def delete_track(db: Session, track_uri: str):
    db.execute(
        text("DELETE FROM tracks WHERE track_uri = :track_uri"),
        {"track_uri": track_uri}
    )
    db.commit()


def get_artists_by_track(db: Session, track_uri: str) -> list:
    result = db.execute(
        text("""
            SELECT a.artist_uri, a.artist_name
            FROM artists a
            JOIN track_artists ta ON a.artist_uri = ta.artist_uri
            WHERE ta.track_uri = :track_uri
            ORDER BY ta.position
        """),
        {"track_uri": track_uri}
    )
    return result.mappings().all()


def fulltext_search(db: Session, query: str):
    """
    Fulltext Search over Songtitles and Artists
    db: Session
    query: Fulltext Search Request
    """
    result = db.execute(
        text("""
            SELECT x_coord, y_coord, tile_depth FROM (
                SELECT t.x_coord, t.y_coord, t.tile_depth, t.popularity,
                    ts_rank(to_tsvector('simple', coalesce(t.track_name, '')), plainto_tsquery('simple', :query)) AS rank
                FROM tracks t
                WHERE t.tile_depth != -1
                  AND to_tsvector('simple', coalesce(t.track_name, '')) @@ plainto_tsquery('simple', :query)
                UNION
                SELECT t.x_coord, t.y_coord, t.tile_depth, t.popularity,
                    ts_rank(to_tsvector('simple', coalesce(a.artist_name, '')), plainto_tsquery('simple', :query)) AS rank
                FROM tracks t
                JOIN track_artists ta ON t.track_uri = ta.track_uri
                JOIN artists a ON ta.artist_uri = a.artist_uri
                WHERE t.tile_depth != -1
                  AND to_tsvector('simple', coalesce(a.artist_name, '')) @@ plainto_tsquery('simple', :query)
                UNION
                SELECT t.x_coord, t.y_coord, t.tile_depth, t.popularity,
                    ts_rank(to_tsvector('simple', coalesce(al.album_name, '')), plainto_tsquery('simple', :query)) AS rank
                FROM tracks t
                JOIN albums al ON t.album_uri = al.album_uri
                WHERE t.tile_depth != -1
                  AND to_tsvector('simple', coalesce(al.album_name, '')) @@ plainto_tsquery('simple', :query)
            ) matches
            ORDER BY rank DESC, popularity DESC
            LIMIT 1
        """),
        {"query": query}
    )
    return result.mappings().first()


def get_tracks_by_coords(db: Session, x: float, y: float, size: float, min_pop: int, max_pop: int) -> list:
    """
    Returns all tracks within a square bounding box.
    (x, y) is the top-left corner, size is the side length.
    """
    result = db.execute(
        text("""
            SELECT t.track_uri, t.track_uri_apple, t.track_name, t.album_uri,
                   al.album_name, al.artwork_hash, t.popularity, t.x_coord, t.y_coord
            FROM tracks t LEFT JOIN albums al ON t.album_uri = al.album_uri
            WHERE t.tile_depth != -1
              AND t.x_coord >= :x AND t.x_coord <= :x_max
              AND t.y_coord >= :y AND t.y_coord <= :y_max
              AND t.popularity >= :min_pop AND t.popularity <= :max_pop
        """),
        {"x": x, "x_max": x + size, "y": y, "y_max": y + size, "min_pop": min_pop, "max_pop": max_pop}
    )
    return result.mappings().all()


def find_similar_tracks(db: Session, track_uri: str, limit: int = 10):
    """
    Finding Similar Tracks via Similarity Search in Embedding Space
    db: Session
    track_uri: Search Point
    limit: Amount Suggestions
    """
    row = db.execute(
        text("SELECT embedding FROM tracks WHERE track_uri = :uri"),
        {"uri": track_uri}
    ).mappings().first()

    if row is None:
        return []

    result = db.execute(
        text("""
            SELECT t.track_uri, t.track_uri_apple, t.track_name, t.album_uri,
                   al.album_name, al.artwork_hash, t.popularity, t.x_coord, t.y_coord, t.tile_depth
            FROM tracks t LEFT JOIN albums al ON t.album_uri = al.album_uri
            WHERE t.track_uri != :uri AND t.tile_depth != -1
            ORDER BY t.embedding <=> CAST(:vec AS vector)
            LIMIT :limit
        """),
        {"uri": track_uri, "vec": str(row["embedding"]), "limit": limit}
    )
    return result.mappings().all()
