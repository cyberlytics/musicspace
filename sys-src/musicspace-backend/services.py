from sqlalchemy.orm import Session
from sqlalchemy import text
from schemas import TrackInsert


def insert_track(db: Session, data: TrackInsert):
    """
    Insert new track in PostgreSQL
    db: Session
    data: TrackInsert -> schema.py
    """
    params = {k: v for k, v in data.model_dump().items() if k not in ("artists", "embedding")}
    params["embedding"] = str(data.embedding)
    db.execute(
        text("""
            INSERT INTO tracks (track_uri, track_uri_apple, track_name, album_uri, album_name, artwork_hash, popularity, x_coord, y_coord, embedding)
            VALUES (:track_uri, :track_uri_apple, :track_name, :album_uri, :album_name, :artwork_hash, :popularity, :x_coord, :y_coord, CAST(:embedding AS vector))
            ON CONFLICT (track_uri) DO NOTHING
        """),
        params
    )
    for artist in data.artists:
        db.execute(
            text("""
                INSERT INTO artists (artist_uri, artist_name)
                VALUES (:artist_uri, :artist_name)
                ON CONFLICT (artist_uri) DO NOTHING
            """),
            {"artist_uri": artist.artist_uri, "artist_name": artist.artist_name}
        )
        db.execute(
            text("""
                INSERT INTO track_artists (track_uri, artist_uri)
                VALUES (:track_uri, :artist_uri)
                ON CONFLICT DO NOTHING
            """),
            {"track_uri": data.track_uri, "artist_uri": artist.artist_uri}
        )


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
        """),
        {"track_uri": track_uri}
    )
    return result.mappings().all()


def fulltext_search(db: Session, query: str, limit: int = 10):
    """
    Fulltext Search over Songtitles and Artists
    db: Session
    query: Fulltext Search Request
    limit: Amount Suggestions
    """
    result = db.execute(
        text("""
            SELECT track_uri, track_uri_apple, track_name, album_uri, album_name, artwork_hash, popularity, x_coord, y_coord
            FROM tracks
            WHERE to_tsvector('simple', coalesce(track_name, '')) @@ plainto_tsquery('simple', :query)
            UNION
            SELECT t.track_uri, t.track_uri_apple, t.track_name, t.album_uri, t.album_name, t.artwork_hash, t.popularity, t.x_coord, t.y_coord
            FROM tracks t
            JOIN track_artists ta ON t.track_uri = ta.track_uri
            JOIN artists a ON ta.artist_uri = a.artist_uri
            WHERE to_tsvector('simple', coalesce(a.artist_name, '')) @@ plainto_tsquery('simple', :query)
            LIMIT :limit
        """),
        {"query": query, "limit": limit}
    )
    return result.mappings().all()


def get_tracks_by_coords(db: Session, x: float, y: float, size: float, min_pop: int, max_pop: int) -> list:
    """
    Returns all tracks within a square bounding box.
    (x, y) is the top-left corner, size is the side length.
    """
    result = db.execute(
        text("""
            SELECT track_uri, track_uri_apple, track_name, album_uri, album_name, artwork_hash, popularity, x_coord, y_coord
            FROM tracks
            WHERE x_coord >= :x AND x_coord <= :x_max
              AND y_coord >= :y AND y_coord <= :y_max
              AND popularity >= :min_pop AND popularity <= :max_pop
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
            SELECT track_uri, track_uri_apple, track_name, album_uri, album_name, artwork_hash, popularity, x_coord, y_coord
            FROM tracks
            WHERE track_uri != :uri
            ORDER BY embedding <=> CAST(:vec AS vector)
            LIMIT :limit
        """),
        {"uri": track_uri, "vec": str(row["embedding"]), "limit": limit}
    )
    return result.mappings().all()
