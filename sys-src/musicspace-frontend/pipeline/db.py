import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

DATABASE_URL = f"postgresql://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@db:5432/{os.getenv('POSTGRES_DB')}"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


_POINTS_SQL = text("""
    SELECT t.track_uri,
           t.track_uri_apple           AS apple,
           COALESCE(t.track_name, '')  AS name,
           COALESCE(t.popularity, 0)   AS popularity,
           t.x_coord, t.y_coord,
           al.artwork_hash             AS artwork,
           COALESCE(a.artist_name, '') AS artist,
           COALESCE(a.artist_count, 0) AS artist_count
    FROM tracks t
    JOIN albums al ON al.album_uri = t.album_uri
    LEFT JOIN LATERAL (
        SELECT ar.artist_name, COUNT(*) OVER () AS artist_count
        FROM track_artists ta JOIN artists ar ON ar.artist_uri = ta.artist_uri
        WHERE ta.track_uri = t.track_uri
        ORDER BY ta.position LIMIT 1
    ) a ON TRUE
    WHERE t.x_coord IS NOT NULL AND t.y_coord IS NOT NULL
      AND al.artwork_hash IS NOT NULL
""")

_WRITE_DEPTH_SQL = text("UPDATE tracks SET tile_depth = :depth WHERE track_uri = :uri")


def load_points(db: Session) -> list[dict]:
    """Return every placeable track in a dict."""
    return [
        {
            "track_uri": r["track_uri"],
            "apple": r["apple"],
            "name": r["name"],
            "artist": r["artist"],
            "artist_count": int(r["artist_count"]),
            "popularity": int(r["popularity"]),
            "x": float(r["x_coord"]),
            "y": float(r["y_coord"]),
            "artwork": r["artwork"],
        }
        for r in db.execute(_POINTS_SQL).mappings()
    ]


def write_tile_depths(db: Session, depths: dict[str, int]) -> int:
    """Write {track_uri: zoom} into tracks.tile_depth and return row count."""
    if not depths:
        return 0
    db.execute(
        _WRITE_DEPTH_SQL, [{"uri": uri, "depth": int(z)} for uri, z in depths.items()]
    )
    db.commit()
    return len(depths)
