import sys
import os
import pytest
import pandas as pd
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))

from utils import hex_to_base62, read_varint_mmap
from regions_pipeline import (
    _extract_words,
    cluster_tracks,
    build_regions,
    label_clusters,
    save_plot,
)

# ----- helpers -----


def write_varint(buf: bytearray, value: int):
    """
    Writes LEB128
    """
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            buf.append(byte | 0x80)
        else:
            buf.append(byte)
            break


def _make_region_bins(tmp_path, playlists_meta, playlists_tracks):
    """
    Creates bin with given data
    """
    meta_buf = bytearray()
    for pid, name in playlists_meta:
        meta_buf.extend(pid)
        name_enc = name.encode("utf-8")
        write_varint(meta_buf, len(name_enc))
        meta_buf.extend(name_enc)
        write_varint(meta_buf, 0)  # owner_len = 0

    lists_buf = bytearray()
    for pid, track_hexes in playlists_tracks:
        lists_buf.extend(pid)
        write_varint(lists_buf, len(track_hexes))
        for h in track_hexes:
            lists_buf.extend(bytes.fromhex(h))

    (tmp_path / "playlist_meta.bin").write_bytes(bytes(meta_buf))
    (tmp_path / "playlists.bin").write_bytes(bytes(lists_buf))


# ----- write_varint -----


def test_write_varint_single_byte():
    buf = bytearray()
    write_varint(buf, 42)
    val, _ = read_varint_mmap(buf, 0)
    assert val == 42


def test_write_varint_multi_byte():
    buf = bytearray()
    write_varint(buf, 300)
    assert buf == bytearray([0xAC, 0x02])
    val, _ = read_varint_mmap(buf, 0)
    assert val == 300


# ----- ----- –––––


def test_extract_words_filters_stopwords():
    words = _extract_words("My Best Playlist Ever")
    assert "ever" in words
    assert "best" not in words
    assert "playlist" not in words


def test_extract_words_min_length():
    words = _extract_words("pop rap emo electronic")
    assert "electronic" in words
    assert "pop" not in words
    assert "rap" not in words
    assert "emo" not in words


def test_extract_words_empty():
    assert _extract_words("") == []


# ----- cluster_tracks -----


def _make_clustered_df() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    cluster_a = rng.normal(loc=[0.0, 0.0], scale=0.1, size=(200, 2))
    cluster_b = rng.normal(loc=[10.0, 10.0], scale=0.1, size=(200, 2))
    coords = np.vstack([cluster_a, cluster_b])
    return pd.DataFrame(
        {
            "track_uri": [f"uri_{i}" for i in range(len(coords))],
            "x_coord": coords[:, 0],
            "y_coord": coords[:, 1],
        }
    )


def test_cluster_tracks_assigns_two_clusters():
    df = _make_clustered_df()
    result = cluster_tracks(df)
    assert "cluster" in result.columns
    assert result["cluster"].nunique() == 2
    assert (result["cluster"] >= 0).all()


def test_cluster_tracks_no_noise():
    df = _make_clustered_df()
    result = cluster_tracks(df)
    assert -1 not in result["cluster"].values


# ----- build_regions -----


def test_build_regions_merges_same_label():
    df = pd.DataFrame(
        {
            "track_uri": ["a", "b", "c", "d"],
            "x_coord": [0.0, 1.0, 10.0, 11.0],
            "y_coord": [0.0, 1.0, 10.0, 11.0],
            "popularity": [10, 20, 30, 40],
            "cluster": [0, 0, 1, 1],
        }
    )
    regions = build_regions(df, {0: "rock", 1: "rock"})
    assert len(regions) == 1
    assert regions.iloc[0]["label"] == "rock"


def test_build_regions_distinct_labels():
    df = pd.DataFrame(
        {
            "track_uri": ["a", "b", "c", "d"],
            "x_coord": [0.0, 1.0, 10.0, 11.0],
            "y_coord": [0.0, 1.0, 10.0, 11.0],
            "popularity": [10, 20, 30, 40],
            "cluster": [0, 0, 1, 1],
        }
    )
    regions = build_regions(df, {0: "rock", 1: "jazz"})
    assert len(regions) == 2
    assert set(regions["label"]) == {"rock", "jazz"}


def test_build_regions_centroid_position():
    df = pd.DataFrame(
        {
            "track_uri": ["a", "b"],
            "x_coord": [2.0, 4.0],
            "y_coord": [6.0, 8.0],
            "popularity": [10, 30],
            "cluster": [0, 0],
        }
    )
    regions = build_regions(df, {0: "chill"})
    assert regions.iloc[0]["centroid_x"] == pytest.approx(3.0)
    assert regions.iloc[0]["centroid_y"] == pytest.approx(7.0)


def test_build_regions_popularity_median():
    df = pd.DataFrame(
        {
            "track_uri": ["a", "b", "c"],
            "x_coord": [0.0, 1.0, 2.0],
            "y_coord": [0.0, 1.0, 2.0],
            "popularity": [10, 20, 90],
            "cluster": [0, 0, 0],
        }
    )
    regions = build_regions(df, {0: "rock"})
    assert regions.iloc[0]["popularity"] == 20


def test_build_regions_has_region_id():
    df = pd.DataFrame(
        {
            "track_uri": ["a", "b"],
            "x_coord": [0.0, 10.0],
            "y_coord": [0.0, 10.0],
            "popularity": [50, 60],
            "cluster": [0, 1],
        }
    )
    regions = build_regions(df, {0: "rock", 1: "jazz"})
    assert list(regions["region_id"]) == [0, 1]


# ----- label_clusters -----


def test_label_clusters_assigns_correct_labels(tmp_path):
    hex0 = "00000000000000000000000000000001"
    hex1 = "00000000000000000000000000000002"
    hex2 = "00000000000000000000000000000003"

    df = pd.DataFrame(
        {
            "track_uri": [
                hex_to_base62(hex0),
                hex_to_base62(hex1),
                hex_to_base62(hex2),
            ],
            "x_coord": [0.0, 1.0, 10.0],
            "y_coord": [0.0, 1.0, 10.0],
            "cluster": [0, 0, 1],
        }
    )

    pid1, pid2, pid3 = b"\x01" * 16, b"\x02" * 16, b"\x03" * 16
    _make_region_bins(
        tmp_path,
        playlists_meta=[
            (pid1, "kpop rock festival"),
            (pid2, "kpop twice"),
            (pid3, "rock metal classic"),
        ],
        playlists_tracks=[
            (pid1, [hex0, hex2]),
            (pid2, [hex2]),
            (pid3, [hex0, hex1]),
        ],
    )

    labels = label_clusters(df, str(tmp_path))
    assert labels[0] == "rock"
    assert labels[1] == "kpop"


def test_label_clusters_unknown_when_no_candidates(tmp_path):
    hex0 = "00000000000000000000000000000001"
    hex1 = "00000000000000000000000000000002"

    df = pd.DataFrame(
        {
            "track_uri": [hex_to_base62(hex0), hex_to_base62(hex1)],
            "x_coord": [0.0, 10.0],
            "y_coord": [0.0, 10.0],
            "cluster": [0, 1],
        }
    )

    pid1, pid2 = b"\x01" * 16, b"\x02" * 16
    _make_region_bins(
        tmp_path,
        playlists_meta=[
            (pid1, "rock metal classic"),
            (pid2, "kpop twice vibes"),
        ],
        playlists_tracks=[
            (pid1, [hex0]),
            (pid2, [hex1]),
        ],
    )

    labels = label_clusters(df, str(tmp_path))
    assert labels[0] == "unknown"
    assert labels[1] == "unknown"


# ----- save_plot -----


def test_save_plot_creates_png(tmp_path):
    df = pd.DataFrame(
        {
            "track_uri": ["a", "b", "c", "d"],
            "x_coord": [0.0, 1.0, 10.0, 11.0],
            "y_coord": [0.0, 1.0, 10.0, 11.0],
            "cluster": [0, 0, 1, 1],
        }
    )
    regions_df = pd.DataFrame(
        {
            "region_id": [0, 1],
            "label": ["rock", "jazz"],
            "centroid_x": [0.5, 10.5],
            "centroid_y": [0.5, 10.5],
        }
    )

    save_plot(df, regions_df, str(tmp_path))

    png = tmp_path / "regions_map.png"
    assert png.exists()
    assert png.stat().st_size > 0
