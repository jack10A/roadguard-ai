"""End-to-end: RDD-trained damage detector -> pavement signal -> ranking effect.

Selection of the regularisation strength uses the dataset's own VALID split.
The dataset's TEST split and our 240 hand-labelled Mapillary frames are then
reported untouched, and the frames are the number that matters: different
source, different camera, different label scheme.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import pipeline, sim, vision  # noqa: E402
import scripts.train_damage_detector as D  # noqa: E402


def train_best():
    Xtr, ytr = D.build_patches("train", max_images=800, seed=3)
    Xva, yva = D.build_patches("valid", max_images=200, seed=5)
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
    best = None
    for l2 in (0.3, 1.0, 3.0):
        m = vision.fit_logreg((Xtr - mu) / sd, ytr, 2, l2=l2, iters=700)
        pv = vision.predict(m, (Xva - mu) / sd)[0]
        acc = float((pv == yva).mean())
        print(f"  l2={l2}: valid patch accuracy {acc:.3f}")
        if best is None or acc > best[0]:
            best = (acc, l2, m)
    acc, l2, m = best
    m["mean"], m["sd"] = mu.tolist(), sd.tolist()
    return m, l2, acc


def frame_level(model, labels, sample, frames):
    rows, ys = [], []
    for i, f in enumerate(sample, start=1):
        lab = labels.get(str(i))
        p = frames / f"{f['id']}.jpg"
        if not lab or lab["pavement"] == "SKIP" or not p.exists():
            continue
        mx, mean, frac = D.frame_score(model, Image.open(p))
        rows.append({"id": f["id"], "label": lab["pavement"], "max_prob": round(mx, 3),
                     "mean_prob": round(mean, 3), "frac_damaged": round(frac, 3)})
        ys.append(1 if lab["pavement"] != "GOOD" else 0)
    return rows, np.array(ys)


def metrics(rows, ys, thr):
    pred = np.array([1 if r["max_prob"] >= thr else 0 for r in rows])
    tp = int(((pred == 1) & (ys == 1)).sum()); fn = int(((pred == 0) & (ys == 1)).sum())
    fp = int(((pred == 1) & (ys == 0)).sum()); tn = int(((pred == 0) & (ys == 0)).sum())
    return {"threshold": thr, "accuracy": round((tp + tn) / max(len(ys), 1), 3),
            "recall": round(tp / max(tp + fn, 1), 3), "precision": round(tp / max(tp + fp, 1), 3),
            "balanced": round(0.5 * (tp / max(tp + fn, 1) + tn / max(tn + fp, 1)), 3)}


def precision_effect(model, joined_ids):
    out = []
    for seed in (20261230, 20260101, 20260704):
        world = sim.build_world(seed)
        truth = {s: world["future"][s]["expected_incidents"] for s in world["future"]}
        base_rows = pipeline.score_all(world)["rows"]
        sid = [r["segment_id"] for r in base_rows]
        t = np.array([truth[s] for s in sid]); to = np.argsort(-t)
        base_order = np.argsort(-np.array([r["score"] for r in base_rows]))
        p_base = len(set(base_order[:25]) & set(to[:25])) / 25
        # detector-derived pavement where a Mapillary frame exists
        frames = ROOT / "data" / "mapillary" / "frames"
        scores = {}
        for sid_, ids in joined_ids.items():
            best = 0.0
            for fid in ids[:3]:
                p = frames / f"{fid}.jpg"
                if p.exists():
                    best = max(best, D.frame_score(model, Image.open(p))[0])
            scores[sid_] = best
        for snap in world["snapshots"]:
            s = scores.get(snap["segment_id"])
            if s is None:
                continue
            snap["pci_obs"] = 42.0 if s >= 0.5 else (68.0 if s >= 0.3 else 88.0)
            snap["pci_age_m"] = 0.0
        rows2 = pipeline.score_all(world)["rows"]
        order2 = np.argsort(-np.array([r["score"] for r in rows2]))
        p_cv = len(set(order2[:25]) & set(to[:25])) / 25
        out.append((round(p_base, 3), round(p_cv, 3)))
    return out


def main():
    print("training (selection on the valid split):")
    model, l2, vacc = train_best()
    Xt, yt = D.build_patches("test", max_images=300, seed=9)
    pt = vision.predict(model, (Xt - np.array(model["mean"])) / np.array(model["sd"]))[0]
    test_acc = float((pt == yt).mean())
    tp = int(((pt == 1) & (yt == 1)).sum()); fn = int(((pt == 0) & (yt == 1)).sum())
    print(f"RDD test split: accuracy {test_acc:.3f}, damage recall {tp/max(tp+fn,1):.3f}")

    labels = json.loads((ROOT / "reports" / "real_frame_labels.json").read_text())["labels"]
    sample = json.loads((ROOT / "data" / "mapillary" / "sample.json").read_text())
    frames = ROOT / "data" / "mapillary" / "frames"
    rows, ys = frame_level(model, labels, sample, frames)
    res = {"l2": l2, "valid_acc": round(vacc, 3), "rdd_test_acc": round(test_acc, 3),
           "our_frames": {str(t): metrics(rows, ys, t) for t in (0.3, 0.5, 0.7)},
           "n_frames": len(rows)}
    for t in (0.3, 0.5, 0.7):
        print("our frames", res["our_frames"][str(t)])
    joined = json.loads(Path("/tmp/joined_new.json").read_text()) if Path("/tmp/joined_new.json").exists() else {}
    if joined:
        eff = precision_effect(model, joined)
        res["precision_effect"] = [{"baseline": b, "with_detector": c} for b, c in eff]
        print("precision@25 baseline vs detector:", eff)
    (ROOT / "reports" / "damage_pipeline.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
