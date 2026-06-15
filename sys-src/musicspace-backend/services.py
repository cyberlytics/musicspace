from sqlalchemy.orm import Session
from sqlalchemy import text
from schemas import TrackInsert


def insert_track(db: Session, data: TrackInsert):
    """
    Insert new track in PostgreSQL
    db: Session
    data: TrackInsert -> schema.py
    """     
    params = data.model_dump()
    params["embedding"] = str(params["embedding"])
    db.execute(
        text("""
            INSERT INTO tracks (track_uri, track_name, artist_name, artist_uri, album_uri, popularity, x_coord, y_coord, embedding)
            VALUES (:track_uri, :track_name, :artist_name, :artist_uri, :album_uri, :popularity, :x_coord, :y_coord, CAST(:embedding AS vector))
            ON CONFLICT (track_uri) DO NOTHING
        """),
        params
    )
    db.commit()

def delete_track(db: Session, track_uri: str):
    db.execute(
        text("DELETE FROM tracks WHERE track_uri = :track_uri"),
        {"track_uri": track_uri}
    )
    db.commit()

def fulltext_search(db: Session, query: str, limit: int = 10):
    """
    Fulltext Search over Songtitles and Artists
    db: Session
    query: Fulltext Search Request
    limit: Amount Suggestions
    """
    result = db.execute(
        text("""
            SELECT track_uri, track_name, artist_name, artist_uri, album_uri, popularity, x_coord, y_coord
            FROM tracks
            WHERE to_tsvector('simple', coalesce(track_name, '') || ' ' || coalesce(artist_name, ''))
                @@ plainto_tsquery('simple', :query)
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
            SELECT track_uri, track_name, artist_name, artist_uri, album_uri, popularity, x_coord, y_coord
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
            SELECT track_uri, track_name, artist_name, artist_uri, album_uri, popularity
            FROM tracks
            WHERE track_uri != :uri
            ORDER BY embedding <=> CAST(:vec AS vector)
            LIMIT :limit
        """),
        {"uri": track_uri, "vec": str(row["embedding"]), "limit": limit}
    )
    return result.mappings().all()