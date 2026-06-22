import argparse
import sys
from pathlib import Path
import covers
import db
import tiles

DEFAULT_CACHE_DIR = Path(__file__).resolve().parent / "data" / "cached_covers"


def run(out: Path, cache: Path, *, size, workers, cell, atlas, tile_cap):
    geom = tiles.Geom(atlas, cell)
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)

    session = next(db.get_db())
    try:
        points = db.load_points(session)
        print(f"db: {len(points):,} placeable tracks")
        if not points:
            sys.exit("no placeable tracks")

        hashes = {p["artwork"] for p in points}
        print(f"covers: {len(hashes):,} unique -> {cache} ({size}px, {workers}w)")
        print(f"covers: {covers.fetch_all(hashes, cache, size, workers)}")

        before = len(points)
        points = [p for p in points if covers.has_cover(cache, p["artwork"])]
        print(f"covers: {len(points):,} kept, {before - len(points):,} dropped")
        if not points:
            sys.exit("no tracks with cached cover")

        xs = {p["x"] for p in points}
        ys = {p["y"] for p in points}
        bounds = (min(xs), min(ys), max(xs), max(ys))

        tile_map = tiles.build_tiles(points, bounds, tile_cap)
        print(f"tiles: {len(tile_map):,} across z=0-{max(z for z, _, _ in tile_map)}")
        written = db.write_tile_depths(session, tiles.tile_depths(tile_map, points))
        print(f"db: tile_depth written for {written:,} tracks")

        cover_cell, cells = tiles.assign_cells(tile_map, points, geom)
        atlas_count = tiles.build_atlases(cells, cache, out / "atlases", geom)
        print(
            f"wrote {atlas_count} atlases, {len(cover_cell):,} covers @ {geom.size}px"
        )

        n = tiles.write_outputs(
            out, tile_map, points, cover_cell, geom, atlas_count, bounds, tile_cap
        )
        print(f"wrote {n:,} tile files + manifest.json -> {out}/")
    finally:
        session.close()


def main():
    p = argparse.ArgumentParser(description="Build frontend covers, atlases and tiles.")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument(
        "--cache", type=Path, default=DEFAULT_CACHE_DIR, help="cover cache dir"
    )
    p.add_argument("--size", type=int, default=tiles.CELL, help="cover px for cache")
    p.add_argument("--workers", type=int, default=16)
    p.add_argument(
        "--cell", type=int, default=tiles.CELL, help="cover px for atlas cell"
    )
    p.add_argument(
        "--atlas", type=int, default=tiles.ATLAS, help="atlas size in cells per side"
    )
    p.add_argument("--tile-cap", type=int, default=tiles.TILE_CAP)
    a = p.parse_args()
    run(
        a.out,
        a.cache,
        size=a.size,
        workers=a.workers,
        cell=a.cell,
        atlas=a.atlas,
        tile_cap=a.tile_cap,
    )


if __name__ == "__main__":
    main()
