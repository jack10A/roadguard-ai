"""Build contact sheets of satellite imagery around crossings, for manual classification."""
from __future__ import annotations

import csv, math, io, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/downloads")
Z = 18
UA = {"User-Agent": "roadguard-research/1.0"}


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def fetch(lat, lon, z=Z):
    x, y = tile_xy(lat, lon, z)
    url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
        return Image.open(io.BytesIO(r.read())).convert("RGB")


def sheet(items, path, cols=4, size=256):
    rows = math.ceil(len(items) / cols)
    canvas = Image.new("RGB", (cols * size, rows * (size + 18)), "white")
    d = ImageDraw.Draw(canvas)
    for i, (label, lat, lon) in enumerate(items):
        cx, cy = (i % cols) * size, (i // cols) * (size + 18)
        try:
            img = fetch(lat, lon).resize((size, size))
            canvas.paste(img, (cx, cy))
        except Exception as e:
            d.text((cx + 6, cy + 6), f"no tile: {e}"[:34], fill="red")
        d.text((cx + 3, cy + size + 3), label[:38], fill="black")
    canvas.save(path)
    print("wrote", path, canvas.size)


def main():
    reg = list(csv.DictReader((ROOT / "data/crossing_register.csv").open()))
    acc = [r for r in csv.DictReader((ROOT / "data/rail_accidents_geocoded.csv").open())
           if r["precision_class"] == "exact"]
    top = [(f"{r['crossing_id']} r{r['exposure_rank']}", float(r["latitude"]), float(r["longitude"]))
           for r in reg[:12]]
    sheet(top, OUT / "crossings_top12.png")
    accs = [(f"A{i+1} {r['place_en'][:14]}", float(r["latitude"]), float(r["longitude"]))
            for i, r in enumerate(acc[:12])]
    sheet(accs, OUT / "crossings_accidents12.png")


if __name__ == "__main__":
    main()
