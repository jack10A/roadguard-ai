"""Budget-parameterised maintenance plan with cited treatment effectiveness.

Benefit arithmetic uses ONLY treatments for which a published cost per fatality-and-serious-
injury (FSI) avoided exists, and names the source beside the number:

  iRAP Egypt Technical Report 2014 (World Bank / GARBLT, report AUS17950), Table 17,
  "The Safer Roads Investment Plan", currency EGP, 20-year horizon.

    Pave road surface                  cost per FSI saved  79,715 EGP   (BCR 2)
    Improve delineation                cost per FSI saved  84,390 EGP   (BCR 2)
    Street lighting (mid-block)        cost per FSI saved 167,008 EGP   (BCR 1)
    Roadside barriers - passenger side cost per FSI saved  60,196 EGP   (BCR 3)
    Clear roadside hazards - passenger side  172,206 EGP    (BCR 1)

Treatments with no defensible published figure are marked UNEVALUATED and are excluded from the
benefit arithmetic: pavement patching and drainage works. They appear in the plan as spend with
no evidence of effect, and are never counted as benefit.
"""
from __future__ import annotations
import json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import pipeline  # noqa: E402

# cited cost per FSI avoided (EGP, 2014 prices) and the segment condition each treats
CITED = {
    "RESURFACE": {"label": "Full resurfacing (pave road surface)", "cost_per_fsi": 79715,
                  "source": "iRAP Egypt 2014, Table 17", "targets": "pci"},
    "SIGNAGE": {"label": "Delineation, signing and barriers", "cost_per_fsi": 84390,
                "source": "iRAP Egypt 2014, Table 17", "targets": "curvature"},
    "LIGHTING": {"label": "Street lighting (mid-block)", "cost_per_fsi": 167008,
                 "source": "iRAP Egypt 2014, Table 17", "targets": "lux"},
}
UNEVALUATED = {
    "PATCH": {"label": "Pavement patching", "cost_per_km": 260000,
              "reason": "no published cost per FSI avoided for patching in the cited source"},
    "DRAINAGE": {"label": "Drainage works", "cost_per_km": 410000,
                 "reason": "no published cost per FSI avoided for drainage in the cited source"},
}
COST_PER_KM = {"RESURFACE": 850000, "SIGNAGE": 240000, "LIGHTING": 320000, "PATCH": 260000,
               "DRAINAGE": 410000}
SEVERITY_SHARE = 0.28      # serious+death share of incidents in the simulation
BUDGETS_M = [50, 100, 250, 500]


def condition_gap(row, target):
    """0..1, how badly the segment needs the treatment (1 = worst)."""
    if target == "pci":
        pci = row.get("pci") or 50.0
        return max(0.0, min(1.0, (100.0 - float(pci)) / 60.0))
    if target == "lux":
        lux = row.get("lux") or 22.0
        return max(0.0, min(1.0, (28.0 - float(lux)) / 28.0))
    if target == "curvature":
        return max(0.0, min(1.0, float(row.get("curvature") or 0.0)))
    return 0.0


def main():
    world = pipeline.load_world()
    scored = pipeline.score_all(world)
    rows = scored["rows"]
    segs = {s["segment_id"]: s for s in world["segments"]}
    ranked = sorted(rows, key=lambda r: -float(r.get("score", 0.0)))

    out = {"source": "iRAP Egypt Technical Report 2014 (World Bank/GARBLT, AUS17950), Table 17",
           "currency": "EGP, 2014 prices", "severity_share": SEVERITY_SHARE,
           "cited_treatments": CITED, "unevaluated": UNEVALUATED, "plans": {}}

    for budget_m in BUDGETS_M:
        budget = budget_m * 1_000_000
        # candidate treatments per segment, cheapest cited cost per FSI first
        cands = []
        for r in ranked:
            sid = r["segment_id"]
            seg = segs[sid]
            km = float(seg["length_km"])
            gap = {t: condition_gap({**seg, **r}, CITED[t]["targets"]) for t in CITED}
            for t, meta in CITED.items():
                if gap[t] < 0.25:
                    continue
                cost = COST_PER_KM[t] * km
                # The model decides WHERE the money goes (the ordering claim). The benefit is
                # priced only by the cited cost per FSI: benefit = spend / cost_per_FSI.
                # No effectiveness percentage is invented anywhere.
                cands.append({"segment_id": sid, "treatment": t, "cost": cost,
                              "fsi_avoided_cited": cost / meta["cost_per_fsi"],
                              "cost_per_fsi_cited": meta["cost_per_fsi"],
                              "expected_incidents_6m": float(r.get("pred_incidents_6m", 0.0)),
                              "gap": round(gap[t], 3), "km": round(km, 2),
                              "name": seg.get("name", "")})
        cands.sort(key=lambda c: -float(c["expected_incidents_6m"]))
        chosen, spend, done = [], 0.0, set()
        for c in cands:
            if c["segment_id"] in done:
                continue
            if spend + c["cost"] > budget:
                continue
            chosen.append(c); spend += c["cost"]; done.add(c["segment_id"])
        fsi_cited = sum(c["fsi_avoided_cited"] for c in chosen)
        # the ordering claim: the ranking recovers 0.885 of the achievable ordering (95% CI
        # 0.865-0.905), so the share of the achievable benefit the plan can reach is bounded by
        # that, not by 1.
        fsi_low = fsi_cited * 0.865
        fsi_high = fsi_cited
        out["plans"][str(budget_m)] = {
            "budget_egp": budget, "spent_egp": round(spend),
            "segments": len(chosen),
            "km": round(sum(c["km"] for c in chosen), 1),
            "fsi_avoided_cited": round(fsi_cited, 1),
            "fsi_avoided_range": [round(fsi_low, 1), round(fsi_high, 1)],
            "cost_per_fsi_cited_blended": round(spend / max(fsi_cited, 1e-9)),
            "by_treatment": {t: sum(1 for c in chosen if c["treatment"] == t) for t in CITED},
            "top": [{k: c[k] for k in ("segment_id", "name", "treatment", "km", "cost",
                                       "fsi_avoided_cited", "cost_per_fsi_cited")}
                    for c in chosen[:10]]}
    (ROOT / "reports/plan.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for b, p in out["plans"].items():
        print(f"budget {b}M: {p['segments']} segments, {p['km']} km, spent {p['spent_egp']/1e6:.1f}M, "
              f"FSI avoided {p['fsi_avoided_cited']} {p['fsi_avoided_range']} (cited rate), "
              f"cost per FSI {p['cost_per_fsi_cited_blended']}")
        print("   by treatment:", p["by_treatment"])


if __name__ == "__main__":
    main()
