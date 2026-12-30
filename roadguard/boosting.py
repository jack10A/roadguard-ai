"""A small gradient-boosted trees implementation (Poisson loss).

Why hand-rolled: the project ships with numpy and scipy only, and adding a
gradient-boosting dependency for one model would be the only heavy dependency in
the repo. Depth-2 trees on binned features are enough for a few thousand rows.

The model predicts a log rate; callers add the log exposure offset themselves.
"""
from __future__ import annotations

import numpy as np


def _bin_edges(X, n_bins=24):
    return [np.unique(np.quantile(X[:, j], np.linspace(0, 1, n_bins + 1)))[1:-1]
            for j in range(X.shape[1])]


def _apply_bins(X, edges):
    B = np.zeros(X.shape, dtype=np.int16)
    for j, e in enumerate(edges):
        B[:, j] = np.searchsorted(e, X[:, j])
    return B


def fit(X, y, off, n_rounds=200, lr=0.05, depth=2, l2=1.0, n_bins=24, seed=0):
    rng = np.random.default_rng(seed)
    edges = _bin_edges(X, n_bins)
    B = _apply_bins(X, edges)
    n, p = X.shape
    F = np.full(n, np.log(max(y.sum(), 1e-6) / max(np.exp(off).sum(), 1e-9)))
    trees = []
    for _ in range(n_rounds):
        lam = np.exp(np.clip(F + off, -20, 20))
        g = y - lam
        h = np.maximum(lam, 1e-6)
        best = None
        for j in range(p):
            nb = int(B[:, j].max()) + 1
            G = np.bincount(B[:, j], weights=g, minlength=nb)
            H = np.bincount(B[:, j], weights=h, minlength=nb)
            cg, ch = np.cumsum(G), np.cumsum(H)
            tg, th = G.sum(), H.sum()
            for k in range(nb - 1):
                gl, hl = cg[k], ch[k]
                gr, hr = tg - gl, th - hl
                if hl < 1e-6 or hr < 1e-6:
                    continue
                gain = gl * gl / (hl + l2) + gr * gr / (hr + l2) - tg * tg / (th + l2)
                if best is None or gain > best[0]:
                    best = (gain, j, k)
        if best is None:
            break
        _, j, k = best
        left = B[:, j] <= k
        tree = {"feature": j, "bin": k, "left": {}, "right": {}}
        for side, mask in (("left", left), ("right", ~left)):
            if mask.sum() == 0:
                tree[side] = {"value": 0.0}
                continue
            if depth <= 1:
                tree[side] = {"value": float(g[mask].sum() / (h[mask].sum() + l2))}
                continue
            best2 = None
            for j2 in range(p):
                nb = int(B[mask, j2].max()) + 1
                G = np.bincount(B[mask, j2], weights=g[mask], minlength=nb)
                H = np.bincount(B[mask, j2], weights=h[mask], minlength=nb)
                cg, ch = np.cumsum(G), np.cumsum(H)
                tg, th = G.sum(), H.sum()
                for k2 in range(nb - 1):
                    gl, hl = cg[k2], ch[k2]
                    gr, hr = tg - gl, th - hl
                    if hl < 1e-6 or hr < 1e-6:
                        continue
                    gain = gl * gl / (hl + l2) + gr * gr / (hr + l2) - tg * tg / (th + l2)
                    if best2 is None or gain > best2[0]:
                        best2 = (gain, j2, k2)
            if best2 is None:
                tree[side] = {"value": float(g[mask].sum() / (h[mask].sum() + l2))}
                continue
            _, j2, k2 = best2
            m2 = B[:, j2] <= k2
            tree[side] = {
                "feature": j2, "bin": k2,
                "left": {"value": float(g[mask & m2].sum() / (h[mask & m2].sum() + l2))},
                "right": {"value": float(g[mask & ~m2].sum() / (h[mask & ~m2].sum() + l2))},
            }
        F = F + lr * _predict_tree(tree, B)
        trees.append(tree)
    return {"trees": trees, "edges": edges, "lr": lr, "base": float(F[0]) if False else None,
            "offset_mean": 0.0}


def _predict_tree(tree, B):
    out = np.zeros(B.shape[0])
    if "value" in tree:
        out[:] = tree["value"]
        return out
    left = B[:, tree["feature"]] <= tree["bin"]
    for side, mask in (("left", left), ("right", ~left)):
        node = tree[side]
        if "value" in node:
            out[mask] = node["value"]
        else:
            m2 = B[:, node["feature"]] <= node["bin"]
            out[mask & m2] = node["left"]["value"]
            out[mask & ~m2] = node["right"]["value"]
    return out


def predict(model, X, off, base):
    B = _apply_bins(X, model["edges"])
    F = np.full(X.shape[0], base)
    for tree in model["trees"]:
        F = F + model["lr"] * _predict_tree(tree, B)
    return np.exp(np.clip(F + off, -20, 20))
