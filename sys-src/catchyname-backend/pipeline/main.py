import pandas as pd
import numpy as np
import json
from gensim.models import Word2Vec
from gensim.test.utils import common_texts
import sys
import os
import umap

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from services import *
from schemas import *
from db import *
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import kagglehub

DATA_DIR = os.path.join(BASE_DIR, "data")
CACHE_PATH = os.path.join(DATA_DIR, "datasets", "himanshuwagh", "spotify-million", "versions", "1", "data")
DONE_FLAG = os.path.join(DATA_DIR, ".pipeline_done")
UMAP_SAMPLE_SIZE = 100_000

def download_dataset():
    """
    Downloads the One Million Playlist Dataset from Kaggle
    """

    if not os.path.exists(CACHE_PATH) or not os.listdir(CACHE_PATH):
        print("Start Download:")
        os.environ["KAGGLEHUB_CACHE"] = DATA_DIR
        path = kagglehub.dataset_download("himanshuwagh/spotify-million")
    else:
        print("Dataset is downloaded already")
        path = CACHE_PATH

    print("Path to dataset files:", path)


class PlaylistCorpus:
    """
    Iterates playlist for playlist
    """
    def __iter__(self):
        for filename in sorted(os.listdir(CACHE_PATH)):
            if not filename.endswith(".json"):
                continue
            with open(os.path.join(CACHE_PATH, filename)) as f:
                data = json.load(f)
            for playlist in data["playlists"]:
                yield [track["track_uri"][14:] for track in playlist["tracks"]]

def train_embedding_model(generator: PlaylistCorpus, save_model = True):
    """
    Train Embedding model iterative
    """
    print("Train Embedding Model:")
    model = Word2Vec(
        sentences=generator,
        vector_size=40,
        window=5,
        min_count=1,
        workers=4
    )
    print("Training finished")

    if save_model:
        model.save("embedding.model")
        print("Model saved")

    return model

def compute_umap(model):
    """
    Compute UMAP 2D coordinates for all track vectors.
    Fits on a sample, projects remaining tracks via transform().
    """
    words = list(model.wv.index_to_key)
    vectors = np.array([model.wv[word] for word in words])

    reducer = umap.UMAP(n_components=2, metric="cosine", random_state=42, low_memory=True)

    if len(words) > UMAP_SAMPLE_SIZE:
        sample_idx = np.random.choice(len(words), UMAP_SAMPLE_SIZE, replace=False)
        reducer.fit(vectors[sample_idx])
        embedding = reducer.transform(vectors)
    else:
        embedding = reducer.fit_transform(vectors)

    del vectors

    return pd.DataFrame({
        "track_uri": words,
        "x": embedding[:, 0],
        "y": embedding[:, 1]
    })

def process_file(filename, coords_df, model):
    """
    Process a single JSON slice and return merged DataFrame
    """
    data = json.load(open(os.path.join(CACHE_PATH, filename)))
    playlists = pd.DataFrame(data["playlists"])

    songs = pd.concat([pd.DataFrame(song) for song in playlists["tracks"]], ignore_index=True)

    popularity = playlists["tracks"].explode().apply(pd.Series)["track_uri"].value_counts().reset_index()
    popularity.columns = ["track_uri", "popularity"]

    songs = songs.merge(popularity, on="track_uri", how="left")
    songs = songs.drop_duplicates(subset=["track_uri"])

    songs["track_uri"] = songs["track_uri"].str.replace("spotify:track:", "")
    songs["artist_uri"] = songs["artist_uri"].str.replace("spotify:artist:", "")
    songs["album_uri"] = songs["album_uri"].str.replace("spotify:album:", "")

    songs["embedding"] = [model.wv[uri].tolist() for uri in songs["track_uri"]]
    songs = songs.merge(coords_df, on="track_uri", how="left")

    return songs


def save_to_db(db, songs):
    """
    Save songs DataFrame to DB
    """
    for _, song in songs.iterrows():
        insert_track(db, TrackInsert(
            track_uri=song["track_uri"],
            track_name=song["track_name"],
            artist_name=song["artist_name"],
            artist_uri=song["artist_uri"],
            album_uri=song["album_uri"],
            popularity=song["popularity"],
            x_coord=song["x"],
            y_coord=song["y"],
            embedding=song["embedding"]
        ))


def import_dataset(model):
    """
    Full pipeline: load model, compute UMAP, process files, save to DB
    """
    if model is None:
        model = Word2Vec.load("embedding.model")

    db = next(get_db())

    print("Computing UMAP...")
    coords_df = compute_umap(model)
    print("UMAP done")

    for filename in sorted(os.listdir(CACHE_PATH)):
        if not filename.endswith(".json"):
            continue
        print(f"Processing {filename}...")
        songs = process_file(filename, coords_df, model)
        save_to_db(db, songs)
        print(f"✓ {filename} ({len(songs)} songs)")

    db.close()
    print("✓ All done")


if __name__ == "__main__":
    if os.path.exists(DONE_FLAG):
        print("Pipeline already completed, skipping.")
        sys.exit(0)

    download_dataset()
    model = train_embedding_model(PlaylistCorpus())
    import_dataset(model)

    open(DONE_FLAG, "w").close()
    print("Pipeline done — flag written.")