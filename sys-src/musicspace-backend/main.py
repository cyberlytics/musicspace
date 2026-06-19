from fastapi import FastAPI, Depends
import services
# import schemas
from db import get_db
from sqlalchemy.orm import Session
# from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()


@app.get("/search")
def search_song(query: str, db: Session = Depends(get_db)):
    """
    RestAPI for Fulltext Search
    """
    return services.fulltext_search(db, query)


# @app.get("/titles/{x}/{y}", response_model=list[schemas.TrackResponse])
# def get_titles_by_coords(x: float, y: float, size: float, min_pop: int = 0, max_pop: int = 100, db: Session = Depends(get_db)):
#     return services.get_tracks_by_coords(db, x, y, size, min_pop, max_pop)


@app.get("/neighbors/{id}")
def get_similar(id: str, limit: int, db: Session = Depends(get_db)):
    """
    RestAPI for Similarity Search
    """
    return services.find_similar_tracks(db, id, limit)


# @app.get("/artists/{track_uri}", response_model=list[schemas.ArtistBase])
# def get_artists(track_uri: str, db: Session = Depends(get_db)):
#     """
#     Returns all artists for a given track
#     """
#     return services.get_artists_by_track(db, track_uri)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
