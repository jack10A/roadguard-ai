"""What a pound buys on road against rail, under one budget.

Both planners are the same solver with the same constraint set; only the asset
type, its candidates and its costs differ. Each plan is scored twice: by the
model's own estimate, and against that asset type's hidden truth.

The comparison is a portfolio question, not a like-for-like measurement: the two
truths are separate simulations, road incidents and train accidents are different
events with different severity, and a road incident is not worth a train
accident. What the table supports is "for the same money, this is how many events
each side's model says it can prevent, and how many it actually prevents in its
own simulation" - nothing about which event matters more.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import asset_types, optimize, pipeline, rail, sim  # noqa: E402

BUDGETS = [("tight", 30_000_000, 150), ("medium", 80_000_000, 400), ("loose", 200_000_000, 900)]
SEED = 20261230
REPORTS = ROOT / "reports"


def road_side(seed):
    world = sim.build_world(seed)
    res = pipeline.score_all(world)
    rows, trained = res["rows"], res["trained"]
    risk = float(sum(world["future"][s["segment_id"]]["expected_incidents"] for s in rows))
    out = []
    for name, budget, days in BUDGETS:
        p = pipeline.plan(rows, trained, budget=budget, crew_days=days, method="milp")
        true_benefit = optimize.true_benefit(p["orders"], world, __import__("roadguard.config",
                                                                           fromlist=["x"]).TRUE_COEF)
        out.append({"scenario": name, "budget": budget, "orders": p["n_orders"],
                    "spend": p["budget_used"],
                    "model_avoided": round(float(sum(o["est_incidents_avoided"] for o in p["orders"])), 2),
                    "true_avoided": round(float(true_benefit), 2),
                    "network_risk": round(risk, 1)})
    return out


def rail_side(seed):
    world = rail.build_world(seed)
    model = rail.fit(world)
    rows = rail.score(world, model)
    risk = float(sum(f["expected"] for f in world["future"].values()))
    asset = asset_types.get("rail")
    out = []
    for name, budget, days in BUDGETS:
        p = rail.plan(rows, model, budget, days, method="milp", asset=asset)
        out.append({"scenario": name, "budget": budget, "orders": p["n_orders"],
                    "spend": p["budget_used"],
                    "model_avoided": round(float(sum(o["est_incidents_avoided"] for o in p["orders"])), 2),
                    "true_avoided": round(rail.true_benefit(p["orders"], world, asset), 2),
                    "network_risk": round(risk, 1)})
    return out


def main(seed=SEED):
    road, rail_rows = road_side(seed), rail_side(seed)
    for side in (road, rail_rows):
        for r in side:
            r["egp_per_true_event"] = (round(r["spend"] / r["true_avoided"])
                                       if r["true_avoided"] > 0 else None)
            r["true_share_of_risk"] = round(100 * r["true_avoided"] / r["network_risk"], 3)
    out = {"seed": seed, "roads": road, "rail": rail_rows,
           "note": ("same solver, same constraints, separate simulations; road incidents and train "
                    "accidents are different events, so compare cost per event avoided, not events")}
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "asset_comparison.json").write_text(json.dumps(out, indent=1))

    L = ["# What a pound buys: road against rail", "",
         f"Seed {seed}. One solver, one constraint set, two asset types. Each plan is scored by the "
         "model's estimate and against that asset type's own hidden truth.", "",
         "| Scenario | Asset | Orders | Spend (EGP) | Avoided (model) | Avoided (true) | EGP per true event | Share of network risk |",
         "|---|---|---|---|---|---|---|---|"]
    for side, label in ((road, "Roads"), (rail_rows, "Rail")):
        for r in side:
            L.append(f"| {r['scenario']} | {label} | {r['orders']} | {r['spend']:,} | "
                     f"{r['model_avoided']:.1f} | {r['true_avoided']:.1f} | "
                     f"{('{:,.0f}'.format(r['egp_per_true_event']) if r['egp_per_true_event'] else 'n/a')} | "
                     f"{r['true_share_of_risk']:.2f}% |")
    L += ["", "## How to read it", "",
          "- The rail network is 6,494 km of track against 4,199 km of road, but a train accident and "
          "a road incident are different events with different severity, so the two 'avoided' columns "
          "are not commensurable. The usable comparison is **EGP per event avoided inside each "
          "simulation**, and the share of that network's own risk a budget removes.",
          "- Both sides are simulated: road incidents from the road generator, train accidents from "
          "the rail one. Neither is a real accident record.",
          "- The rail model's external check is weak (CAPMAS regional correlation -0.09, see "
          "`reports/rail_eval.md`), so its cost-per-event figure is the least trustworthy number in "
          "this table.", ""]
    (REPORTS / "asset_comparison.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
