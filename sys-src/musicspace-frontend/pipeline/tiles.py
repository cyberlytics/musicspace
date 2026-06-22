import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from PIL import Image, ImageOps

from covers import cover_path

CELL = 128
ATLAS = 24
TILE_CAP = 512
QUALITY = 82
BG = (0, 0, 0)


@dataclass(frozen=True)
class Geom:
    """Atlas grid geometry."""

    atlas_cells: int
    cell: int

    def __post_init__(self):
        if self.atlas_cells <= 0 or self.cell <= 0:
            raise ValueError("atlas size and cell size must be positive")

    @property
    def per_row(self) -> int:
        return self.atlas_cells

    @property
    def per_atlas(self) -> int:
        return self.atlas_cells * self.atlas_cells

    @property
    def size(self) -> int:
        return self.atlas_cells * self.cell


def write_json(path: Path, obj) -> None:
    path.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )


def hilbert_d(n: int, x: int, y: int) -> int:
    """Hilbert index of cell x, y on a 2^k * 2^k grid."""
    d, s = 0, n // 2
    while s:
        rx = 1 if x & s else 0
        ry = 1 if y & s else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx:
                x, y = n - 1 - x, n - 1 - y
            x, y = y, x
        s //= 2
    return d


def clamp_grid_index(value: float, grid_n: int) -> int:
    return max(0, min(int(value * grid_n), grid_n - 1))


def build_tiles(pts, bounds, tile_cap) -> dict[tuple[int, int, int], list[int]]:
    """
    Adaptive popularity-LOD quadtree.

    Per tile: split into a n * n grid, keep the most popular point per occupied cell, cascade the rest into child quadrants.
    """
    grid_n = math.isqrt(tile_cap)
    minx, miny, maxx, maxy = bounds
    spanx = maxx - minx or 1.0
    spany = maxy - miny or 1.0
    tiles: dict[tuple[int, int, int], list[int]] = {}

    def recurse(idxs, z, tx, ty):
        tsx, tsy = spanx / (2**z), spany / (2**z)
        ox, oy = minx + tx * tsx, miny + ty * tsy
        idxs.sort(key=lambda i: pts[i]["popularity"], reverse=True)

        keep, overflow, occupied = [], [], set()
        for i in idxs:
            p = pts[i]
            cell = (
                clamp_grid_index((p["x"] - ox) / tsx, grid_n),
                clamp_grid_index((p["y"] - oy) / tsy, grid_n),
            )
            if cell in occupied:
                overflow.append(i)
            else:
                occupied.add(cell)
                keep.append(i)

        tiles[(z, tx, ty)] = keep
        if not overflow:
            return

        midx, midy = ox + tsx / 2, oy + tsy / 2
        quads: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i in overflow:
            p = pts[i]
            quads[(int(p["x"] >= midx), int(p["y"] >= midy))].append(i)
        for (qx, qy), sub in quads.items():
            recurse(sub, z + 1, 2 * tx + qx, 2 * ty + qy)

    recurse(list(range(len(pts))), 0, 0, 0)
    return tiles


def tile_depths(tiles, pts) -> dict[str, int]:
    """Map each track_uri to the zoom depth it appears at."""
    return {pts[i]["track_uri"]: z for (z, _, _), idxs in tiles.items() for i in idxs}


def tile_sort_key(tile):
    z, tx, ty = tile
    return z, hilbert_d(2**z, tx, ty)


def assign_cells(tiles, pts, geom: Geom):
    """
    Assign cover hashes to global atlas cells.

    Packed by zoom and then Hilbert tile order; each zoom has its own atlas boundaries and repeated covers within a zoom are only packed once.
    """
    cover_cell: dict[tuple[int, str], int] = {}
    cells: list[str | None] = []
    current_z = None

    for z, tx, ty in sorted(tiles, key=tile_sort_key):
        if z != current_z:
            while cells and len(cells) % geom.per_atlas:
                cells.append(None)
            current_z = z
        for i in sorted(
            tiles[(z, tx, ty)], key=lambda i: pts[i]["popularity"], reverse=True
        ):
            key = (z, pts[i]["artwork"])
            if key not in cover_cell:
                cover_cell[key] = len(cells)
                cells.append(pts[i]["artwork"])
    return cover_cell, cells


def load_cover_image(path: Path, cell_size: int) -> Image.Image:
    with Image.open(path) as im:
        im = im.convert("RGB")
        if im.size != (cell_size, cell_size):
            im = ImageOps.fit(
                im,
                (cell_size, cell_size),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
        return im


def build_atlases(cells, cache_dir: Path, out_dir: Path, geom: Geom) -> int:
    """Draw cached covers into webp atlases."""
    out_dir.mkdir(parents=True, exist_ok=True)
    atlas_count = math.ceil(len(cells) / geom.per_atlas) if cells else 0

    for atlas_idx in range(atlas_count):
        sheet = Image.new("RGB", (geom.size, geom.size), BG)
        start = atlas_idx * geom.per_atlas
        for gid in range(start, min(start + geom.per_atlas, len(cells))):
            artwork = cells[gid]
            if artwork is None:
                continue
            local = gid - start
            x, y = local % geom.per_row * geom.cell, local // geom.per_row * geom.cell
            try:
                sheet.paste(
                    load_cover_image(cover_path(cache_dir, artwork), geom.cell), (x, y)
                )
            except Exception as exc:
                print(f"  {artwork}: {exc}")
        sheet.save(out_dir / f"atlas_{atlas_idx}.webp", quality=QUALITY, method=6)

    return atlas_count


def write_outputs(
    out: Path, tiles, pts, cover_cell, geom: Geom, atlas_count, bounds, tile_cap
) -> int:
    """Write one JSON file per tile plus manifest.json."""
    tile_dir = out / "tiles"
    tile_dir.mkdir(parents=True, exist_ok=True)
    index = []

    for z, tx, ty in sorted(tiles):
        idxs = tiles[(z, tx, ty)]
        cell_ids = [cover_cell[(z, pts[i]["artwork"])] for i in idxs]
        atlas_ids = sorted({c // geom.per_atlas for c in cell_ids})
        write_json(
            tile_dir / f"tile_{z}_{tx}_{ty}.json",
            {
                "z": z,
                "x": tx,
                "y": ty,
                "atlases": atlas_ids,
                "id": [pts[i]["track_uri"] for i in idxs],
                "apple": [pts[i]["apple"] for i in idxs],
                "name": [pts[i]["name"] for i in idxs],
                "artist": [pts[i]["artist"] for i in idxs],
                "extra": [max(pts[i]["artist_count"] - 1, 0) for i in idxs],
                "px": [round(pts[i]["x"], 5) for i in idxs],
                "py": [round(pts[i]["y"], 5) for i in idxs],
                "pop": [pts[i]["popularity"] for i in idxs],
                "cell": cell_ids,
            },
        )
        index.append(
            {"z": z, "x": tx, "y": ty, "count": len(idxs), "atlases": atlas_ids}
        )

    write_json(
        out / "manifest.json",
        {
            "cover_count": len(cover_cell),
            "atlas": {
                "size": geom.size,
                "cell": geom.cell,
                "cells_per_row": geom.per_row,
                "cells_per_atlas": geom.per_atlas,
                "count": atlas_count,
            },
            "bounds": list(bounds),
            "max_z": max((z for z, _, _ in tiles), default=0),
            "max_popularity": max((p["popularity"] for p in pts), default=0),
            "tile_cap": tile_cap,
            "tiles": index,
        },
    )
    return len(index)
