import numpy as np
import pandas as pd
from gensim.models import Word2Vec
from gensim.models.callbacks import CallbackAny2Vec
import sys
import os
import mmap
import umap
import kagglehub
from utils import hex_to_base62, read_varint_mmap

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from services import insert_tracks_batch
from schemas import TrackInsert, ArtistBase, AlbumBase
from db import get_db

DATA_DIR = os.path.join(BASE_DIR, "data")

DATASET_DIR    = os.getenv("DATASET_DIR", None)
PLAYLISTS_BIN  = None   # limit of playlists
TRACK_META_BIN = None   # limit of songs
DONE_FLAG    = os.path.join(DATA_DIR, ".pipeline_done")

UMAP_SAMPLE_SIZE  = 100_000
BATCH_SIZE        = 1_000

# Set via env
PLAYLIST_LIMIT = int(os.getenv("PLAYLIST_LIMIT", 0)) or None
TRACK_LIMIT    = int(os.getenv("TRACK_LIMIT", 0)) or None


class _W2VProgress(CallbackAny2Vec):
    """
    Feedback für embedding training
    """
    def __init__(self):
        self._epoch = 0

    def on_epoch_end(self, model):
        self._epoch += 1
        print(f"Word2Vec epoch {self._epoch} done")

class PlaylistCorpus:
    """
    Iterates playlists.bin sequentially
    """
    def __iter__(self):
        count = 0
        with open(PLAYLISTS_BIN, "rb") as f:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                pos = 0
                while pos + 16 <= len(mm):
                    pos += 16  # skip
                    track_count, pos = read_varint_mmap(mm, pos)
                    raw = np.frombuffer(mm[pos:pos + track_count * 16], dtype=np.uint8).reshape(-1, 16)
                    track_ids = [bytes(row).hex() for row in raw]
                    pos += track_count * 16
                    count += 1
                    yield track_ids
                    if PLAYLIST_LIMIT and count >= PLAYLIST_LIMIT:
                        break


def download_dataset() -> str:
    """
    Download dataset from kaggle

    Returns:
        path: path to the downloaded dataset
    """
    os.environ["KAGGLEHUB_CACHE"] = DATA_DIR
    print("Downloading dataset...")
    path = kagglehub.dataset_download("mattisschulte/spotify-playlist-dataset")
    print("Path to dataset files:", path)
    return path

def train_embedding_model(corpus: PlaylistCorpus, save_model=True):
    """
    Train Word2Vec embedding model

    Returns:
        model: embedding model
    """

    print(f"Word2Vec: (PLAYLIST_LIMIT={PLAYLIST_LIMIT})")
    workers = int(os.getenv("W2V_WORKERS", 4))
    model = Word2Vec(
        sentences=corpus,
        vector_size=40,
        window=5,
        min_count=1,
        workers=workers,
        callbacks=[_W2VProgress()],
    )
    print(f"Word2Vec done")

    if save_model:
        model.save("embedding.model")
        print("Model saved")

    return model


def compute_umap(model):
    """
    Fit and compute UMAP
    """
    words   = list(model.wv.index_to_key)
    vectors = np.array([model.wv[word] for word in words])

    print(f"UMAP: fitting {len(words)} tracks")

    reducer = umap.UMAP(n_components=2, metric="cosine", low_memory=True)

    if len(words) > UMAP_SAMPLE_SIZE:
        sample_idx = np.random.choice(len(words), UMAP_SAMPLE_SIZE, replace=False)
        print(f"sample fit on {UMAP_SAMPLE_SIZE} points")
        reducer.fit(vectors[sample_idx])
        print(f"transforming {len(words)} points")
        embedding = reducer.transform(vectors)
    else:
        embedding = reducer.fit_transform(vectors)

    del vectors
    print(f"UMAP done")

    return pd.DataFrame({
        "track_uri": words,
        "x": embedding[:, 0],
        "y": embedding[:, 1]
    })


def parse_track_record(mm, pos: int) -> tuple[dict, int]:
    """
    Parse one record from track_meta.bin

    Returns:
        (fields, new_pos): new record and position
    """
    hex_id = mm[pos:pos+16].hex()
    pos += 16

    apple_len, pos = read_varint_mmap(mm, pos)
    apple_raw = mm[pos:pos+apple_len].decode("ascii") if apple_len > 0 else None
    pos += apple_len

    isrc_raw = mm[pos:pos+12]
    isrc = isrc_raw.decode("ascii", errors="ignore").strip("\x00") or None
    pos += 12

    album_hex = mm[pos:pos+16].hex()
    pos += 16

    name_len, pos = read_varint_mmap(mm, pos)
    track_name = mm[pos:pos+name_len].decode("utf-8")
    pos += name_len

    album_len, pos = read_varint_mmap(mm, pos)
    album_name = mm[pos:pos+album_len].decode("utf-8")
    pos += album_len

    artist_count, pos = read_varint_mmap(mm, pos)
    artists = []
    for _ in range(artist_count):
        artist_hex = mm[pos:pos+16].hex()
        pos += 16
        artist_name_len, pos = read_varint_mmap(mm, pos)
        artist_name = mm[pos:pos+artist_name_len].decode("utf-8")
        pos += artist_name_len
        artists.append(ArtistBase(
            artist_uri=hex_to_base62(artist_hex),
            artist_name=artist_name
        ))

    popularity, pos = read_varint_mmap(mm, pos)

    artwork_len, pos = read_varint_mmap(mm, pos)
    artwork_hash = mm[pos:pos+artwork_len].decode("ascii") if artwork_len > 0 else None
    pos += artwork_len

    return {
        "hex_id":       hex_id,
        "apple_int":    int(apple_raw) if apple_raw else None,
        "isrc":         isrc,
        "album_hex":    album_hex,
        "track_name":   track_name,
        "album_name":   album_name,
        "artists":      artists,
        "popularity":   popularity,
        "artwork_hash": artwork_hash,
    }, pos


def build_track_insert(record: dict, coords_index, model) -> TrackInsert:
    """
    Build TrackInsert from parsed records and UMAP coords and embedding

    Returns:
        TrackInsert: Track ready to insert
    """
    coords = coords_index.loc[record["hex_id"]]
    return TrackInsert(
        track_uri=hex_to_base62(record["hex_id"]),
        track_uri_apple=record["apple_int"],
        isrc=record["isrc"],
        track_name=record["track_name"],
        album=AlbumBase(
            album_uri=hex_to_base62(record["album_hex"]),
            album_name=record["album_name"],
            artwork_hash=record["artwork_hash"],
        ),
        popularity=record["popularity"],
        x_coord=float(coords["x"]),
        y_coord=float(coords["y"]),
        embedding=model.wv[record["hex_id"]].tolist(),
        artists=record["artists"]
    )


def import_dataset(model):
    """
    Stream track_meta.bin sequentially, insert tracks with embeddings and coords to DB
    """
    if model is None:
        model = Word2Vec.load("embedding.model")

    print("Computing UMAP...")
    coords_df = compute_umap(model)
    coords_index = coords_df.set_index("track_uri")
    print(f"UMAP done — {len(coords_index)} tracks")

    db = next(get_db())
    inserted = 0
    batch = []

    with open(TRACK_META_BIN, "rb") as f:
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            pos = 0
            while pos + 16 <= len(mm):
                record, pos = parse_track_record(mm, pos)

                if record["hex_id"] not in coords_index.index:
                    continue

                batch.append(build_track_insert(record, coords_index, model))
                inserted += 1

                if len(batch) >= BATCH_SIZE:
                    insert_tracks_batch(db, batch)
                    db.commit()
                    batch = []
                    print(f"  {inserted} inserted")

                if TRACK_LIMIT and inserted >= TRACK_LIMIT:
                    break

    if batch:
        insert_tracks_batch(db, batch)
        db.commit()

    db.close()
    print(f"Done — {inserted} tracks inserted")


def run(dataset_dir: str | None = None) -> str:
    """
    Run full Pipeline

    Returns:
        resolved: path to dataset
    """
    global PLAYLISTS_BIN, TRACK_META_BIN

    resolved = dataset_dir or DATASET_DIR or download_dataset()

    if os.path.exists(DONE_FLAG):
        print("Track pipeline already completed")
        return resolved

    PLAYLISTS_BIN  = os.path.join(resolved, "playlists.bin")
    TRACK_META_BIN = os.path.join(resolved, "track_meta.bin")

    model = train_embedding_model(PlaylistCorpus())
    import_dataset(model)

    open(DONE_FLAG, "w").close()
    print("Track pipeline done —> writing flag")
    return resolved


if __name__ == "__main__":
    run()