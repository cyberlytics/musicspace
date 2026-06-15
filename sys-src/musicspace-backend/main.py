from fastapi import FastAPI, Depends
import services, schemas 
from db import get_db 
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI ()

# frontend laeuft bspw. auf localhost:3000
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/insert_song/")
def insert_song(track: schemas.TrackInsert, db: Session = Depends(get_db)):
    """
    RestAPI for Inserting Tracks
    """
    services.insert_track(db, track)
    return {"status": "ok"}

@app.get("/api/search")
def search_song(query: str, db: Session = Depends(get_db)):
    """
    RestAPI for Fulltext Search
    """
    return services.fulltext_search(db, query)

@app.get("/api/titles/{x}/{y}", response_model=list[schemas.TrackResponse])
def get_titles_by_coords(x: float, y: float, size: float, min_pop: int = 0, max_pop: int = 100, db: Session = Depends(get_db)):
    return services.get_tracks_by_coords(db, x, y, size, min_pop, max_pop)

@app.get("/api/neighbors/{id}")
def get_similar(id: str, limit: int, db: Session = Depends(get_db)):
    """
    RestAPI for Similarity Search
    """
    return services.find_similar_tracks(db, id, limit)



@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}