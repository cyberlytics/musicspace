from pydantic import BaseModel, ConfigDict


class TrackResponse(BaseModel):
    """
    Structure of the Respond for Similarity search or Full text search
    """
    track_uri: str
    track_name: str
    artist_name: str
    artist_uri: str
    album_uri: str
    popularity: float
    x_coord: float
    y_coord: float

class TrackInsert(TrackResponse):
    """
    Structure of the Insertion of new Track
    """
    embedding: list[float]

