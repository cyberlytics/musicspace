import json
import os
import sys
import pytest
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from covers import cover_path
from tiles import (
    Geom,
    assign_cells,
    build_atlases,
    build_tiles,
    clamp_grid_index,
    hilbert_d,
    tile_depths,
    write_outputs,
)

BOUNDS = (0.0, 0.0, 1.0, 1.0)


def make_point(
    uri, x, y, pop, artwork="hash00", apple=None, name="n", artist="a", artist_count=1
):
    return {
        "track_uri": uri,
        "apple": apple,
        "name": name,
        "artist": artist,
        "artist_count": artist_count,
        "popularity": pop,
        "x": x,
        "y": y,
        "artwork": artwork,
    }


# ── Geom ──────────────────────────────────────────────────────────────────────


def test_geom_geometry():
    g = Geom(atlas_cells=24, cell=128)
    assert g.per_row == 24
    assert g.per_atlas == 24 * 24
    assert g.size == 24 * 128


def test_geom_rejects_nonpositive():
    with pytest.raises(ValueError):
        Geom(0, 128)
    with pytest.raises(ValueError):
        Geom(24, 0)


# ── hilbert / grid helpers ─────────────────────────────────────────────────────


def test_hilbert_origin_is_zero():
    assert hilbert_d(4, 0, 0) == 0


def test_hilbert_is_a_bijection_on_grid():
    n = 8
    seen = {hilbert_d(n, x, y) for x in range(n) for y in range(n)}
    assert seen == set(range(n * n))


def test_clamp_grid_index_bounds():
    assert clamp_grid_index(-0.5, 32) == 0
    assert clamp_grid_index(1.5, 32) == 31
    assert clamp_grid_index(0.5, 32) == 16


# ── build_tiles ─────────────────────────────────────────────────────────────


def test_every_point_lands_in_exactly_one_tile():
    pts = [make_point(f"t{i}", i / 50, (i * 7 % 50) / 50, i % 100) for i in range(200)]
    tiles_map = build_tiles(pts, BOUNDS, tile_cap=2000)
    placed = [i for idxs in tiles_map.values() for i in idxs]
    assert sorted(placed) == list(range(len(pts)))


def test_more_popular_point_wins_a_shared_cell():
    pts = [make_point("a", 0.10, 0.10, 90), make_point("b", 0.11, 0.11, 10)]
    tiles_map = build_tiles(pts, BOUNDS, tile_cap=4)  # grid_n = 2
    assert tiles_map[(0, 0, 0)] == [0]
    deeper = [i for (z, _, _), idxs in tiles_map.items() if z > 0 for i in idxs]
    assert deeper == [1]


def test_tile_cap_bounds_points_per_tile():
    pts = [make_point(f"t{i}", i / 1000, 0.5, 50) for i in range(40)]
    tiles_map = build_tiles(pts, BOUNDS, tile_cap=4)
    assert len(tiles_map[(0, 0, 0)]) <= 4


# ── tile_depths ───────────────────────────────────────────────────────────────


def test_tile_depths_map_every_track_to_its_tile_zoom():
    pts = [make_point(f"t{i}", i / 50, (i * 11 % 50) / 50, i % 100) for i in range(120)]
    tiles_map = build_tiles(pts, BOUNDS, tile_cap=64)
    depths = tile_depths(tiles_map, pts)

    assert set(depths) == {p["track_uri"] for p in pts}
    for (z, _, _), idxs in tiles_map.items():
        for i in idxs:
            assert depths[pts[i]["track_uri"]] == z


# ── assign_cells ──────────────────────────────────────────────────────────────


def test_assign_cells_dedupes_shared_artwork_within_a_zoom():
    pts = [
        make_point("a", 0.1, 0.1, 90, artwork="shared"),
        make_point("b", 0.9, 0.9, 80, artwork="shared"),
    ]
    tiles_map = build_tiles(pts, BOUNDS, tile_cap=4)
    cover_cell, cells = assign_cells(tiles_map, pts, Geom(2, 128))
    assert cover_cell[(0, "shared")] == 0
    assert cells == ["shared"]


def test_assign_cells_pads_to_atlas_boundary_between_zooms():
    geom = Geom(2, 128)
    pts = [make_point(f"t{i}", i / 30, (i * 5 % 30) / 30, 100 - i) for i in range(30)]
    tiles_map = build_tiles(pts, BOUNDS, tile_cap=1)
    _, cells = assign_cells(tiles_map, pts, geom)
    assert None in cells
    starts = [
        i
        for i, c in enumerate(cells)
        if c is not None and (i == 0 or cells[i - 1] is None)
    ]
    assert all(i % geom.per_atlas == 0 for i in starts)


# ── build_atlases ─────────────────────────────────────────────────────────────


def seed_cover(cache_dir, h, size=128):
    p = cover_path(cache_dir, h)
    p.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (size, size), (10, 20, 30)).save(p, "JPEG")


def test_build_atlases_writes_one_sheet_per_full_or_partial_batch(tmp_path):
    geom = Geom(2, 128)
    cache_dir = tmp_path / "cache"
    for h in ("h1", "h2", "h3", "h4", "h5"):
        seed_cover(cache_dir, h)
    out = tmp_path / "atlases"

    n = build_atlases(["h1", "h2", "h3", "h4", "h5"], cache_dir, out, geom)
    assert n == 2
    assert (out / "atlas_0.webp").exists()
    assert (out / "atlas_1.webp").exists()
    with Image.open(out / "atlas_0.webp") as im:
        assert im.size == (geom.size, geom.size)


def test_build_atlases_tolerates_missing_cover(tmp_path):
    geom = Geom(2, 128)
    cache_dir = tmp_path / "cache"
    seed_cover(cache_dir, "present")
    out = tmp_path / "atlases"

    n = build_atlases(["present", "missing"], cache_dir, out, geom)
    assert n == 1
    assert (out / "atlas_0.webp").exists()


# ── write_outputs ─────────────────────────────────────────────────────────────


def test_write_outputs_produces_tiles_and_manifest(tmp_path):
    geom = Geom(2, 128)
    pts = [
        make_point(
            "trackA",
            0.2,
            0.2,
            90,
            artwork="h1",
            apple=111,
            name="A",
            artist="X",
            artist_count=3,
        ),
        make_point(
            "trackB",
            0.8,
            0.8,
            50,
            artwork="h2",
            apple=None,
            name="B",
            artist="Y",
            artist_count=1,
        ),
    ]
    tiles_map = build_tiles(pts, BOUNDS, tile_cap=4)
    cover_cell, _ = assign_cells(tiles_map, pts, geom)

    out = tmp_path / "out"
    count = write_outputs(out, tiles_map, pts, cover_cell, geom, 1, BOUNDS, 4)
    assert count == len(tiles_map)

    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["atlas"]["cells_per_atlas"] == geom.per_atlas
    assert manifest["bounds"] == list(BOUNDS)
    assert manifest["max_popularity"] == 90
    assert manifest["cover_count"] == len(cover_cell)
    assert len(manifest["tiles"]) == count

    root = json.loads((out / "tiles" / "tile_0_0_0.json").read_text())
    n = len(root["id"])
    for key in ("apple", "name", "artist", "extra", "px", "py", "pop", "cell"):
        assert len(root[key]) == n

    assert root["extra"][root["id"].index("trackA")] == 2
    assert root["extra"][root["id"].index("trackB")] == 0
    assert 111 in root["apple"] and None in root["apple"]
