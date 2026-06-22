from fastapi import FastAPI, Depends, Query
import services
import schemas
from db import get_db
from sqlalchemy.orm import Session

app = FastAPI()


@app.get("/search")
def search_song(q: str, db: Session = Depends(get_db)):
    """
    RestAPI for Fulltext Search
    """
    return services.fulltext_search(db, q)


@app.get("/neighbors/{id}", response_model=list[schemas.TrackResponse])
def get_similar(
    id: str, limit: int = Query(10, ge=1, le=200), db: Session = Depends(get_db)
):
    """
    RestAPI for Similarity Search
    """
    return services.find_similar_tracks(db, id, limit)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
