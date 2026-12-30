"""Extract Mapillary frames for every segment that has imagery, classify them, and
measure how much of the network ends up with a real pavement/lighting observation.

Pipeline:
  segment geometry -> tiles that could hold its frames -> per-tile metadata index
  -> GPS join (25 m) -> up to N frames per segment -> JPEG extraction -> the
  real-frame pavement/lighting models -> one observation per segment.

Outputs:
  data/vision_observations_real.json     per-segment observation, the same shape the
                                         synthetic feed uses (pavement_class, pci_cv,
                                         lighting, confidences, provenance)
  reports/mapillary_coverage.json        coverage and cost, plus the precision@25
                                         comparison against the deployed ranking

Run with --eval-only to skip extraction and just redo the comparison.

Cost notes (measured, 157 tiles of the 216-tile mirror):
  - the tiles needed are 35.7 GB on disk; the whole mirror is ~40 GB
  - tar indexing is metadata-only (a few hundred ms per tile)
  - extraction reads each tar once and writes only the chosen frames
  - the tars are deleted with --purge when the frames are extracted
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tarfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from roadguard import mapillary as mp, pipeline, vision  # noqa: E402
from train_real_vision import feats  # noqa: E402

DATA = ROOT / "data"
MPL = DATA / "mapillary"
REPORTS = ROOT / "reports"
JOIN_RADIUS_M = 25.0
CELL = 0.005          # ~550 m grid for the join
PER_SEGMENT = 3


def mirror_tiles():
    p = MPL / "mirror_tiles.json"
    if not p.exists():
        return set()
    return set(json.loads(p.read_text())["tiles"])


def tile_of(lat, lon):
    return f"{int(math.floor(lon / 0.08))}_{int(math.floor(lat / 0.08))}"


def tiles_needed(segments, mirror):
    """Tiles holding a segment vertex, restricted to tiles the mirror has."""
    need, per_seg = {}, {}
    for s in segments:
        ts = {tile_of(a, b) for a, b in s["geometry"]} & mirror
        if ts:
            per_seg[s["segment_id"]] = ts
            for t in ts:
                need[t] = need.get(t, 0) + 1
    return need, per_seg


def index_tiles(tiles, frames_dir: Path):
    """Metadata index for each tile, cached next to the tars."""
    out, cache_hits, t0 = [], 0, time.time()
    for t in sorted(tiles):
        d = frames_dir / t
        if not d.is_dir():
            continue
        cache = d / "index.json"
        if cache.exists():
            out.extend(json.loads(cache.read_text()))
            cache_hits += 1
            continue
        frames = mp.index_tile(d)
        cache.write_text(json.dumps(frames))
        out.extend(frames)
    return out, {"seconds": round(time.time() - t0, 1), "tiles_indexed": len(tiles) - cache_hits,
                 "tiles_cached": cache_hits, "frames": len(out)}


def join_fast(segments, frames, radius_m=JOIN_RADIUS_M):
    """GPS join with a spatial grid. Same result as mapillary.join, without the
    O(segments x frames) scan the old version fell back to."""
    grid = {}
    for f in frames:
        grid.setdefault((int(f["lat"] // CELL), int(f["lon"] // CELL)), []).append(f)
    dlat = radius_m / 110_540.0
    joined = {}
    for s in segments:
        lats = [a for a, _ in s["geometry"]]
        lons = [b for _, b in s["geometry"]]
        i0 = int((min(lats) - dlat) // CELL); i1 = int((max(lats) + dlat) // CELL)
        j0 = int((min(lons) - dlat) // CELL); j1 = int((max(lons) + dlat) // CELL)
        cands = []
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                cands.extend(grid.get((i, j), ()))
        hits = [f for f in cands if mp._seg_dist_m(f["lat"], f["lon"], s["geometry"]) <= radius_m]
        if hits:
            joined[s["segment_id"]] = sorted(hits, key=lambda f: f["captured_at"] or 0)
    return joined


def pick_frames(hits, k=PER_SEGMENT):
    """Up to k frames per segment, spread across capture dates and sequences."""
    if len(hits) <= k:
        return hits
    seen, picks = set(), []
    for f in hits:
        if f["sequence"] not in seen:
            picks.append(f)
            seen.add(f["sequence"])
        if len(picks) == k:
            return picks
    idx = np.linspace(0, len(hits) - 1, k).round().astype(int)
    out = {f["id"]: f for f in picks}
    for i in idx:
        out[hits[int(i)]["id"]] = hits[int(i)]
    return list(out.values())[:k]


def extract(frames, frames_dir: Path, out_dir: Path):
    """One sequential pass per tar; only the chosen frames are written out."""
    by_tar = {}
    for f in frames:
        if not (out_dir / f"{f['id']}.jpg").exists():
            by_tar.setdefault((f["tile"], f["tar"]), {})[f["member"].rsplit(".", 1)[0] + ".jpg"] = f["id"]
    t0, written, bytes_read = time.time(), 0, 0
    for (tile, tar), wanted in by_tar.items():
        path = frames_dir / tile / tar
        if not path.exists():
            continue
        bytes_read += path.stat().st_size
        with tarfile.open(path) as tf:
            for m in tf:
                fid = wanted.get(m.name)
                if fid is None:
                    continue
                fh = tf.extractfile(m)
                if fh is None:
                    continue
                (out_dir / f"{fid}.jpg").write_bytes(fh.read())
                written += 1
    return {"seconds": round(time.time() - t0, 1), "frames_written": written,
            "tars_read": len(by_tar), "gb_read": round(bytes_read / 1e9, 1)}


def classify(frames, frames_dir: Path):
    """Run the real-frame models on each frame's road crop."""
    from PIL import Image
    pav = vision.load_model("pavement_real")
    lit = vision.load_model("lighting_real")
    if pav is None or lit is None:
        raise SystemExit("run scripts/train_real_vision_full.py first")
    t0, out = time.time(), {}
    for f in frames:
        p = frames_dir / f"{f['id']}.jpg"
        if not p.exists():
            continue
        X = feats(p)[0][None, :]
        pi, pp = vision.predict(pav, X)
        li, lp = vision.predict(lit, X)
        out[f["id"]] = {"pavement_class": pav["classes"][int(pi[0])],
                        "p_deg": float(pp[0][pav["classes"].index("DEGRADED")]) if "DEGRADED" in pav["classes"] else None,
                        "pavement_confidence": round(float(pp.max()), 3),
                        "lighting": lit["classes"][int(li[0])],
                        "lighting_confidence": round(float(lp.max()), 3)}
    return out, {"seconds": round(time.time() - t0, 1), "frames_classified": len(out)}


PCI_GOOD, PCI_FAIR = vision.PCI_BY_CLASS["GOOD"], vision.PCI_BY_CLASS["FAIR"]


def aggregate(joined, classes, segments):
    """One observation per segment: majority class, confidence-weighted PCI, dates."""
    seg_by = {s["segment_id"]: s for s in segments}
    obs = {}
    for sid, hits in joined.items():
        rows = [classes[f["id"]] for f in hits if f["id"] in classes]
        if not rows:
            continue
        # soft PCI: expected PCI over the two classes, averaged across frames
        pci = float(np.mean([(1 - (r["p_deg"] or 0.0)) * PCI_GOOD + (r["p_deg"] or 0.0) * PCI_FAIR
                             for r in rows]))
        deg = float(np.mean([r["p_deg"] or 0.0 for r in rows]))
        lit_share = float(np.mean([1.0 if r["lighting"] == "LIT" else 0.0 for r in rows]))
        dates = sorted(str(__import__("datetime").datetime.utcfromtimestamp((f["captured_at"] or 0) / 1000))[:10]
                       for f in hits)
        obs[sid] = {
            "pavement_class": "DEGRADED" if deg >= 0.5 else "GOOD",
            "pci_cv": round(pci, 1),
            "pavement_confidence": round(float(np.mean([r["pavement_confidence"] for r in rows])), 3),
            "lighting": "LIT" if lit_share >= 0.5 else "UNLIT",
            "lighting_confidence": round(float(np.mean([r["lighting_confidence"] for r in rows])), 3),
            "frames": len(rows),
            "captured_from": dates[0], "captured_to": dates[-1],
            "contributors": sorted({f["creator"] for f in hits if f.get("creator")}),
            "source": "Mapillary street-level imagery (CC BY-SA 4.0), real-frame vision model",
        }
    return obs


def evaluate(obs, segments):
    """precision@k for the deployed ranking, with and without the real vision feed."""
    world = pipeline.load_world(DATA / "world.json")
    world.pop("vision", None)
    base = pipeline.score_all(world)
    sid = [r["segment_id"] for r in base["rows"]]
    truth = np.array([world["future"][s]["expected_incidents"] for s in sid])
    order = np.argsort(-truth)

    truth_ids = [sid[i] for i in order]

    def pk(rows, k):
        # rows come back sorted by score, so rank by segment id, not by position
        pred = [r["segment_id"] for r in sorted(rows, key=lambda r: -r["score"])][:k]
        return round(len(set(pred) & set(truth_ids[:k])) / k, 4)

    def run(vision_feed):
        w = dict(world)
        w["vision"] = vision_feed
        res = pipeline.score_all(w, trained=base["trained"])
        return {f"p{k}": pk(res["rows"], k) for k in (10, 25, 50)}

    # how often the fallback role actually applies: the vision feed is only used
    # where the inspection record is missing or older than 12 months
    snaps = {s["segment_id"]: s for s in world["snapshots"]}
    latest = {}
    for sn in world["snapshots"]:
        latest[sn["segment_id"]] = sn
    fallback_used = sum(1 for sid in obs
                        if latest.get(sid, {}).get("pci_obs") is None
                        or latest.get(sid, {}).get("pci_age_m", 0) > 12)

    # counterfactual: use the camera as the condition value on the covered segments
    w_primary = json.loads(json.dumps(world))
    by_sid = {s["segment_id"]: s for s in w_primary["snapshots"]}
    for sid, v in obs.items():
        sn = by_sid.get(sid)
        if sn is None:
            continue
        sn["pci_obs"] = v["pci_cv"]
        sn["pci_age_m"] = 0
        sn["lux_obs"] = 22.0 if v["lighting"] == "LIT" else 6.0
        sn["lux_age_m"] = 0
    primary = pipeline.score_all(w_primary, trained=base["trained"])
    primary_pk = {f"p{k}": pk(primary["rows"], k) for k in (10, 25, 50)}

    seg_by = {s["segment_id"]: s for s in segments}
    km = sum(seg_by[s].get("length_km", 0) for s in obs)
    out = {
        "coverage": {"segments": len(obs), "of_segments": len(segments),
                     "share_segments": round(len(obs) / len(segments), 4),
                     "km": round(km, 1), "share_km": round(km / sum(s.get("length_km", 0) for s in segments), 4)},
        "deployed_no_cv_feed": run({}),
        "real_cv_fallback_role": run(obs),
        "covered_segments_where_fallback_applies": fallback_used,
        "real_cv_as_primary_condition": primary_pk,
        "pavement_class_counts": {c: sum(1 for v in obs.values() if v["pavement_class"] == c)
                                  for c in ("GOOD", "DEGRADED")},
        "lighting_counts": {c: sum(1 for v in obs.values() if v["lighting"] == c) for c in ("LIT", "UNLIT")},
        "frames_per_segment": {"mean": round(float(np.mean([v["frames"] for v in obs.values()])), 2),
                               "min": min(v["frames"] for v in obs.values()),
                               "max": max(v["frames"] for v in obs.values())},
        "capture_years": {y: sum(1 for v in obs.values() if v["captured_to"][:4] == y)
                          for y in sorted({v["captured_to"][:4] for v in obs.values()})},
    }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", default="/tmp/mpl")
    ap.add_argument("--out-dir", default="/tmp/mpl_frames")
    ap.add_argument("--per-segment", type=int, default=PER_SEGMENT)
    ap.add_argument("--purge", action="store_true", help="delete tile tars after extraction")
    ap.add_argument("--eval-only", action="store_true")
    args = ap.parse_args()

    world = pipeline.load_world(DATA / "world.json")
    segments = world["segments"]
    frames_dir, out_dir = Path(args.frames_dir), Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    cost = {}

    need, _ = tiles_needed(segments, mirror_tiles())
    present = {t for t in need if (frames_dir / t).is_dir()}
    cost["tiles_needed"] = len(need)
    cost["tiles_present"] = len(present)
    cost["tiles_gb_on_disk"] = round(sum(p.stat().st_size for t in present
                                         for p in (frames_dir / t).glob("*.tar")) / 1e9, 1)

    obs_path = DATA / "vision_observations_real.json"
    if not args.eval_only:
        frames, cost["index"] = index_tiles(present, frames_dir)
        joined = join_fast(segments, frames)
        picked = []
        for sid, hits in joined.items():
            picked.extend(pick_frames(hits, args.per_segment))
        cost["join"] = {"segments_with_frames": len(joined), "frames_indexed": len(frames),
                        "frames_picked": len(picked)}
        cost["extract"] = extract(picked, frames_dir, out_dir)
        classes, cost["classify"] = classify(picked, out_dir)
        obs = aggregate(joined, classes, segments)
        obs_path.write_text(json.dumps(obs, indent=0))
        cost["observation"] = {"segments": len(obs),
                               "disk_mb_frames": round(sum(p.stat().st_size for p in out_dir.glob("*.jpg")) / 1e6, 1)}
        if args.purge:
            freed = 0
            for t in present:
                for p in (frames_dir / t).glob("*.tar"):
                    freed += p.stat().st_size
                    p.unlink()
            cost["purged_gb"] = round(freed / 1e9, 1)

    obs = json.loads(obs_path.read_text())
    cost["eval"] = evaluate(obs, segments)
    cost["seconds_total"] = round(time.time() - t_start, 1)
    (REPORTS / "mapillary_coverage.json").write_text(json.dumps(cost, indent=1))
    print(json.dumps(cost, indent=1))


if __name__ == "__main__":
    main()
