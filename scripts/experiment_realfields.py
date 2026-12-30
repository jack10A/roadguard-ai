"""Measure what each real field would do to the ranking.

The hidden truth is never touched: only the observation the model is allowed to
see changes. So the question is exactly the deployment question - if we had this
real field instead of the simulated one, would the ranking get better?

Variants
  baseline   simulated inspection (what ships today)
  surface    OSM surface tag mapped to a pavement prior where the tag exists
  mapillary  the retrained CV pavement class on Mapillary frames, where a frame exists
  both       surface first, Mapillary overrides where a frame exists
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import pipeline, sim  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
KS = [10, 25, 50]
# OSM surface -> PCI prior. Deliberately coarse: the tag says what the road is
# made of, not how worn it is.
SURFACE_PCI = {"asphalt": 78.0, "paved": 72.0, "paving_stones": 70.0,
               "compacted": 55.0, "unpaved": 35.0, "gravel": 45.0}


def precision_at_k(order, truth_order, k):
    return len(set(order[:k]) & set(truth_order[:k])) / k


def ndcg_at_k(order, truth, k):
    gains = np.asarray(truth, float)[order[:k]]
    disc = 1.0 / np.log2(np.arange(2, k + 2))
    return float((gains * disc).sum() / float((np.sort(np.asarray(truth, float))[::-1][:k] * disc).sum()))


def apply_variant(world, variant, cv_obs):
    net = json.loads((ROOT / "data" / "network_national.json").read_text())["segments"]
    seg_surface = {s["segment_id"]: (s.get("osm") or {}).get("surface") for s in net}
    touched_s = touched_m = 0
    for snap in world["snapshots"]:
        sid = snap["segment_id"]
        if variant in ("surface", "both"):
            surf = (seg_surface.get(sid) or "").lower()
            if surf in SURFACE_PCI:
                snap["pci_obs"] = SURFACE_PCI[surf]
                snap["pci_age_m"] = 0.0
                touched_s += 1
        if variant in ("mapillary", "both") and sid in cv_obs:
            snap["pci_obs"] = float(cv_obs[sid]["pci_cv"])
            snap["pci_age_m"] = 0.0
            touched_m += 1
    return touched_s, touched_m


def degrade(world, seed, sigma=12.0, missing=0.4):
    """Make the simulated inspection feed as coarse as a real one.

    A real inspection network does not observe every segment every year, and a
    PCI reading carries error. Without this step the comparison is unfair: the
    simulator hands the model a near-perfect observation, so any real field looks
    worse than it is.
    """
    rng = np.random.default_rng(seed)
    for snap in world["snapshots"]:
        if snap["pci_obs"] is None:
            continue
        if rng.random() < missing:
            snap["pci_obs"] = None
            snap["pci_age_m"] = float(rng.uniform(13, 30))
        else:
            snap["pci_obs"] = float(np.clip(snap["pci_obs"] + rng.normal(0, sigma), 0, 100))


def main():
    cv = json.loads((ROOT / "data" / "vision_observations.json").read_text())
    global REALISTIC
    REALISTIC = "--realistic" in sys.argv
    out = {"seeds": SEEDS, "variants": {}, "realistic_inspection": REALISTIC}
    per = {v: [] for v in ("baseline", "surface", "mapillary", "both")}
    for seed in SEEDS:
        world = sim.build_world(seed)
        truth_by = {s: world["future"][s]["expected_incidents"] for s in world["future"]}
        if REALISTIC:
            degrade(world, seed)
        for variant in per:
            w = json.loads(json.dumps(world)) if variant != "baseline" else world
            if variant != "baseline":
                apply_variant(w, variant, cv)
            rows = pipeline.score_all(w)["rows"]
            sid = [r["segment_id"] for r in rows]
            truth = np.array([truth_by[s] for s in sid])
            to = np.argsort(-truth)
            order = np.argsort(-np.array([r["score"] for r in rows]))
            per[variant].append({"precision": {k: precision_at_k(order, to, k) for k in KS},
                                 "ndcg@25": ndcg_at_k(order, truth, 25)})
    for v, runs in per.items():
        agg = {f"precision@{k}": round(float(np.mean([r["precision"][k] for r in runs])), 4) for k in KS}
        agg["ndcg@25"] = round(float(np.mean([r["ndcg@25"] for r in runs])), 4)
        agg["per_seed_p25"] = [round(r["precision"][25], 3) for r in runs]
        out["variants"][v] = agg
    (ROOT / "reports" / "realfields_experiment.json").write_text(json.dumps(out, indent=1))
    for v, a in out["variants"].items():
        print(f"{v:10s} p@10 {a['precision@10']:.3f} p@25 {a['precision@25']:.3f} "
              f"p@50 {a['precision@50']:.3f} ndcg@25 {a['ndcg@25']:.3f}  per-seed p@25 {a['per_seed_p25']}")


if __name__ == "__main__":
    main()
