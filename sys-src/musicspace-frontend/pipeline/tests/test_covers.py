import io
import os
import sys
import time
import requests
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from covers import (
    cover_path,
    has_cover,
    fetch_one,
    fetch_all
)


# ── cache layout ──────────────────────────────────────────────────────────────

def test_cover_path_shards_by_last_two_chars():
    assert cover_path("/c", "abcd12").as_posix() == "/c/12/abcd12.jpg"


def test_has_cover(tmp_path):
    assert not has_cover(tmp_path, "abcd12")
    p = cover_path(tmp_path, "abcd12")
    p.parent.mkdir(parents=True)
    p.write_bytes(b"x")
    assert has_cover(tmp_path, "abcd12")
    assert not has_cover(tmp_path, "")


# ── fetch_one ─────────────────────────────────────────────────────────────────

def fake_get(*responses):
    """requests.get replacement that returns/raises each response in order."""
    seq = list(responses)

    def get(url, timeout=None):
        r = seq.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    return get


class FakeResp:
    def __init__(self, status, content=b""):
        self.status_code = status
        self.content = content


def jpeg_bytes(size=300):
    buf = io.BytesIO()
    Image.new("RGB", (size, size), (1, 2, 3)).save(buf, "JPEG")
    return buf.getvalue()


def test_fetch_one_downloads_downscales_and_saves(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "get", fake_get(FakeResp(200, jpeg_bytes())))
    assert fetch_one("aa11", tmp_path, size=64) == "ok"

    path = cover_path(tmp_path, "aa11")
    with Image.open(path) as im:
        assert im.size == (64, 64)
    assert not path.with_suffix(".jpg.tmp").exists()


def test_fetch_one_skips_existing(tmp_path, monkeypatch):
    path = cover_path(tmp_path, "bb22")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"existing")

    def fail_if_called(*a, **k):
        raise AssertionError("should not hit network")

    monkeypatch.setattr(requests, "get", fail_if_called)
    assert fetch_one("bb22", tmp_path, 64) == "skip"


def test_fetch_one_http_error_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "get", fake_get(FakeResp(404)))
    assert fetch_one("cc33", tmp_path, 64) == "http-404"
    assert not cover_path(tmp_path, "cc33").exists()


def test_fetch_one_bad_image_body(tmp_path, monkeypatch):
    monkeypatch.setattr(requests, "get", fake_get(FakeResp(200, b"not a jpeg")))
    assert fetch_one("dd44", tmp_path, 64) == "bad-image"


def test_fetch_one_retries_429_then_succeeds(tmp_path, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    monkeypatch.setattr(requests, "get", fake_get(FakeResp(429), FakeResp(200, jpeg_bytes())))
    assert fetch_one("ee55", tmp_path, 64) == "ok"


def test_fetch_one_gives_up_after_retries(tmp_path, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    monkeypatch.setattr(requests, "get", fake_get(*[FakeResp(429)] * 4))
    assert fetch_one("ff66", tmp_path, 64, retries=4) == "too-many-retries"


# ── fetch_all ─────────────────────────────────────────────────────────────────

def test_fetch_all_counts_results_and_skips_blank_hashes(tmp_path, monkeypatch):
    monkeypatch.setattr("covers.fetch_one", lambda h, c, s, **kw: "ok")
    counts = fetch_all(["a", "b", "", "c"], tmp_path, size=64, workers=2)
    assert counts == {"ok": 3}