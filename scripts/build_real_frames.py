"""Extract a stratified sample of real Mapillary frames and build labelling sheets.

Stratified by tile and capture date so the sample is not one drive. Extracts in
one pass per tar (opening a tar per frame is slow).
"""
from __future__ import annotations

import json
import random
import tarfile
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
MPL = ROOT / "data" / "mapillary"
OUT = MPL / "frames"
SHEETS = ROOT / "docs" / "real_frames"

N = 240
PER_SHEET = 12
COLS, ROWS = 4, 3
TW, TH = 480, 360


def main(n=N, seed=11):
    frames = json.loads((MPL / "index.json").read_text())
    for f in frames:
        f["date"] = str(__import__("datetime").datetime.utcfromtimestamp((f["captured_at"] or 0) / 1000))[:10]
    rng = random.Random(seed)
    strata = defaultdict(list)
    for f in frames:
        strata[(f["tile"], f["date"][:7])].append(f)
    keys = sorted(strata)
    picks, per = [], max(1, n // max(1, len(keys)))
    for k in keys:
        grp = strata[k][:]
        rng.shuffle(grp)
        picks.extend(grp[:per])
    rng.shuffle(picks)
    picks = picks[:n]
    print(f"strata {len(keys)}, picked {len(picks)} frames")

    OUT.mkdir(parents=True, exist_ok=True)
    by_tar = defaultdict(list)
    for f in picks:
        by_tar[(f["tile"], f["tar"])].append(f)
    got = 0
    for (tile, tar), group in by_tar.items():
        want = {f["id"] for f in group}
        with tarfile.open(MPL / tile / tar) as tf:
            for m in tf:
                if not m.name.endswith(".jpg"):
                    continue
                i = m.name.rsplit("/", 1)[-1][:-4]
                if i not in want:
                    continue
                dest = OUT / f"{i}.jpg"
                if not dest.exists():
                    fh = tf.extractfile(m)
                    if fh:
                        dest.write_bytes(fh.read())
                        got += 1
    print(f"extracted {got} new images")
    have = [f for f in picks if (OUT / f"{f['id']}.jpg").exists()]
    (MPL / "sample.json").write_text(json.dumps(have, indent=1))

    SHEETS.mkdir(parents=True, exist_ok=True)
    for old in SHEETS.glob("lab_*.jpg"):
        old.unlink()
    for s in range(0, len(have), PER_SHEET):
        batch = have[s:s + PER_SHEET]
        sheet = Image.new("RGB", (TW * COLS, TH * ROWS), "white")
        dr = ImageDraw.Draw(sheet)
        for j, f in enumerate(batch):
            im = Image.open(OUT / f"{f['id']}.jpg").convert("RGB")
            im.thumbnail((TW - 6, TH - 20))
            x, y = (j % COLS) * TW, (j // COLS) * TH
            sheet.paste(im, (x, y))
            dr.text((x + 4, y + TH - 16), f"{s + j + 1} {f['tile']} {f['date']}", fill="black")
        p = SHEETS / f"lab_{s // PER_SHEET + 1:02d}.jpg"
        sheet.save(p, quality=85)
    print(f"sheets: {len(list(SHEETS.glob('lab_*.jpg')))}")


if __name__ == "__main__":
    main()
