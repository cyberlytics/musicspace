from pydantic import BaseModel


class ArtistBase(BaseModel):
    artist_uri: str
    artist_name: str


class AlbumBase(BaseModel):
    album_uri: str
    album_name: str | None = None
    artwork_hash: str | None = None


class TrackResponse(BaseModel):
    """
    Structure of the Respond for Similarity search or Full text search
    """
    track_uri: str
    track_uri_apple: int | None = None
    track_name: str
    album_uri: str | None = None
    album_name: str | None = None
    artwork_hash: str | None = None
    popularity: int
    x_coord: float
    y_coord: float


class TrackInsert(BaseModel):
    """
    Structure of the Insertion of new Track
    """
    track_uri: str
    track_uri_apple: int | None = None
    isrc: str
    track_name: str
    album: AlbumBase
    popularity: int
    x_coord: float
    y_coord: float
    embedding: list[float]
    artists: list[ArtistBase] = []
