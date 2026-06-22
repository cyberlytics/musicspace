import os
import sys
import mmap
import re
from collections import defaultdict, Counter
import pandas as pd
import hdbscan
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.neighbors import KNeighborsClassifier
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from db import DATABASE_URL
from pipeline.utils import base62_to_hex, read_varint_mmap


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

DATA_DIR = os.path.join(BASE_DIR, "data")
REGIONS_DONE_FLAG = os.path.join(DATA_DIR, ".regions_done")

STOPWORDS = {
    "my",
    "the",
    "a",
    "an",
    "to",
    "of",
    "and",
    "in",
    "on",
    "for",
    "is",
    "i",
    "its",
    "it",
    "your",
    "our",
    "best",
    "mix",
    "playlist",
    "music",
    "songs",
    "top",
    "new",
    "good",
    "great",
    "love",
    "favorite",
    "favorites",
    "vol",
    "you",
    "me",
    "de",
    "la",
    "el",
    "le",
    "les",
    "all",
    "from",
    "post",
    "hey",
    "baby",
    "night",
}


def _extract_words(name: str) -> list[str]:
    """
    Extract words from a given title

    Returns:
        list: words in the title (not in STOPWORDS)
    """
    return [w for w in re.findall(r"[a-zA-Z]{4,}", name.lower()) if w not in STOPWORDS]


def load_tracks(db) -> pd.DataFrame:
    """
    Get tracks from db

    Returns:
        df: Pandas dataframe with track data
    """
    result = db.execute(
        text("SELECT track_uri, x_coord, y_coord, popularity FROM tracks")
    )
    df = pd.DataFrame(result.mappings().all())
    print(f"{len(df)} tracks loaded")
    return df


def cluster_tracks(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cluster tracks via HDBSCAN and NN

    Returns:
        df: Pandas dataframe with clustered tracks
    """
    coords = df[["x_coord", "y_coord"]].values
    n = len(coords)
    min_cluster_size = max(50, n // 200)
    min_samples = max(5, n // 2000)

    print(
        f"HDBSCAN: n={n}, min_cluster_size={min_cluster_size}, min_samples={min_samples}"
    )
    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=min_cluster_size, min_samples=min_samples, metric="euclidean"
    )
    labels = clusterer.fit_predict(coords)

    noise_mask = labels == -1
    if noise_mask.any():
        knn = KNeighborsClassifier(n_neighbors=1)
        knn.fit(coords[~noise_mask], labels[~noise_mask])
        labels[noise_mask] = knn.predict(coords[noise_mask])

    df = df.copy()
    df["cluster"] = labels
    print(f"{labels.max() + 1} clusters")
    return df


def label_clusters(df: pd.DataFrame, dataset_dir: str) -> dict[int, str]:
    """
    Label given clusters by names of the playlists tracks are in

    Returns:
        cluster_labels: [cluster number: label]
    """
    playlist_meta_bin = os.path.join(dataset_dir, "playlist_meta.bin")
    playlists_bin = os.path.join(dataset_dir, "playlists.bin")

    track_to_cluster = dict(zip(df["track_uri"], df["cluster"].astype(int)))
    hex_to_cluster = {
        bytes.fromhex(base62_to_hex(uri)): cid for uri, cid in track_to_cluster.items()
    }

    playlist_names: dict[bytes, str] = {}
    with open(playlist_meta_bin, "rb") as f:
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            pos = 0
            while pos + 16 <= len(mm):
                pid = bytes(mm[pos : pos + 16])
                pos += 16
                name_len, pos = read_varint_mmap(mm, pos)
                name = mm[pos : pos + name_len].decode("utf-8")
                pos += name_len
                owner_len, pos = read_varint_mmap(mm, pos)
                pos += owner_len
                playlist_names[pid] = name

    cluster_counters: dict[int, Counter] = defaultdict(Counter)
    with open(playlists_bin, "rb") as f:
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            pos = 0
            while pos + 16 <= len(mm):
                pid = bytes(mm[pos : pos + 16])
                pos += 16
                track_count, pos = read_varint_mmap(mm, pos)
                chunk = mm[pos : pos + track_count * 16]
                pos += track_count * 16

                matched = [
                    cluster_counters_val
                    for i in range(0, len(chunk), 16)
                    if (
                        cluster_counters_val := hex_to_cluster.get(
                            bytes(chunk[i : i + 16]), -1
                        )
                    )
                    != -1
                ]

                if matched:
                    words = _extract_words(playlist_names.get(pid, ""))
                    if words:
                        for cid in matched:
                            cluster_counters[cid].update(words)

    print(f"{len(cluster_counters)} clusters have word counters")

    all_words = {w for c in cluster_counters.values() for w in c}
    word_cluster_freq = {
        w: sum(1 for c in cluster_counters.values() if w in c) for w in all_words
    }

    cluster_labels: dict[int, str] = {}
    for cid, counter in cluster_counters.items():
        candidates = [w for w in counter if word_cluster_freq[w] >= 2]
        cluster_labels[cid] = (
            max(candidates, key=lambda w: counter[w] / word_cluster_freq[w])
            if candidates
            else "unknown"
        )

    for cid, label in sorted(cluster_labels.items()):
        print(f"  Cluster {cid:3d}: {label}")

    return cluster_labels


def build_regions(df: pd.DataFrame, cluster_labels: dict[int, str]) -> pd.DataFrame:
    """
    Convert dataframe with tracks and clusters mapping labels

    Return:
        regions: Labeled clusters
    """
    df = df.copy()
    df["label"] = df["cluster"].map(cluster_labels)

    per_cluster = (
        df[df["cluster"] != -1]
        .groupby("cluster", as_index=False)
        .agg(
            centroid_x=("x_coord", "mean"),
            centroid_y=("y_coord", "mean"),
            median_popularity=("popularity", "median"),
        )
    )
    per_cluster["label"] = per_cluster["cluster"].map(cluster_labels)

    regions = per_cluster.groupby("label", as_index=False).agg(
        centroid_x=("centroid_x", "mean"),
        centroid_y=("centroid_y", "mean"),
        popularity=("median_popularity", "median"),
    )
    regions["popularity"] = regions["popularity"].round().astype(int)
    regions.insert(0, "region_id", range(len(regions)))
    return regions


def save_regions(db, regions_df: pd.DataFrame):
    """
    Insert regions in db
    """
    db.execute(text("DELETE FROM regions"))
    db.execute(
        text(
            "INSERT INTO regions (region_id, label, centroid_x, centroid_y, popularity) "
            "VALUES (:region_id, :label, :centroid_x, :centroid_y, :popularity)"
        ),
        regions_df.to_dict("records"),
    )
    db.commit()
    print(f"{len(regions_df)} regions written to DB")


def save_plot(df: pd.DataFrame, regions_df: pd.DataFrame, out_dir: str):
    """
    Safe plot of clusters
    """
    fig, ax = plt.subplots(figsize=(12, 10))

    ax.scatter(
        df["x_coord"],
        df["y_coord"],
        c=df["cluster"],
        cmap="tab10",
        s=0.5,
        alpha=0.4,
        linewidths=0,
    )

    for _, row in regions_df.iterrows():
        ax.annotate(
            row["label"],
            (row["centroid_x"], row["centroid_y"]),
            fontsize=13,
            fontweight="bold",
            ha="center",
            va="center",
            bbox=dict(boxstyle="round,pad=0.3", fc="white", alpha=0.75),
        )

    ax.set_title("Music Space — Regions")
    ax.set_xlabel("x_coord")
    ax.set_ylabel("y_coord")
    ax.set_aspect("equal")

    out_path = os.path.join(out_dir, "regions_map.png")
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Plot saved → {out_path}")


def run(dataset_dir: str):
    """
    Run full regions pipeline
    """
    if os.path.exists(REGIONS_DONE_FLAG):
        print("Regions pipeline already completed.")
        return

    engine = create_engine(DATABASE_URL)
    Session = sessionmaker(bind=engine)
    db = Session()

    df = load_tracks(db)
    df = cluster_tracks(df)
    cluster_labels = label_clusters(df, dataset_dir)
    regions_df = build_regions(df, cluster_labels)

    print(regions_df.to_string(index=False))

    save_regions(db, regions_df)
    db.close()

    open(REGIONS_DONE_FLAG, "w").close()
    print("Regions pipeline done -> flag written.")

    save_plot(df, regions_df, DATA_DIR)


if __name__ == "__main__":
    dataset_dir = os.getenv("DATASET_DIR")
    if not dataset_dir:
        print("ERROR: DATASET_DIR env var not set")
        sys.exit(1)
    run(dataset_dir)
