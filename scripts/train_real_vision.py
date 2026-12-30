"""Retrain the pavement and lighting classifiers on hand-labelled real frames.

Labels: reports/real_frame_labels.json (240 Mapillary frames, hand-labelled from
contact sheets; rule recorded in that file). Frames where the road surface is not
visible are labelled SKIP and are excluded.

Split: grouped by (tile, capture date) so frames from the same drive never sit on
both sides. Reported metrics: accuracy, balanced accuracy, per-class recall, and
the majority-class baseline. The synthetic-trained models are scored on the same
held-out frames for comparison.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import vision  # noqa: E402

FRAMES = ROOT / "data" / "mapillary" / "frames"
CROP = (0.15, 0.35, 0.85, 0.70)   # left, top, right, bottom - the road band


def crop_road(img):
    w, h = img.size
    l, t, r, b = CROP
    return img.crop((int(l * w), int(t * h), int(r * w), int(b * h))).convert("RGB")


def feats(path):
    img = Image.open(path)
    road = np.asarray(crop_road(img).resize((vision.IMG, vision.IMG), Image.BILINEAR), float) / 255.0
    f = vision.features(road)
    full = np.asarray(img.convert("RGB").resize((64, 64), Image.BILINEAR), float) / 255.0
    grey = full.mean(axis=2)
    sky = float(grey[:20, :].mean())
    night = float((grey < 0.25).mean())
    return np.concatenate([f, [sky, night, float(grey.mean()), float(grey.std())]]), road


def metrics(y, p, classes):
    out = {}
    for i, c in enumerate(classes):
        tp = sum(1 for a, b in zip(y, p) if a == i and b == i)
        fn = sum(1 for a, b in zip(y, p) if a == i and b != i)
        fp = sum(1 for a, b in zip(y, p) if a != i and b == i)
        out[c] = {"recall": round(tp / max(1, tp + fn), 3), "precision": round(tp / max(1, tp + fp), 3),
                  "n": tp + fn}
    acc = sum(1 for a, b in zip(y, p) if a == b) / max(1, len(y))
    bal = sum(v["recall"] for v in out.values()) / len(out)
    return {"accuracy": round(acc, 3), "balanced_accuracy": round(bal, 3), "per_class": out, "n": len(y)}


def main():
    labels = json.loads((ROOT / "reports" / "real_frame_labels.json").read_text())["labels"]
    sample = json.loads((ROOT / "data" / "mapillary" / "sample.json").read_text())
    rows = []
    for i, f in enumerate(sample, start=1):
        lab = labels.get(str(i))
        p = FRAMES / f"{f['id']}.jpg"
        if not lab or not p.exists():
            continue
        X, road = feats(p)
        rows.append({"idx": i, "id": f["id"], "group": f"{f['tile']}_{f['date']}", "X": X, "road": road,
                     "pavement": lab["pavement"], "lighting": lab["lighting"]})

    rng = np.random.default_rng(7)
    groups = sorted({r["group"] for r in rows})
    rng.shuffle(groups)
    test_groups = set(groups[: max(1, int(0.3 * len(groups)))])
    train = [r for r in rows if r["group"] not in test_groups]
    test = [r for r in rows if r["group"] in test_groups]

    report = {"n_frames": len(rows), "n_train": len(train), "n_test": len(test),
              "test_groups": sorted(test_groups), "crop": CROP}

    # pavement: GOOD vs DEGRADED (FAIR + POOR); POOR never appeared in the sample
    pav = [r for r in train if r["pavement"] != "SKIP"], [r for r in test if r["pavement"] != "SKIP"]
    classes = ["GOOD", "DEGRADED"]
    def y_of(r):
        return 0 if r["pavement"] == "GOOD" else 1
    Xtr = np.array([r["X"] for r in pav[0]]); ytr = np.array([y_of(r) for r in pav[0]])
    Xte = np.array([r["X"] for r in pav[1]]); yte = np.array([y_of(r) for r in pav[1]])
    model = vision.fit_logreg(Xtr, ytr, 2, l2=3.0, iters=600)
    pred = vision.predict(model, Xte)[0]
    report["pavement"] = metrics(list(yte), list(pred), classes)
    report["pavement"]["majority_baseline"] = round(max(Counter(yte).values()) / len(yte), 3)
    report["pavement"]["train_class_counts"] = {classes[k]: int(v) for k, v in Counter(ytr).items()}

    # lighting: LIT vs UNLIT
    lit = [r for r in train if r["lighting"] != "SKIP"], [r for r in test if r["lighting"] != "SKIP"]
    lclasses = ["LIT", "UNLIT"]
    def ly(r):
        return 0 if r["lighting"] == "LIT" else 1
    Ltr = np.array([r["X"] for r in lit[0]]); lytr = np.array([ly(r) for r in lit[0]])
    Lte = np.array([r["X"] for r in lit[1]]); lyte = np.array([ly(r) for r in lit[1]])
    lmodel = vision.fit_logreg(Ltr, lytr, 2, l2=3.0, iters=600)
    lpred = vision.predict(lmodel, Lte)[0]
    report["lighting"] = metrics(list(lyte), list(lpred), lclasses)
    report["lighting"]["majority_baseline"] = round(max(Counter(lyte).values()) / len(lyte), 3)

    # synthetic-trained models on the same held-out frames, for comparison
    sp, sl = vision.load_model("pavement"), vision.load_model("lighting")
    if sp and sl:
        pv = [vision.classify_image(r["road"]) for r in pav[1]]
        pv_pred = [1 if d["pavement_class"] in ("FAIR", "POOR") else 0 for d in pv]
        report["synthetic_model_on_real_pavement"] = metrics(list(yte), pv_pred, classes)
        lv = [vision.classify_image(r["road"]) for r in lit[1]]
        lv_pred = [0 if d["lighting"] == "LIT" else 1 for d in lv]
        report["synthetic_model_on_real_lighting"] = metrics(list(lyte), lv_pred, lclasses)

    out = ROOT / "reports" / "real_vision_train.json"
    out.write_text(json.dumps(report, indent=1))
    vision.save_model("pavement_real", model, classes)
    vision.save_model("lighting_real", lmodel, lclasses)
    print(json.dumps({k: v for k, v in report.items() if k != "test_groups"}, indent=1))


if __name__ == "__main__":
    main()
