from sqlalchemy.orm import Session
from sqlalchemy import text
from schemas import TrackInsert


def insert_tracks_batch(db: Session, tracks: list[TrackInsert]):
    if not tracks:
        return

    # albums
    db.execute(
        text("""
        INSERT INTO albums (album_uri, album_name, artwork_hash)
        VALUES (:album_uri, :album_name, :artwork_hash)
        ON CONFLICT (album_uri) DO NOTHING
    """),
        [t.album.model_dump() for t in tracks],
    )

    # tracks -> ON CONFLICT DO NOTHING (isrc)
    db.execute(
        text("""
        INSERT INTO tracks (track_uri, track_uri_apple, isrc, track_name, album_uri, popularity, x_coord, y_coord, embedding)
        VALUES (:track_uri, :track_uri_apple, :isrc, :track_name, :album_uri, :popularity, :x_coord, :y_coord, :embedding)
        ON CONFLICT (isrc) DO NOTHING
    """),
        [
            {
                "track_uri": t.track_uri,
                "track_uri_apple": t.track_uri_apple,
                "isrc": t.isrc,
                "track_name": t.track_name,
                "album_uri": t.album.album_uri,
                "popularity": t.popularity,
                "x_coord": t.x_coord,
                "y_coord": t.y_coord,
                "embedding": "[" + ",".join(map(str, t.embedding)) + "]",
            }
            for t in tracks
        ],
    )

    # search first imported URIs
    isrcs = [t.isrc for t in tracks]
    rows = (
        db.execute(
            text("SELECT isrc, track_uri FROM tracks WHERE isrc = ANY(:isrcs)"),
            {"isrcs": isrcs},
        )
        .mappings()
        .all()
    )
    isrc_to_canonical = {r["isrc"]: r["track_uri"] for r in rows}

    # aliases for duplicates
    aliases = [
        {"alias_uri": t.track_uri, "track_uri": isrc_to_canonical[t.isrc]}
        for t in tracks
        if t.isrc in isrc_to_canonical and isrc_to_canonical[t.isrc] != t.track_uri
    ]
    if aliases:
        db.execute(
            text("""
            INSERT INTO track_aliases (alias_uri, track_uri)
            VALUES (:alias_uri, :track_uri)
            ON CONFLICT DO NOTHING
        """),
            aliases,
        )

    # artists and track_artists (for first imported tracks)
    artists, track_artists = [], []
    for t in tracks:
        if isrc_to_canonical.get(t.isrc) != t.track_uri:
            continue
        for i, a in enumerate(t.artists):
            artists.append(a.model_dump())
            track_artists.append(
                {"track_uri": t.track_uri, "artist_uri": a.artist_uri, "position": i}
            )

    if artists:
        db.execute(
            text("""
            INSERT INTO artists (artist_uri, artist_name)
            VALUES (:artist_uri, :artist_name)
            ON CONFLICT (artist_uri) DO NOTHING
        """),
            artists,
        )
    if track_artists:
        db.execute(
            text("""
            INSERT INTO track_artists (track_uri, artist_uri, position)
            VALUES (:track_uri, :artist_uri, :position)
            ON CONFLICT DO NOTHING
        """),
            track_artists,
        )


def insert_track(db: Session, track: TrackInsert):
    # album
    db.execute(
        text("""
        INSERT INTO albums (album_uri, album_name, artwork_hash)
        VALUES (:album_uri, :album_name, :artwork_hash)
        ON CONFLICT (album_uri) DO NOTHING
    """),
        track.album.model_dump(),
    )

    # check if track already exists
    existing = (
        db.execute(
            text("SELECT track_uri FROM tracks WHERE isrc = :isrc"),
            {"isrc": track.isrc},
        )
        .mappings()
        .first()
    )

    # imported as alias
    if existing:
        db.execute(
            text("""
            INSERT INTO track_aliases (alias_uri, track_uri)
            VALUES (:alias_uri, :track_uri)
            ON CONFLICT DO NOTHING
        """),
            {"alias_uri": track.track_uri, "track_uri": existing["track_uri"]},
        )
        return

    # first import
    db.execute(
        text("""
        INSERT INTO tracks (track_uri, track_uri_apple, isrc, track_name, album_uri, popularity, x_coord, y_coord, embedding)
        VALUES (:track_uri, :track_uri_apple, :isrc, :track_name, :album_uri, :popularity, :x_coord, :y_coord, :embedding)
        ON CONFLICT DO NOTHING
    """),
        {
            "track_uri": track.track_uri,
            "track_uri_apple": track.track_uri_apple,
            "isrc": track.isrc,
            "track_name": track.track_name,
            "album_uri": track.album.album_uri,
            "popularity": track.popularity,
            "x_coord": track.x_coord,
            "y_coord": track.y_coord,
            "embedding": "[" + ",".join(map(str, track.embedding)) + "]",
        },
    )

    # artists
    for position, artist in enumerate(track.artists):
        db.execute(
            text("""
            INSERT INTO artists (artist_uri, artist_name)
            VALUES (:artist_uri, :artist_name)
            ON CONFLICT (artist_uri) DO NOTHING
        """),
            artist.model_dump(),
        )
        db.execute(
            text("""
            INSERT INTO track_artists (track_uri, artist_uri, position)
            VALUES (:track_uri, :artist_uri, :position)
            ON CONFLICT DO NOTHING
        """),
            {
                "track_uri": track.track_uri,
                "artist_uri": artist.artist_uri,
                "position": position,
            },
        )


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
        {"query": query},
    )
    return result.mappings().first()


def find_similar_tracks(db: Session, track_uri: str, limit: int = 10):
    """
    Finding Similar Tracks via Similarity Search in Embedding Space
    db: Session
    track_uri: Search Point
    limit: Amount Suggestions
    """
    row = (
        db.execute(
            text("SELECT embedding FROM tracks WHERE track_uri = :uri"),
            {"uri": track_uri},
        )
        .mappings()
        .first()
    )

    if row is None:
        return []

    result = db.execute(
        text("""
            WITH nearest AS (
                SELECT t.track_uri, t.track_uri_apple, t.track_name, t.album_uri,
                       t.popularity, t.x_coord, t.y_coord, t.tile_depth,
                       t.embedding <=> (SELECT embedding FROM tracks WHERE track_uri = :uri) AS distance
                FROM tracks t
                WHERE t.track_uri != :uri
                  AND t.tile_depth != -1
                  AND EXISTS (SELECT 1 FROM tracks WHERE track_uri = :uri)
                ORDER BY distance
                LIMIT :limit
            )
            SELECT n.track_uri, n.track_uri_apple, n.track_name,
                   n.popularity, n.x_coord, n.y_coord, n.tile_depth,
                   (SELECT json_build_object(
                       'album_uri',    al.album_uri,
                       'album_name',   al.album_name,
                       'artwork_hash', al.artwork_hash)
                    FROM albums al WHERE al.album_uri = n.album_uri) AS album,
                   (SELECT COALESCE(
                       json_agg(json_build_object(
                           'artist_uri',  ar.artist_uri,
                           'artist_name', ar.artist_name) ORDER BY ta.position),
                       '[]'::json)
                    FROM track_artists ta
                    JOIN artists ar ON ar.artist_uri = ta.artist_uri
                    WHERE ta.track_uri = n.track_uri) AS artists
            FROM nearest n
            ORDER BY n.distance
        """),
        {"uri": track_uri, "limit": limit},
    )
    return [dict(r) for r in result.mappings().all()]
