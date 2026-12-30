"""Evaluate the rail scorer against its hidden future, the same way as roads.

Rankings compared, all scored once at the end against the hidden six-month
future that no model saw:

  current practice   worst track first, crossings weighted in (a plausible
                     engineering heuristic, not a model)
  crossings only     rank by level crossings per km
  model, by rate     the fitted Poisson GLM ranked by accidents per train-km
  model, by count    the same model ranked by expected accidents (deployed)
  oracle             the hidden truth itself

Writes reports/rail_eval.json and reports/rail_eval.md.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import rail  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
KS = [10, 25, 50]
REPORTS = ROOT / "reports"


def precision_at_k(order, truth_order, k):
    return len(set(order[:k]) & set(truth_order[:k])) / k


def ndcg_at_k(order, truth, k):
    gains = np.asarray(truth, float)[order[:k]]
    disc = 1.0 / np.log2(np.arange(2, k + 2))
    ideal = np.sort(np.asarray(truth, float))[::-1][:k]
    return float((gains * disc).sum() / float((ideal * disc).sum()))


def spearman(a, b):
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def bootstrap_ci(score, truth, k=25, n=400, seed=0):
    rng = np.random.default_rng(seed)
    m = len(score)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, m, m)
        top = set(np.argsort(-truth[idx])[:k])
        vals.append(len(set(np.argsort(-score[idx])[:k]) & top) / k)
    vals = np.sort(vals)
    return [round(float(vals[int(0.025 * n)]), 3), round(float(vals[int(0.975 * n)]), 3)]


def evaluate(seed):
    world = rail.build_world(seed)
    model = rail.fit(world)
    rows = rail.score(world, model)
    heur = {r["segment_id"]: r["score"] for r in rail.heuristic(world)}
    sid = [r["segment_id"] for r in rows]
    truth = np.array([world["future"][s]["expected"] for s in sid])
    realised = np.array([world["future"][s]["realised"] for s in sid])
    truth_order = np.argsort(-truth)

    variants = {
        "current_practice": np.array([heur[s] for s in sid]),
        "crossings_only": np.array([next(r["crossings"] for r in rows if r["segment_id"] == s)
                                    for s in sid], float),
        "model_rate": np.array([r["rate"] for r in rows]),
        "model_count": np.array([r["score"] for r in rows]),
    }
    out = {"seed": seed, "segments": len(sid),
           "network_expected": round(float(truth.sum()), 1),
           "network_realised": int(realised.sum()),
           "variants": {}}
    for name, sc in variants.items():
        order = np.argsort(-sc)
        out["variants"][name] = {
            "precision": {f"@{k}": round(precision_at_k(order, truth_order, k), 4) for k in KS},
            "ndcg@25": round(ndcg_at_k(order, truth, 25), 4),
            "spearman": round(spearman(sc, truth), 4),
            "capture@25": round(float(realised[order[:25]].sum() / max(realised.sum(), 1)), 4),
            "ci25": bootstrap_ci(sc, truth, 25, seed=seed),
        }
    out["variants"]["oracle"] = {
        "precision": {f"@{k}": 1.0 for k in KS}, "ndcg@25": 1.0, "spearman": 1.0,
        "capture@25": round(float(realised[truth_order[:25]].sum() / max(realised.sum(), 1)), 4)}
    return out


def main():
    runs = [evaluate(s) for s in SEEDS]
    agg = {}
    for name in runs[0]["variants"]:
        agg[name] = {}
        for k in KS:
            vals = [r["variants"][name]["precision"][f"@{k}"] for r in runs]
            agg[name][f"precision@{k}"] = round(float(np.mean(vals)), 4)
        for metric in ("ndcg@25", "spearman", "capture@25"):
            vals = [r["variants"][name][metric] for r in runs]
            agg[name][metric] = round(float(np.mean(vals)), 4)
        if "ci25" in runs[0]["variants"][name]:
            agg[name]["ci25_by_seed"] = [r["variants"][name]["ci25"] for r in runs]

    out = {"seeds": SEEDS, "runs": runs, "mean": agg,
           "note": ("rail: hidden truth is the latent accident rate per train-km times "
                    "exposure; precision@k is against the true top k by expected accidents")}
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "rail_eval.json").write_text(json.dumps(out, indent=1))

    L = ["# Rail evaluation", "",
         f"Three seeds ({', '.join(str(s) for s in SEEDS)}). Every ranking is scored once, at the "
         "end, against the hidden six-month future that no model saw. `precision@k` = share of the "
         "ranking's top k that sits in the true top k by expected accidents.", "",
         "| Ranking | precision@10 | precision@25 | precision@50 | NDCG@25 | Spearman |",
         "|---|---|---|---|---|---|"]
    labels = {"current_practice": "Current practice (worst track, crossings)",
              "crossings_only": "Level crossings per km only",
              "model_rate": "Fitted model, ranked by rate per train-km",
              "model_count": "**Fitted model, ranked by expected accidents (deployed)**",
              "oracle": "Oracle (hidden truth)"}
    for name, a in agg.items():
        L.append(f"| {labels.get(name, name)} | {a['precision@10']:.3f} | {a['precision@25']:.3f} | "
                 f"{a['precision@50']:.3f} | {a['ndcg@25']:.3f} | {a['spearman']:.3f} |")
    L += ["", "## Per seed", "",
          "| Seed | segments | expected accidents | realised | model p@25 | current practice p@25 |",
          "|---|---|---|---|---|---|"]
    for r in runs:
        L.append(f"| {r['seed']} | {r['segments']} | {r['network_expected']} | "
                 f"{r['network_realised']} | {r['variants']['model_count']['precision']['@25']:.2f} | "
                 f"{r['variants']['current_practice']['precision']['@25']:.2f} |")
    L += ["", "## Reading it", "",
          f"The deployed rail ranking puts {agg['model_count']['precision@25']:.3f} of its top 25 in "
          f"the true top 25, against {agg['current_practice']['precision@25']:.3f} for current "
          f"practice. Interval per seed: "
          + "; ".join(f"{c[0]:.2f}-{c[1]:.2f}" for c in agg['model_count']['ci25_by_seed']) + ".",
          "", "Caveat that belongs with every rail number: OSM tags line speed on 2% of segments and "
          "track count on 4%, so the model leans on simulated values for those two more heavily than "
          "the road model does. The rail network is also much smaller than the road network, so the "
          "top-25 metrics are noisier.", ""]
    (REPORTS / "rail_eval.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:14]))


if __name__ == "__main__":
    main()
