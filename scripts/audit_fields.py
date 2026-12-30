"""Which inputs are real, which are simulated, and which gaps could move the ranking.

Three numbers per field:
  coverage  - share of the 1,999 segments where the value is real (OSM, TfC, CAPMAS)
  weight    - the field's weight in the deployed score (standardised coefficient)
  leverage  - how much the ranking changes if the field is replaced by its mean,
              i.e. how much the score actually leans on it. A simulated field with
              high leverage is where real data would change decisions.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import features, pipeline  # noqa: E402

FIELD_OF = {
    "eb_log_rate": ("incident history", "simulated incidents"),
    "serious_share": ("incident history", "simulated incidents"),
    "night_inc_share": ("incident history", "simulated incidents"),
    "rain_inc_share": ("incident history", "simulated incidents"),
    "pci_deficit": ("pavement condition", "simulated inspection"),
    "log_aadt": ("traffic volume", "simulated AADT / TfC 2024"),
    "light_deficit": ("lighting", "simulated survey"),
    "curvature": ("geometry", "osm geometry"),
    "drain_deficit": ("drainage", "simulated survey"),
    "backlog_norm": ("maintenance history", "simulated orders"),
    "bridge": ("geometry", "osm"),
    "speed_norm": ("operating speed", "simulated"),
    "truck_share": ("vehicle mix", "simulated"),
    "junction_norm": ("junctions", "simulated"),
    "fog_index": ("weather", "simulated"),
    "interurban": ("region", "derived from osm"),
    "iu_x_speed": ("interaction", "derived"),
    "iu_x_truck": ("interaction", "derived"),
    "iu_x_junction": ("interaction", "derived"),
    "iu_x_light": ("interaction", "derived"),
}


def spearman(a, b):
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def main():
    world = pipeline.load_world()
    trained = pipeline.load_trained()
    feat = features.build_features(world)
    rows = feat["segments"]
    X = np.array([r["model_vector"] for r in rows], float)
    names = features.MODEL_FEATURES
    pois = trained["poisson"]
    mu, sd = np.asarray(pois["mean"]), np.asarray(pois["sd"])
    w = np.asarray(pois["weights"])
    Z = (X - mu) / np.maximum(sd, 1e-9)
    base = Z @ w
    base_order = np.argsort(-base)

    # coverage of the underlying real field, per segment
    cov = {}
    for s in world["segments"]:
        prov = s.get("provenance", {})
        for k, v in prov.items():
            real = not str(v).startswith("simulated") and v not in ("derived",)
            cov.setdefault(k, [0, 0])
            cov[k][1] += 1
            cov[k][0] += 1 if real else 0

    out = []
    for j, name in enumerate(names):
        col = X[:, j]
        col_sd = float(np.std(col))
        # leverage: ranking change when this feature is neutralised
        Xp = X.copy()
        Xp[:, j] = float(np.mean(col))
        zp = (Xp - mu) / np.maximum(sd, 1e-9)
        pert = zp @ w
        leverage = round(1.0 - spearman(base, pert), 4)
        field, source = FIELD_OF.get(name, (name, "?"))
        out.append({"feature": name, "field": field, "source": source,
                    "weight": round(float(w[j]), 4),
                    "weight_x_sd": round(float(abs(w[j]) * col_sd), 4),
                    "leverage_on_ranking": leverage})
    out.sort(key=lambda r: -r["leverage_on_ranking"])

    prov = {k: {"segments_real": v[0], "segments": v[1],
                "share_real": round(v[0] / max(v[1], 1), 3)} for k, v in sorted(cov.items())}
    res = {"segments": len(rows), "provenance": prov, "features": out}
    (ROOT / "reports" / "field_audit.json").write_text(json.dumps(res, indent=1))
    print(f"{'feature':18s} {'field':20s} {'source':22s} {'w*sd':>6s} {'leverage':>8s}")
    for r in out[:14]:
        print(f"{r['feature']:18s} {r['field']:20s} {r['source']:22s} "
              f"{r['weight_x_sd']:6.3f} {r['leverage_on_ranking']:8.3f}")
    print("\nprovenance coverage:")
    for k, v in prov.items():
        print(f"  {k:22s} {v['segments_real']:5d}/{v['segments']:5d}  {v['share_real']*100:5.1f}% real")


if __name__ == "__main__":
    main()
