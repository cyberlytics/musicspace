import sys
import os
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))

from utils import hex_to_base62
from main_pipeline import (
    train_embedding_model,
    compute_umap,
    parse_track_record,
    build_track_insert,
)
from gensim.models import Word2Vec

# ----- helpers -----


class PlaylistCorpusMock:
    def __iter__(self):
        for playlist in [["aaa", "bbb"], ["aaa", "ccc"], ["bbb", "ddd"]]:
            yield playlist


def write_varint(buf: bytearray, value: int):
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            buf.append(byte | 0x80)
        else:
            buf.append(byte)
            break


def write_str(buf: bytearray, s: str):
    encoded = s.encode("utf-8")
    write_varint(buf, len(encoded))
    buf.extend(encoded)


def make_track_record(
    track_id: bytes = bytes(16),
    apple_id: str | None = None,
    isrc: str = "USUM71700699",
    album_id: bytes = bytes(16),
    track_name: str = "Test Track",
    album_name: str = "Test Album",
    artists: list[tuple[bytes, str]] = [(bytes(16), "Test Artist")],
    popularity: int = 42,
    artwork_hash: str | None = None,
) -> bytearray:
    buf = bytearray()
    buf.extend(track_id)
    if apple_id:
        write_varint(buf, len(apple_id))
        buf.extend(apple_id.encode("ascii"))
    else:
        write_varint(buf, 0)
    buf.extend(isrc.encode("ascii"))
    buf.extend(album_id)
    write_str(buf, track_name)
    write_str(buf, album_name)
    write_varint(buf, len(artists))
    for artist_id, artist_name in artists:
        buf.extend(artist_id)
        write_str(buf, artist_name)
    write_varint(buf, popularity)
    if artwork_hash:
        write_varint(buf, len(artwork_hash))
        buf.extend(artwork_hash.encode("ascii"))
    else:
        write_varint(buf, 0)
    return buf


# ----- model_training -----


def test_train_embedding_model():
    model = train_embedding_model(PlaylistCorpusMock(), save_model=False)
    assert isinstance(model, Word2Vec)
    assert "aaa" in model.wv


def test_compute_umap():
    model = train_embedding_model(PlaylistCorpusMock(), save_model=False)
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = compute_umap(model)
    assert set(df.columns) == {"track_uri", "x", "y"}
    assert len(df) == 4  # aaa, bbb, ccc, ddd


# ----- parsing -----


def test_parse_track_record_fields():
    track_id = bytes.fromhex("bfe8cf67df8f46ae999a341add9f100b")
    buf = make_track_record(
        track_id=track_id,
        apple_id="1234567890",
        track_name="My Song",
        album_name="My Album",
        artists=[(bytes(16), "Artist One")],
        popularity=30,
        artwork_hash="abc123",
    )
    record, pos = parse_track_record(buf, 0)

    assert record["hex_id"] == "bfe8cf67df8f46ae999a341add9f100b"
    assert record["apple_int"] == 1234567890
    assert record["isrc"] == "USUM71700699"
    assert record["track_name"] == "My Song"
    assert record["album_name"] == "My Album"
    assert record["popularity"] == 30
    assert record["artwork_hash"] == "abc123"
    assert len(record["artists"]) == 1
    assert record["artists"][0].artist_name == "Artist One"
    assert pos == len(buf)


def test_parse_track_record_no_optional_fields():
    buf = make_track_record(apple_id=None, artwork_hash=None)
    record, _ = parse_track_record(buf, 0)
    assert record["apple_int"] is None
    assert record["artwork_hash"] is None


# ----- insertion -----


def test_build_track_insert():
    model = train_embedding_model(PlaylistCorpusMock(), save_model=False)
    coords_index = pd.DataFrame(
        {
            "track_uri": ["aaa"],
            "x": [1.0],
            "y": [2.0],
        }
    ).set_index("track_uri")

    from schemas import ArtistBase

    record = {
        "hex_id": "aaa",
        "apple_int": None,
        "isrc": "USUM71700699",
        "album_hex": "bbb",
        "track_name": "Song",
        "album_name": "Album",
        "artists": [ArtistBase(artist_uri="x" * 22, artist_name="Artist")],
        "popularity": 10,
        "artwork_hash": None,
    }
    track = build_track_insert(record, coords_index, model)
    assert track.track_uri == hex_to_base62("aaa")
    assert track.isrc == "USUM71700699"
    assert track.album.album_uri == hex_to_base62("bbb")
    assert track.album.album_name == "Album"
    assert track.x_coord == 1.0
    assert track.y_coord == 2.0
    assert len(track.embedding) == 40
    assert track.artists[0].artist_name == "Artist"
