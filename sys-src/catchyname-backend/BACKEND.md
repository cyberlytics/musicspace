# Backend – Interne Dokumentation

## Überblick

FastAPI-Backend with PostgreSQL (pgvector) for Storing Track Data and Embeddings.
API-Endpoints for Insertion, Similarity Search and Fulltext Search.

## Stack

| Component | Version |
|---|---|
| Python | 3.12 |
| FastAPI | 0.136.3 |
| Uvicorn | 0.48.0 |
| SQLAlchemy | 2.0.49 |
| psycopg2-binary | 2.9.12 |
| Pydantic | 2.13.4 |
| PostgreSQL + pgvector | via Docker |

Paketmanagement: **uv** (`pyproject.toml`)

---

## Database Schema

Postgres Setup File: [Postgres/schema.sql](Postgres/schema.sql)

### Tables

**`tracks`** – Main Table
| Column | Typ | Description |
|---|---|---|
| `track_uri` | text (PK) | Spotify Track URI |
| `track_name` | text | Trackname |
| `artist_name` | text | Artistname |
| `artist_uri` | text | Spotify Artist URI |
| `album_uri` | text | Spotify Album URI |
| `popularity` | real | Popularity (0–100) |
| `x_coord` | real | 2D-Coordinates |
| `y_coord` | real | 2D-Coordinates |
| `embedding` | vector(128) | 128-dim Feature-Vector |

**`regions`** – Clustering-Regions
| Column | Typ | Description |
|---|---|---|
| `region_id` | int (PK) | |
| `label` | text | Regionname |
| `centroid_x/y` | real | Region Centroid |

**`tracks_regions`** – N:M-Relation between Tracks und Regions

### Indices

- **GIN-Index** for `to_tsvector(track_name || artist_name)` → fast Fulltext Search
- **HNSW-Index** for `embedding` (cosine, m=16, ef_construction=64) → fast Similarity Search

---

## Filestructure

```
catchyname-backend/
├── main.py        # FastAPI App
├── services.py    # Business Logic
├── schemas.py     # Pydantic-Models
├── db.py          # SQLAlchemy Engine + Session
├── Postgres/
│   └── schema.sql # Schema for DB-Init
├── Dockerfile
├── Dockerfile.pipeline
└── pyproject.toml
```

---

## API-Endpunkte

### `POST /insert_song/`

Adds a Track to the DB.

**Request Body** (`TrackInsert`):
```json
{
  "track_uri": "spotify:track:...",
  "track_name": "Song Title",
  "artist_name": "Artist",
  "artist_uri": "spotify:artist:...",
  "album_uri": "spotify:album:...",
  "popularity": 75.0,
  "x_coord": 1.23,
  "y_coord": -0.45,
  "embedding": [0.1, 0.2, ...]  // 128 Dims
}
```

**Response**: `{"status": "ok"}`

---

### `GET /search_song/{request}`

Fulltext Search over `track_name` and `artist_name`.
Max. 10 Results

**Example**: `GET /search_song/tame impala`

**Response**: List of `TrackResponse`-Objects (without `embedding`)

---

### `GET /get_similar/{track_uri}/{amount}`

Similarity Search: Finds `amount` closest tracks to the given one based on cosine similarity in the embedding space.

**Beispiel**: `GET /get_similar/spotify:track:xyz/5`

**Response**: List of `TrackResponse`-Objects (without `embedding`), sorted by similarity

---

## Pydantic-Schemas

File: [schemas.py](schemas.py)

- **`TrackResponse`** – Basic-Schema of all responses
- **`TrackInsert`** – Extends `TrackResponse` for `embedding: list[float]`

---

## Database Connection

File: [db.py](db.py)

Connection-URL is build with the .env file:

```
postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@db:5432/$POSTGRES_DB
```
---

## Deployment

### Docker

```bash
docker compose build backend 
docker compose up backend 
```

Runs on `localhost:8000`.

### Local (Development)

```bash
uv sync
uv run uvicorn main:app --reload
```

### Umgebungsvariablen

stored in .env.example, need to be changed for deployment

| Variable | Description |
|---|---|
| `POSTGRES_USER` | DB-User |
| `POSTGRES_PASSWORD` | DB-Password |
| `POSTGRES_DB` | DB-Name |