from fastapi import FastAPI, Depends
import services, schemas 
from db import get_db 
from sqlalchemy.orm import Session

app = FastAPI ()

@app.post("/insert_song/")
def insert_song(track: schemas.TrackInsert, db: Session = Depends(get_db)):
    """
    RestAPI for Inserting Tracks
    """
    services.insert_track(db, track)
    return {"status": "ok"}

@app.get("/search_song/{request}")
def search_song(request: str, db: Session = Depends(get_db)):
    """
    RestAPI for Fulltext Search
    """
    return services.fulltext_search(db, request)

@app.get("/get_similar/{track_uri}/{amount}")
def get_similar(track_uri: str, amount: int, db: Session = Depends(get_db)):
    """
    RestAPI for Similarity Search
    """
    return services.find_similar_tracks(db, track_uri, amount)

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}