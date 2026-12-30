"""Train a road-damage detector on the Egyptian RDD dataset and test it on OUR frames.

Dataset: Hanno100/RoadDamageDetection-Egypt (HuggingFace), YOLOv8 layout, 3,566
images at 640x640 with two classes, Crack and Pothole. The dataset's own
data.yaml states CC BY 4.0; the HuggingFace card says Apache-2.0. Either way it
is redistributable with attribution.

No torch in this environment, so the detector is a patch classifier: crops that
contain an annotated box are positives, crops that avoid every box are
negatives, and a frame is scored by sliding the classifier over its road band.
That is honest to describe as a detector with a sliding-window localiser, not as
a one-shot object detector.

Held-out test is deliberately NOT the dataset's own split: it is the 240
Mapillary frames hand-labelled earlier, a different country-source, camera and
label scheme. That is the number that matters.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import vision  # noqa: E402

RDD = Path("/tmp/rdd/RDD.v8i.yolov8")
OUT = ROOT / "reports"
PATCH = vision.IMG


def boxes_of(label_path: Path):
    out = []
    if not label_path.exists():
        return out
    for line in label_path.read_text().strip().split("\n"):
        if not line.strip():
            continue
        c, cx, cy, w, h = line.split()[:5]
        out.append((float(cx), float(cy), float(w), float(h)))
    return out


def crop_norm(img, cx, cy, w, h, pad=0.6):
    W, H = img.size
    bw, bh = w * W, h * H
    cw, ch = bw * (1 + pad), bh * (1 + pad)
    left = max(0, cx * W - cw / 2)
    top = max(0, cy * H - ch / 2)
    return img.crop((int(left), int(top), int(min(W, left + cw)), int(min(H, top + ch))))


def feats(img):
    # 192 px, not 96: at 96 a crack is a couple of pixels wide and disappears in
    # the resize, which is why the first attempt scored zero recall
    a = np.asarray(img.convert("RGB").resize((192, 192), Image.BILINEAR), float) / 255.0
    f = vision.features(a)
    grey = a.mean(2)
    return np.concatenate([f, [float(grey.mean()), float(grey.std()),
                               float((grey < 0.2).mean()), float((grey > 0.8).mean())]])


def build_patches(split="train", max_images=1400, seed=3):
    rng = np.random.default_rng(seed)
    img_dir = RDD / split / "images"
    lab_dir = RDD / split / "labels"
    X, y = [], []
    files = sorted(img_dir.glob("*.jpg"))[:max_images]
    for f in files:
        lab = lab_dir / (f.stem + ".txt")
        bx = boxes_of(lab)
        img = Image.open(f).convert("RGB")
        W, H = img.size
        for cx, cy, w, h in bx[:3]:
            X.append(feats(crop_norm(img, cx, cy, w, h))); y.append(1)
        # negatives: crops that do not overlap any box
        for _ in range(max(1, len(bx))):
            for _try in range(6):
                cw, ch = rng.uniform(0.12, 0.3), rng.uniform(0.12, 0.3)
                x0, y0 = rng.uniform(0, 1 - cw), rng.uniform(0.25, 1 - ch)
                if all(abs(x0 + cw / 2 - cx) > (cw + w) / 2 or abs(y0 + ch / 2 - cy) > (ch + h) / 2
                       for cx, cy, w, h in bx):
                    X.append(feats(img.crop((int(x0 * W), int(y0 * H),
                                             int((x0 + cw) * W), int((y0 + ch) * H)))))
                    y.append(0)
                    break
    return np.array(X), np.array(y)


def frame_score(model, img, grid=3):
    """Slide the patch classifier over the road band and summarise."""
    W, H = img.size
    probs = []
    for gy in range(grid):
        for gx in range(grid):
            x0 = 0.10 + gx * (0.80 / grid)
            y0 = 0.32 + gy * (0.50 / grid)
            crop = img.crop((int(x0 * W), int(y0 * H),
                             int((x0 + 0.80 / grid) * W), int((y0 + 0.50 / grid) * H)))
            probs.append(float(vision.predict(model, feats(crop)[None, :])[1][0][1]))
    probs = np.array(probs)
    return float(probs.max()), float(probs.mean()), float((probs > 0.5).mean())


def main():
    X, y = build_patches(max_images=600)
    print(f"patches: {len(y)} ({int(y.sum())} damage, {int((1-y).sum())} clean)")
    mu, sd = X.mean(0), X.std(0) + 1e-9
    model = vision.fit_logreg((X - mu) / sd, y, 2, l2=2.0, iters=500)
    model["mean"], model["sd"] = mu.tolist(), sd.tolist()

    # in-distribution check on the dataset's own held-out split
    Xt, yt = build_patches("test", max_images=400, seed=9)
    pred = vision.predict(model, (Xt - mu) / sd)[0]
    acc = float((pred == yt).mean())
    tp = int(((pred == 1) & (yt == 1)).sum()); fn = int(((pred == 0) & (yt == 1)).sum())
    fp = int(((pred == 1) & (yt == 0)).sum())
    print(f"RDD test split: patch accuracy {acc:.3f}, damage recall {tp/max(tp+fn,1):.3f}, "
          f"precision {tp/max(tp+fp,1):.3f}")

    # the current shipped binary classifier, on the same frames
    cur = vision.load_model("pavement_real")

    # our frames: the held-out test that matters
    labels = json.loads((OUT / "real_frame_labels.json").read_text())["labels"]
    sample = json.loads((ROOT / "data" / "mapillary" / "sample.json").read_text())
    frames = ROOT / "data" / "mapillary" / "frames"
    rows, ys = [], []
    for i, f in enumerate(sample, start=1):
        lab = labels.get(str(i))
        p = frames / f"{f['id']}.jpg"
        if not lab or lab["pavement"] == "SKIP" or not p.exists():
            continue
        img = Image.open(p)
        mx, mean, frac = frame_score(model, img)
        rows.append({"id": f["id"], "idx": i, "label": lab["pavement"],
                     "max_prob": round(mx, 3), "mean_prob": round(mean, 3), "frac_damaged": round(frac, 3)})
        ys.append(1 if lab["pavement"] != "GOOD" else 0)
    ys = np.array(ys)
    for thr in (0.3, 0.4, 0.5, 0.6):
        pred = np.array([1 if r["max_prob"] >= thr else 0 for r in rows])
        acc = float((pred == ys).mean())
        rec = float(((pred == 1) & (ys == 1)).sum() / max((ys == 1).sum(), 1))
        prec = float(((pred == 1) & (ys == 1)).sum() / max((pred == 1).sum(), 1))
        bal = 0.5 * (rec + float(((pred == 0) & (ys == 0)).sum() / max((ys == 0).sum(), 1)))
        print(f"our frames thr={thr}: accuracy {acc:.3f} balanced {bal:.3f} recall {rec:.3f} precision {prec:.3f}")

    # current classifier on the same frames, for a like-for-like comparison
    cur_pred, cur_true = [], []
    for i, f in enumerate(sample, start=1):
        lab = labels.get(str(i))
        p = frames / f"{f['id']}.jpg"
        if not lab or lab["pavement"] == "SKIP" or not p.exists():
            continue
        if cur is None:
            continue
        import scripts.train_real_vision as TR
        x, _road = TR.feats(str(p))
        pi, _pp = vision.predict(cur, x[None, :])
        cls = cur["classes"][int(pi[0])]
        cur_pred.append(1 if cls == "DEGRADED" else 0)
        cur_true.append(1 if lab["pavement"] != "GOOD" else 0)
    cur_metrics = {}
    if cur_pred:
        cp, ct = np.array(cur_pred), np.array(cur_true)
        cur_metrics = {"accuracy": round(float((cp == ct).mean()), 3),
                       "recall": round(float(((cp == 1) & (ct == 1)).sum() / max((ct == 1).sum(), 1)), 3),
                       "precision": round(float(((cp == 1) & (ct == 1)).sum() / max((cp == 1).sum(), 1)), 3),
                       "balanced": round(0.5 * (float(((cp == 1) & (ct == 1)).sum() / max((ct == 1).sum(), 1)) +
                                                float(((cp == 0) & (ct == 0)).sum() / max((ct == 0).sum(), 1))), 3)}
        print("current binary classifier on our frames:", cur_metrics)

    (OUT / "damage_detector.json").write_text(json.dumps({
        "dataset": "Hanno100/RoadDamageDetection-Egypt (Crack, Pothole)",
        "rdd_test_patch_accuracy": round(acc, 3),
        "current_classifier_on_our_frames": cur_metrics,
        "frames": rows}, indent=1))
    print("wrote reports/damage_detector.json")


if __name__ == "__main__":
    main()
