"""Computer vision for pavement condition and lighting.

The inspection feed
-------------------
RoadGuard is meant to consume images from an inspection vehicle or dashcam. This
module turns a road image into (a) a pavement condition class and PCI estimate
and (b) a lighting class, which replace the hand-set pavement and lighting
values in the score.

What is real and what is not
----------------------------
The pipeline is real: image -> features -> classifier -> condition -> risk
score. The **images are synthetic**, rendered here from procedural asphalt,
crack, pothole, patching and lighting models, because no licensed labelled
Egyptian road-image dataset is available offline. The evaluation therefore
measures whether the classifier recovers the condition that was rendered, not
how it would perform on a real camera feed. `reports/vision_report.md` says so
in its first line.

Swapping in a real feed means replacing `synthesise()` with a loader and
re-running the same training and evaluation code.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.optimize import minimize

DATA = Path(__file__).resolve().parents[1] / "data"
IMG = 96

PAVEMENT_CLASSES = ["GOOD", "FAIR", "POOR"]
# mid-point PCI used when the vision model replaces the inspection value
PCI_BY_CLASS = {"GOOD": 88.0, "FAIR": 68.0, "POOR": 42.0}
LIGHTING_CLASSES = ["UNLIT", "LIT"]


# --------------------------------------------------------------------------- #
# image synthesis
# --------------------------------------------------------------------------- #
def _asphalt(rng, base=0.42, grain=0.045):
    img = np.full((IMG, IMG), base, float)
    img += ndimage.gaussian_filter(rng.normal(0, grain, (IMG, IMG)), 0.6)
    # coarse aggregate speckle
    speck = rng.random((IMG, IMG)) < 0.05
    img[speck] += rng.normal(0, 0.08, speck.sum())
    return np.clip(img, 0, 1)


def _cracks(img, rng, n):
    """Thin dark polylines - the signature of fatigue and block cracking."""
    for _ in range(n):
        y, x = rng.integers(0, IMG), rng.integers(0, IMG)
        ang = rng.uniform(0, 2 * np.pi)
        length = rng.integers(12, 45)
        width = 1 if rng.random() < 0.7 else 2
        for _ in range(length):
            ang += rng.normal(0, 0.35)
            y = int(np.clip(y + np.sin(ang), 0, IMG - 1))
            x = int(np.clip(x + np.cos(ang), 0, IMG - 1))
            img[max(0, y - width):y + width + 1, max(0, x - width):x + width + 1] *= 0.55
    return img


def _potholes(img, rng, n):
    """Dark, soft-edged blobs with a brighter rim."""
    yy, xx = np.mgrid[0:IMG, 0:IMG]
    for _ in range(n):
        cy, cx = rng.integers(8, IMG - 8), rng.integers(8, IMG - 8)
        r = rng.integers(4, 11)
        d = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
        hole = np.clip((r - d) / 2.5, 0, 1)
        rim = np.clip((d - r) / 2.0, 0, 1) * np.clip((r + 4 - d) / 2.0, 0, 1)
        img *= (1 - 0.55 * hole)
        img += 0.10 * rim
    return np.clip(img, 0, 1)


def _patch(img, rng):
    """A rectangular repair patch with slightly different tone."""
    h, w = rng.integers(10, 26), rng.integers(14, 40)
    y, x = rng.integers(0, IMG - h), rng.integers(0, IMG - w)
    img[y:y + h, x:x + w] = np.clip(img[y:y + h, x:x + w] + rng.normal(0.06, 0.02), 0, 1)
    return img


def _lighting(rgb, rng, lit, night):
    """Apply daylight, dusk or night (headlight cone) lighting.

    Exposure, ambient light and sensor noise vary per frame, and dusk frames are
    deliberately ambiguous, so the lighting task is not separable by brightness
    alone - a classifier has to use the lamp structure.
    """
    exposure = rng.uniform(0.55, 1.55)
    if not night:
        tint = np.array([1.0, 0.98, 0.94]) if lit else [0.96, 0.96, 0.99]
        out = rgb * tint * exposure * rng.uniform(0.9, 1.05)
        return np.clip(out + rng.normal(0, 0.015, out.shape), 0, 1)
    # night or dusk: dark scene with a headlight cone from the bottom centre
    dusk = rng.random() < 0.35
    yy, xx = np.mgrid[0:IMG, 0:IMG]
    cone = np.exp(-((xx - IMG / 2) ** 2) / (2 * (IMG / 3.2) ** 2)) * \
           np.clip(1.0 - yy / IMG, 0.05, 1.0)
    ambient = 0.34 if dusk else 0.09
    lamp = (0.55 if dusk else 0.80) if lit else (0.16 if dusk else 0.18)
    gain = ambient + lamp * cone
    out = rgb * gain[:, :, None] * np.array([1.0, 0.97, 0.88]) * exposure
    if lit and rng.random() > 0.45:  # lamps are sometimes outside the crop
        for _ in range(rng.integers(1, 4)):
            cy, cx = rng.integers(0, IMG // 2), rng.integers(0, IMG)
            d2 = (yy - cy) ** 2 + (xx - cx) ** 2
            out = out + (0.45 * np.exp(-d2 / 70.0))[:, :, None] * exposure
    out = ndimage.gaussian_filter(out, (0.5, 0.5, 0))
    return np.clip(out + rng.normal(0, 0.02, out.shape), 0, 1)


def synthesise(pci: float, lit: bool, rng, night_prob=0.45) -> np.ndarray:
    """Render one road image for a segment with latent condition `pci`."""
    severity = float(np.clip((75.0 - pci) / 45.0, 0.0, 1.0))     # 0 good .. 1 poor
    grey = _asphalt(rng, base=0.44 + 0.10 * (1 - severity))
    if severity > 0.15:
        grey = _cracks(grey, rng, int(rng.integers(0, 3) + severity * 7))
    if severity > 0.45:
        grey = _potholes(grey, rng, int(rng.integers(0, 2) + (severity - 0.45) * 6))
    if rng.random() < 0.25:
        grey = _patch(grey, rng)
    rgb = np.stack([grey * 0.98, grey, grey * 1.02], axis=-1)
    night = rng.random() < night_prob
    return _lighting(rgb, rng, lit, night)


# --------------------------------------------------------------------------- #
# features
# --------------------------------------------------------------------------- #
def features(rgb: np.ndarray) -> np.ndarray:
    grey = rgb.mean(axis=2)
    gy = ndimage.sobel(grey, axis=0)
    gx = ndimage.sobel(grey, axis=1)
    grad = np.hypot(gx, gy)
    mu, sd = float(grey.mean()), float(grey.std()) + 1e-6

    edges = ndimage.gaussian_filter(grad, 0.8)
    edge_density = float((edges > np.percentile(edges, 85)).mean())

    # dark defects: potholes and deep cracks
    dark = (grey < mu - 1.4 * sd).astype(float)
    dark_ratio = float(dark.mean())
    dark_components = float(ndimage.label(dark)[1]) / 100.0

    # thin structures: cracks survive a top-hat, potholes do not
    tophat = ndimage.white_tophat(1 - grey, size=5)
    thin = (tophat > np.percentile(tophat, 97)).astype(float)
    thin_ratio = float(thin.mean())

    # texture roughness at two scales
    local = ndimage.uniform_filter(grey, 7)
    rough = float(ndimage.uniform_filter((grey - local) ** 2, 7).mean() ** 0.5)

    bright = float((grey > 0.85).mean())
    sat = float((rgb.max(axis=2) - rgb.min(axis=2)).mean())

    hist = np.histogram(grey, bins=6, range=(0, 1), density=True)[0]
    # contrast-normalised versions, so exposure and sensor gain do not swamp the
    # defect signal (a real inspection feed has the same problem)
    inv = 1.0 / max(mu, 0.05)
    return np.concatenate([[mu, sd, sd * inv, float(grad.mean()), float(grad.mean()) * inv,
                            edge_density, dark_ratio, dark_components, thin_ratio,
                            rough, rough * inv, bright, sat], hist])


# --------------------------------------------------------------------------- #
# classifier
# --------------------------------------------------------------------------- #
def fit_logreg(X, y, n_classes, l2=1.0, iters=400):
    mu, sd = X.mean(0), X.std(0)
    sd[sd < 1e-9] = 1.0
    Z = np.c_[np.ones(len(X)), (X - mu) / sd]
    Y = np.eye(n_classes)[y]
    n, d = Z.shape
    W0 = np.zeros((d, n_classes))

    def loss(w):
        W = w.reshape(d, n_classes)
        logits = Z @ W
        logits -= logits.max(1, keepdims=True)
        p = np.exp(logits)
        p /= p.sum(1, keepdims=True)
        return float(-np.sum(Y * np.log(p + 1e-12)) / n + 0.5 * l2 * np.sum(W[1:] ** 2) / n)

    def grad(w):
        W = w.reshape(d, n_classes)
        logits = Z @ W
        logits -= logits.max(1, keepdims=True)
        p = np.exp(logits)
        p /= p.sum(1, keepdims=True)
        g = Z.T @ (p - Y) / n
        g[1:] += l2 * W[1:] / n
        return g.ravel()

    res = minimize(loss, W0.ravel(), jac=grad, method="L-BFGS-B",
                   options={"maxiter": iters})
    return {"W": res.x.reshape(d, n_classes), "mean": mu, "sd": sd,
            "classes": n_classes, "converged": bool(res.success), "loss": float(res.fun)}


def predict(model, X):
    Z = np.c_[np.ones(len(X)), (X - model["mean"]) / model["sd"]]
    logits = Z @ model["W"]
    logits -= logits.max(1, keepdims=True)
    p = np.exp(logits)
    p /= p.sum(1, keepdims=True)
    return p.argmax(1), p


# --------------------------------------------------------------------------- #
# dataset + evaluation
# --------------------------------------------------------------------------- #
def build_dataset(n=1200, seed=5):
    rng = np.random.default_rng(seed)
    images, y_pave, y_light, pcis = [], [], [], []
    for i in range(n):
        pci = float(np.clip(rng.normal(66, 16), 25, 95))
        lit = bool(rng.random() < 0.55)
        img = synthesise(pci, lit, rng)
        images.append(features(img))
        y_pave.append(0 if pci >= 78 else (1 if pci >= 58 else 2))
        y_light.append(1 if lit else 0)
        pcis.append(pci)
    return np.array(images), np.array(y_pave), np.array(y_light), np.array(pcis)


def evaluate(n=1200, seed=5, test_frac=0.3, l2=2.0):
    X, y_pave, y_light, pcis = build_dataset(n, seed)
    rng = np.random.default_rng(seed + 1)
    idx = rng.permutation(len(X))
    cut = int(len(X) * (1 - test_frac))
    tr, te = idx[:cut], idx[cut:]

    out = {"n_images": n, "n_train": len(tr), "n_test": len(te),
           "image_px": IMG, "synthetic": True}
    for name, y, classes in (("pavement", y_pave, PAVEMENT_CLASSES),
                             ("lighting", y_light, LIGHTING_CLASSES)):
        model = fit_logreg(X[tr], y[tr], len(classes), l2=l2)
        pred, prob = predict(model, X[te])
        acc = float((pred == y[te]).mean())
        cm = np.zeros((len(classes), len(classes)), int)
        for t, p in zip(y[te], pred):
            cm[t, p] += 1
        # macro F1
        f1s = []
        for c in range(len(classes)):
            tp = cm[c, c]
            fp = cm[:, c].sum() - tp
            fn = cm[c, :].sum() - tp
            prec = tp / max(tp + fp, 1)
            rec = tp / max(tp + fn, 1)
            f1s.append(2 * prec * rec / max(prec + rec, 1e-9))
        out[name] = {
            "classes": classes,
            "accuracy": round(acc, 4),
            "macro_f1": round(float(np.mean(f1s)), 4),
            "confusion": cm.tolist(),
            "baseline_majority": round(float(np.bincount(y[te]).max() / len(te)), 4),
            "mean_confidence": round(float(prob.max(1).mean()), 3),
        }
        if name == "pavement":
            out["pavement"]["mae_pci"] = round(float(np.mean(
                [abs(PCI_BY_CLASS[classes[p]] - pcis[te][i]) for i, p in enumerate(pred)])), 2)
        # refit on everything for the shipped model
        model_full = fit_logreg(X, y, len(classes), l2=l2)
        save_model(name, model_full, classes)
    return out


def _true_pci(cls_idx, classes):
    return PCI_BY_CLASS[classes[cls_idx]]


def save_model(name, model, classes):
    DATA.mkdir(exist_ok=True)
    (DATA / f"vision_{name}.json").write_text(json.dumps({
        "W": model["W"].tolist(), "mean": model["mean"].tolist(),
        "sd": model["sd"].tolist(), "classes": classes}))


def load_model(name):
    p = DATA / f"vision_{name}.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    return {"W": np.array(d["W"]), "mean": np.array(d["mean"]),
            "sd": np.array(d["sd"]), "classes": d["classes"]}


def classify_image(rgb, pave_model=None, light_model=None) -> dict:
    """Run the shipped models on one image."""
    pave_model = pave_model or load_model("pavement")
    light_model = light_model or load_model("lighting")
    if pave_model is None or light_model is None:
        return {}
    f = features(rgb)[None, :]
    pi, pp = predict(pave_model, f)
    li, lp = predict(light_model, f)
    cls = pave_model["classes"][int(pi[0])]
    return {
        "pavement_class": cls,
        "pci_estimate": PCI_BY_CLASS[cls],
        "pavement_confidence": round(float(pp.max()), 3),
        "lighting": light_model["classes"][int(li[0])],
        "lighting_confidence": round(float(lp.max()), 3),
    }


def observe_segments(segments, seed=17):
    """Simulate an inspection pass: one image per segment, classified."""
    rng = np.random.default_rng(seed)
    pave = load_model("pavement")
    light = load_model("lighting")
    out = {}
    for s in segments:
        img = synthesise(s["pci"], s["lit"], rng, night_prob=0.5)
        f = features(img)[None, :]
        pi, pp = predict(pave, f)
        li, lp = predict(light, f)
        cls = pave["classes"][int(pi[0])]
        out[s["segment_id"]] = {
            "pavement_class": cls,
            "pci_cv": PCI_BY_CLASS[cls],
            "pavement_confidence": round(float(pp.max()), 3),
            "lighting": light["classes"][int(li[0])],
            "lighting_confidence": round(float(lp.max()), 3),
        }
    return out
