"""Real dashcam frames from Mapillary, joined to our OSM segments.

Source: Mapillary street-level imagery inside Egypt, mirrored on HuggingFace as
`masterofaudio2077/egyptian-streets` (39.6 GB, 216 tiles of 0.08 degrees, one
tar per tile holding <image_id>.jpg + <image_id>.json). Licence CC BY-SA 4.0;
the contributor is named in each json and is credited in the report.

Frames are placed by the GPS point Mapillary records for each image, and joined
to a segment when the point is within JOIN_RADIUS_M of that segment's polyline.
A joined frame tells us what the road looked like at one moment from one
direction, not a calibrated PCI; the report says so.
"""
from __future__ import annotations

import json
import math
import tarfile
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
MPL = DATA / "mapillary"
JOIN_RADIUS_M = 25.0


def index_tile(tile_dir: Path):
    """Read every frame's metadata out of one tile's tar (no images decoded)."""
    out = []
    for tar in sorted(tile_dir.glob("*.tar")):
        try:
            tf = tarfile.open(tar)
        except tarfile.TarError:
            continue   # partial download or a placeholder file; skip the tile part
        with tf:
            for m in tf:
                if not m.name.endswith(".json"):
                    continue
                try:
                    d = json.load(tf.extractfile(m))
                except Exception:
                    continue
                c = (d.get("geometry") or {}).get("coordinates")
                if not c:
                    continue
                out.append({
                    "id": d.get("id") or m.name.split("/")[-1][:-5],
                    "lon": float(c[0]),
                    "lat": float(c[1]),
                    "captured_at": d.get("captured_at"),
                    "compass": d.get("compass_angle"),
                    "sequence": d.get("sequence"),
                    "creator": (d.get("creator") or {}).get("username"),
                    "tile": tile_dir.name,
                    "member": m.name,
                    "tar": tar.name,
                })
    return out


def build_index(tiles=None):
    tiles = tiles or sorted(p.name for p in MPL.iterdir() if p.is_dir())
    frames = []
    for t in tiles:
        d = MPL / t
        if d.is_dir():
            frames.extend(index_tile(d))
    frames.sort(key=lambda f: f["id"])
    (MPL / "index.json").write_text(json.dumps(frames))
    return frames


def load_index():
    p = MPL / "index.json"
    return json.loads(p.read_text()) if p.exists() else []


def _seg_dist_m(lat, lon, geom):
    """Metres from a point to a segment polyline (equirectangular, fine at 25 m)."""
    kx = 111_320 * math.cos(math.radians(lat))
    ky = 110_540
    px, py = lon * kx, lat * ky
    best = 1e18
    for (alat, alon), (blat, blon) in zip(geom, geom[1:]):
        ax, ay = alon * kx, alat * ky
        bx, by = blon * kx, blat * ky
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
        qx, qy = ax + t * dx, ay + t * dy
        d = math.hypot(px - qx, py - qy)
        if d < best:
            best = d
    return best


def join(segments, frames, radius_m=JOIN_RADIUS_M):
    """Map segment_id -> frames whose GPS point lies within radius of the segment."""
    grid = {}
    for f in frames:
        grid.setdefault((round(f["lat"], 2), round(f["lon"], 2)), []).append(f)
    joined = {}
    for s in segments:
        lat, lon = s["lat"], s["lon"]
        key = (round(lat, 2), round(lon, 2))
        cands = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                cands.extend(grid.get((round(lat, 2) + dy * 0.01 and key[0], key[1]), []))
        cands = frames  # small networks: exact test is cheap enough
        hits = [f for f in cands if _seg_dist_m(f["lat"], f["lon"], s["geometry"]) <= radius_m]
        if hits:
            joined[s["segment_id"]] = sorted(hits, key=lambda f: f["captured_at"] or 0)
    return joined


def extract_image(frame, dest: Path):
    """Pull one frame's JPEG out of its tile tar into dest."""
    tar = MPL / frame["tile"] / frame["tar"]
    jpg = frame["member"].rsplit(".", 1)[0] + ".jpg"
    with tarfile.open(tar) as tf:
        try:
            m = tf.getmember(jpg)
        except KeyError:
            return None
        f = tf.extractfile(m)
        if f is None:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(f.read())
    return dest
