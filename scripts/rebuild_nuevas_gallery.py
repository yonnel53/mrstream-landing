#!/usr/bin/env python3
"""Rebuild nuevas-* catalog images.

Cover shots from retailers sit on pure white. Only the white connected to the
photo edge is removed, so silver chassis and light screens stay intact.
"""
from __future__ import annotations

import hashlib
import shutil
import tempfile
import urllib.request
from collections import deque
from pathlib import Path

from PIL import Image

IMG = Path(__file__).resolve().parents[1] / "images"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

MODELS: dict[str, list[str]] = {
    "asus-ws96": [
        "https://c1.neweggimages.com/ProductImage/B32ZS2604290X6HWQD1.jpg",
        "https://c1.neweggimages.com/ProductImage/B32ZS2607280WCEJQ86.jpg",
        "local:F1605VA3.png",
    ],
    "ideapad-15iwc11": [
        "https://c1.neweggimages.com/ProductImage/AE4ND2611031C46VV9A.jpg",
        "local:Laptop-Lenovo-IdeaPad-Slim-3-2.png",
        "local:Laptop-Lenovo-IdeaPad-Slim-3-3.png",
    ],
    "yoga-16ill10": [
        "https://c1.neweggimages.com/ProductImage/A8X5S251023032XS3F8.jpg",
        "local:lenovo1.png",
        "local:lenovo2.png",
    ],
    "yoga-16iph11": [
        "https://c1.neweggimages.com/ProductImage/AA0SD2610271814C494.jpg",
        "https://c1.neweggimages.com/ProductImage/AHRCD2607101803GHCA.jpg",
        "local:lenovo3.png",
    ],
    "hp-omnibook": [
        "https://c1.neweggimages.com/ProductImage/A8X5S2511280Z1PYM2B.jpg",
        "https://c1.neweggimages.com/ProductImage/BWXMS25081410MV6WE2.jpg",
        "local:hp3.png",
    ],
    "dell-ldc5434": [
        "https://c1.neweggimages.com/ProductImage/B32ZS261028100ES620.jpg",
        "https://pisces.bbystatic.com/image2/BestBuy_US/images/products/12d8df20-f834-486b-bc00-5ddcd1b3dc33.jpg",
        "local:dellldc3.png",
    ],
    "mtek-l17": [
        "https://es-data.manualslib.com/product-images/aaa/393299/m-tek-ursusbook-ordenadores-port%C3%A1tiles.jpg",
    ],
}


def fetch_source(spec: str, dest: Path) -> None:
    if spec.startswith("local:"):
        src = IMG / spec.removeprefix("local:")
        if not src.is_file():
            raise FileNotFoundError(src)
        shutil.copy2(src, dest)
        return
    req = urllib.request.Request(spec, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        dest.write_bytes(resp.read())


def save_png(src: Path, dest: Path) -> None:
    """Drop studio white that touches the border. Leave interior light pixels alone."""
    im = Image.open(src).convert("RGBA")
    px = im.load()
    w, h = im.size
    # Already cut out: corners are transparent and a real subject remains.
    corners = [px[2, 2], px[w - 3, 2], px[2, h - 3], px[w - 3, h - 3]]
    if all(c[3] == 0 for c in corners):
        write_image(im, dest)
        return

    thresh = 248
    seen = bytearray(w * h)
    queue: deque[tuple[int, int]] = deque()

    def consider(x: int, y: int) -> None:
        i = y * w + x
        if seen[i]:
            return
        r, g, b, a = px[x, y]
        near_white = r >= thresh and g >= thresh and b >= thresh and (max(r, g, b) - min(r, g, b)) <= 14
        if a < 8 or near_white:
            seen[i] = 1
            queue.append((x, y))

    for x in range(w):
        consider(x, 0)
        consider(x, h - 1)
    for y in range(h):
        consider(0, y)
        consider(w - 1, y)
    while queue:
        x, y = queue.popleft()
        r, g, b, _ = px[x, y]
        px[x, y] = (r, g, b, 0)
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                consider(nx, ny)

    fringe: list[tuple[int, int]] = []
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0 or r < 242 or g < 242 or b < 242:
                continue
            if max(r, g, b) - min(r, g, b) > 12:
                continue
            if any(
                0 <= nx < w and 0 <= ny < h and px[nx, ny][3] == 0
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
            ):
                fringe.append((x, y))
    for x, y in fringe:
        r, g, b, _ = px[x, y]
        px[x, y] = (r, g, b, 0)

    write_image(im, dest)


def write_image(im: Image.Image, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.suffix.lower() == ".webp":
        im.save(dest, format="WEBP", quality=82, method=6)
    else:
        im.save(dest, optimize=True)


def file_md5(path: Path) -> str:
    h = hashlib.md5()
    h.update(path.read_bytes())
    return h.hexdigest()


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for slug, sources in MODELS.items():
            digests: list[str] = []
            for i, spec in enumerate(sources, start=1):
                raw = tmp_path / f"{slug}-{i}.raw"
                fetch_source(spec, raw)
                digest = file_md5(raw)
                if digest in digests:
                    raise SystemExit(f"{slug}: source {i} duplicates earlier image ({spec})")
                digests.append(digest)
                out = IMG / f"nuevas-{slug}-{i}.webp"
                save_png(raw, out)
                print(f"OK nuevas-{slug}-{i}.webp  md5_raw={digest}  size={out.stat().st_size}")


if __name__ == "__main__":
    main()