"""Run the pavement and lighting classifiers on real Mapillary frames.

The models were trained on 96x96 synthetic road-surface patches, so a real frame
is cropped to its road area (middle-lower part of the frame) and downscaled
before classification. This is what a deployed camera feed would look like to
the shipped model.

Output: reports/real_vision_results.json plus contact sheets for hand labelling.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import mapillary as mp, vision  # noqa: E402


def crop_road(img: Image.Image) -> Image.Image:
    w, h = img.size
    box = (int(0.20 * w), int(0.45 * h), int(0.80 * w), int(0.88 * h))
    return img.crop(box).convert("RGB").resize((vision.IMG, vision.IMG), Image.BILINEAR)


def main(n=60, seed=3):
    segs = json.loads((ROOT / "data/world.json").read_text())["segments"]
    frames = mp.load_index()
    joined = mp.join(segs, frames)
    print(f"frames indexed {len(frames)}; segments with frames {len(joined)}")
    by_id = {s["segment_id"]: s for s in segs}

    rng = np.random.default_rng(seed)
    picks = []
    for sid, fl in joined.items():
        step = max(1, len(fl) // 6)
        picks.extend(fl[::step][:6])
    picks = picks[:n]
    outdir = ROOT / "data" / "mapillary" / "frames"
    rows = []
    for f in picks:
        dest = outdir / f"{f['id']}.jpg"
        if not dest.exists():
            if mp.extract_image(f, dest) is None:
                continue
        img = Image.open(dest)
        res = vision.classify_image(np.asarray(crop_road(img), float) / 255.0)
        rows.append({**{k: f[k] for k in ("id", "lat", "lon", "captured_at", "tile", "creator")},
                     "path": str(dest),
                     "date": str(__import__("datetime").datetime.utcfromtimestamp((f["captured_at"] or 0)/1000))[:10],
                     **res})
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "real_vision_results.json").write_text(json.dumps(rows, indent=1))
    print(f"classified {len(rows)} real frames")
    # contact sheets: 6 frames per sheet, road crop + label strip
    sheets = ROOT / "docs" / "real_frames"
    sheets.mkdir(parents=True, exist_ok=True)
    tile_w, tile_h = 400, 300
    per = 6
    paths = []
    for i in range(0, len(rows), per):
        batch = rows[i:i + per]
        sheet = Image.new("RGB", (tile_w * 2, tile_h * 3), "white")
        dr = ImageDraw.Draw(sheet)
        for j, r in enumerate(batch):
            im = Image.open(r["path"]).convert("RGB")
            im.thumbnail((tile_w, tile_h - 18))
            x, y = (j % 2) * tile_w, (j // 2) * tile_h
            sheet.paste(im, (x, y))
            dr.text((x + 4, y + tile_h - 16), f"{j+1} {r['id']} {r['date']}",
                    fill="black")
        p = sheets / f"sheet_{i // per + 1}.jpg"
        sheet.save(p, quality=88)
        paths.append(str(p))
    print(json.dumps(paths))
    import collections
    print("predicted pavement:", collections.Counter(r["pavement_class"] for r in rows))
    print("predicted lighting:", collections.Counter(r["lighting"] for r in rows))
    print("capture years:", collections.Counter(r["date"][:4] for r in rows))


if __name__ == "__main__":
    main()
