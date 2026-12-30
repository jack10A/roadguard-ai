"""Retrain the real-frame pavement and lighting classifiers on the full labelled set.

Labels: reports/real_frame_labels_full.json - 576 hand-labelled Mapillary frames
(block A240 = the original 240-frame set, block B336 = 336 additional frames from
8 tiles), keyed by frame id, one labeller, one written rule (recorded in that file).
SKIP frames are excluded.

Split: grouped by Mapillary sequence, so frames from the same drive (near-duplicate
consecutive shots) never sit on both sides.

What is reported:
  1. pooled out-of-fold metrics from repeated grouped 5-fold CV on the full 576
     frames - the headline, not dependent on one lucky split;
  2. the same CV restricted to the original 240 frames - what the shipped model was
     trained on, so the comparison is like-for-like (same features, same folds);
  3. a learning curve inside the CV: each fold's training set grown from A240 only,
     then in blocks of 84 additional frames, so the gain from each added block of
     labelling carries an error bar;
  4. the final model refit on every labelled frame and saved as pavement_real /
     lighting_real.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from roadguard import vision  # noqa: E402
from train_real_vision import CROP, feats, metrics  # noqa: E402

FRAMES = ROOT / "data" / "mapillary" / "frames"
LABELS = ROOT / "reports" / "real_frame_labels_full.json"
CHUNK = 84
REPEATS = 3
FOLDS = 5


def load_rows():
    labels = json.loads(LABELS.read_text())["labels"]
    rows = []
    for fid, lab in sorted(labels.items(), key=lambda kv: (kv[1]["block"], kv[1]["ordinal"])):
        p = FRAMES / f"{fid}.jpg"
        if not p.exists():
            continue
        X, road = feats(p)
        rows.append({"id": fid, "group": lab["sequence"], "tile": lab["tile"], "date": lab["date"],
                     "block": lab["block"], "X": X, "road": road,
                     "pavement": lab["pavement"], "lighting": lab["lighting"]})
    return rows


def pav(r):
    return None if r["pavement"] == "SKIP" else (0 if r["pavement"] == "GOOD" else 1)


def lit(r):
    return None if r["lighting"] == "SKIP" else (0 if r["lighting"] == "LIT" else 1)


PCLASS = ["GOOD", "DEGRADED"]
LCLASS = ["LIT", "UNLIT"]
TARGETS = (("pavement", PCLASS, pav), ("lighting", LCLASS, lit))


def fit_predict(train, test, label_of):
    tr = [r for r in train if label_of(r) is not None]
    te = [r for r in test if label_of(r) is not None]
    if not tr or not te or len({label_of(r) for r in tr}) < 2:
        return None
    Xtr = np.array([r["X"] for r in tr]); ytr = np.array([label_of(r) for r in tr])
    Xte = np.array([r["X"] for r in te]); yte = np.array([label_of(r) for r in te])
    model = vision.fit_logreg(Xtr, ytr, 2, l2=3.0, iters=600)
    return model, list(yte), list(vision.predict(model, Xte)[0]), len(tr)


def folds_of(rows, seed):
    gs = sorted({r["group"] for r in rows})
    rs = np.random.default_rng(seed)
    rs.shuffle(gs)
    fold_of = {g: i % FOLDS for i, g in enumerate(gs)}
    return [(i, [r for r in rows if fold_of[r["group"]] != i], [r for r in rows if fold_of[r["group"]] == i])
            for i in range(FOLDS)]


def pooled_cv(rows, seed_list):
    """Pooled out-of-fold predictions and predictions, averaged over repeats."""
    out = {}
    for name, classes, fn in TARGETS:
        accs, bals, per_class = [], [], {c: {"recall": [], "precision": []} for c in classes}
        pooled = []
        for seed in seed_list:
            for _, tr, te in folds_of(rows, seed):
                res = fit_predict(tr, te, fn)
                if not res:
                    continue
                _, y, p, _ = res
                m = metrics(y, p, classes)
                accs.append(m["accuracy"]); bals.append(m["balanced_accuracy"])
                for c, v in m["per_class"].items():
                    per_class[c]["recall"].append(v["recall"]); per_class[c]["precision"].append(v["precision"])
                pooled += list(zip(y, p))
        if not accs:
            continue
        y_all = [a for a, _ in pooled]; p_all = [b for _, b in pooled]
        out[name] = {
            "folds": len(accs),
            "accuracy_mean": round(float(np.mean(accs)), 3),
            "accuracy_sd": round(float(np.std(accs)), 3),
            "balanced_accuracy_mean": round(float(np.mean(bals)), 3),
            "balanced_accuracy_sd": round(float(np.std(bals)), 3),
            "per_class_recall_mean": {c: round(float(np.mean(v["recall"])), 3) for c, v in per_class.items()},
            "per_class_precision_mean": {c: round(float(np.mean(v["precision"])), 3) for c, v in per_class.items()},
            "pooled": metrics(y_all, p_all, classes),
        }
    return out


def learning_curve(rows, seed_list):
    """Inside each CV fold, grow the training set from block A240 only in chunks of 84."""
    curve = {}
    for name, classes, fn in TARGETS:
        sizes = {}
        for seed in seed_list:
            for _, tr, te in folds_of(rows, seed):
                base = [r for r in tr if r["block"] == "A240"]
                extra = [r for r in tr if r["block"] == "B336"]
                order = np.random.default_rng(seed).permutation(len(extra))
                extra = [extra[i] for i in order]
                for k in range(0, len(extra) + 1, CHUNK):
                    train = base + extra[:k]
                    res = fit_predict(train, te, fn)
                    if not res:
                        continue
                    _, y, p, n_tr = res
                    m = metrics(y, p, classes)
                    d = sizes.setdefault(k, {"acc": [], "bal": [], "train_n": [],
                                             "rec": {c: [] for c in classes},
                                             "prec": {c: [] for c in classes}})
                    d["acc"].append(m["accuracy"]); d["bal"].append(m["balanced_accuracy"])
                    d["train_n"].append(n_tr)
                    for c, v in m["per_class"].items():
                        d["rec"][c].append(v["recall"]); d["prec"][c].append(v["precision"])
        base_bal = None
        seq = []
        for k in sorted(sizes):
            d = sizes[k]
            bal = float(np.mean(d["bal"]))
            if base_bal is None:
                base_bal = bal
            seq.append({
                "added_new_frames": k,
                "train_n_mean": int(round(float(np.mean(d["train_n"])))),
                "accuracy": round(float(np.mean(d["acc"])), 3),
                "accuracy_sd": round(float(np.std(d["acc"])), 3),
                "balanced_accuracy": round(bal, 3),
                "balanced_accuracy_sd": round(float(np.std(d["bal"])), 3),
                "delta_balanced_accuracy_vs_A240": round(bal - base_bal, 3),
                "per_class_recall": {c: round(float(np.mean(v)), 3) for c, v in d["rec"].items()},
                "per_class_precision": {c: round(float(np.mean(v)), 3) for c, v in d["prec"].items()},
                "per_fold_balanced_accuracy": [round(x, 4) for x in d["bal"]],
                "per_fold_degraded_recall": [round(x, 4) for x in d["rec"][classes[1]]] if len(classes) == 2 else None,
            })
        curve[name] = seq
    return curve


def main():
    rows = load_rows()
    all_pav = Counter(r["pavement"] for r in rows)
    seeds = [3, 17, 29]
    report = {"n_frames": len(rows), "labelled_classes": dict(all_pav),
              "n_poorest_class_POOR": all_pav.get("POOR", 0),
              "blocks": dict(Counter(r["block"] for r in rows)),
              "n_groups_sequence": len({r["group"] for r in rows}),
              "cv": {"folds": FOLDS, "repeats": len(seeds), "group": "mapillary sequence"},
              "crop": CROP, "chunk": CHUNK}

    report["cv_full_576"] = pooled_cv(rows, seeds)
    report["cv_original_240"] = pooled_cv([r for r in rows if r["block"] == "A240"], seeds)
    report["learning_curve"] = learning_curve(rows, seeds)

    # final model on every labelled frame
    final = {}
    for name, classes, fn in TARGETS:
        tr = [r for r in rows if fn(r) is not None]
        X = np.array([r["X"] for r in tr]); y = np.array([fn(r) for r in tr])
        model = vision.fit_logreg(X, y, 2, l2=3.0, iters=600)
        vision.save_model(f"{name}_real", model, classes)
        final[name] = {"train_n": len(tr),
                       "train_class_counts": {classes[k]: int(v) for k, v in sorted(Counter(y).items())}}
    report["final_model"] = final

    (ROOT / "reports" / "real_vision_full.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
