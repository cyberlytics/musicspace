import io
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Iterable

import requests
from PIL import Image

CDN = "https://i.scdn.co/image/"


def cover_path(cache_dir, h) -> Path:
    return Path(cache_dir) / h[-2:] / f"{h}.jpg"


def has_cover(cache_dir, h) -> bool:
    return bool(h) and cover_path(cache_dir, h).exists()


def fetch_one(h, cache_dir, size, retries=4) -> str:
    """Download, downscale and atomically cache one cover."""
    path = cover_path(cache_dir, h)
    if path.exists():
        return "skip"
    path.parent.mkdir(parents=True, exist_ok=True)

    delay = 1.0
    for _ in range(retries):
        try:
            r = requests.get(CDN + h, timeout=20)
        except requests.RequestException:
            time.sleep(delay)
            delay *= 2
            continue

        if r.status_code == 200:
            try:
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                tmp = path.with_suffix(".jpg.tmp")
                img.resize((size, size), Image.LANCZOS).save(
                    tmp, "JPEG", quality=85)
                os.replace(tmp, path)
                return "ok"
            except Exception:
                return "bad-image"
        elif r.status_code == 429:
            time.sleep(delay)
            delay *= 2
            continue
        return f"http-{r.status_code}"
    return "too-many-retries"


def fetch_all(hashes: Iterable[str], cache_dir, size=128, workers=16, log_every=25000) -> dict[str, int]:
    """Fetch every hash concurrently; return status counts."""
    hashes = {h for h in hashes if h}
    os.makedirs(cache_dir, exist_ok=True)
    counts: Counter[str] = Counter()
    total = len(hashes)

    with ThreadPoolExecutor(workers) as pool:
        futures = [pool.submit(fetch_one, h, cache_dir, size) for h in hashes]
        try:
            for done, fut in enumerate(as_completed(futures), 1):
                counts[fut.result()] += 1
                if log_every and done % log_every == 0:
                    print(f"  covers {done}/{total} {dict(counts)}")
        except KeyboardInterrupt:
            print("interrupted; rerun to resume")
    return dict(counts)
