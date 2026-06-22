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
    Structure of the response for track endpoints
    """

    track_uri: str
    track_uri_apple: int | None = None
    track_name: str
    album: AlbumBase | None = None
    artists: list[ArtistBase] = []
    popularity: int
    x_coord: float
    y_coord: float
    tile_depth: int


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
