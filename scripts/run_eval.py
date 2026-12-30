"""RoadGuard AI evaluation harness.

Produces reports/eval_results.json and reports/eval_report.md.

Everything is scored against the simulation's hidden ground truth:
  * latent expected incidents over an unseen 6-month future window
  * realised incidents drawn from that latent rate
The models never see either.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from roadguard import config as C          # noqa: E402
from roadguard import explain, features, models, optimize, pipeline, sim  # noqa: E402

REPORTS = ROOT / "reports"
DATA = ROOT / "data"
MODELS = ["manager", "deck", "ltr", "outcome", "outcome_count"]
MODEL_NAMES = {
    "manager": "Current practice (heuristic)",
    "deck": "Hand-tuned deck weights",
    "ltr": "Learned: learning-to-rank on decisions",
    "outcome": "Learned: outcome-calibrated, ranked by rate",
    "outcome_count": "Learned: outcome-calibrated, ranked by expected incidents (deployed)",
    "oracle": "Oracle (hidden ground truth)",
}
SEEDS = [20261230, 20260101, 20260704]
SCENARIOS = [("tight", 30_000_000, 150), ("medium", 80_000_000, 400), ("loose", 200_000_000, 900)]
KS = [10, 25, 50]


# --------------------------------------------------------------------------- #
def rank_of(values):
    """Indices sorted best-first."""
    return np.argsort(-np.asarray(values, float))


def precision_at_k(order, truth_order, k):
    return len(set(order[:k]) & set(truth_order[:k])) / k


def capture_at_k(order, realized, k):
    sel = realized[order[:k]].sum()
    return float(sel / max(realized.sum(), 1e-9))


def ndcg_at_k(order, truth, k):
    gains = np.asarray(truth, float)[order[:k]]
    disc = 1.0 / np.log2(np.arange(2, k + 2))
    dcg = float((gains * disc).sum())
    ideal = np.sort(np.asarray(truth, float))[::-1][:k]
    idcg = float((ideal * disc).sum())
    return dcg / idcg if idcg > 0 else 0.0


def spearman(a, b):
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


# --------------------------------------------------------------------------- #
def oracle_plan(world, rows, budget, crew_days):
    """MILP selection scored with the hidden ground truth."""
    segs = {s["segment_id"]: s for s in world["segments"]}
    cands = []
    for r in rows:
        s = segs[r["segment_id"]]
        lam = sim.true_rate(s, s["random_effect"], 1) * optimize.HORIZON_MONTHS / 12.0
        contribs = {
            "pavement": C.TRUE_COEF["pci_deficit"] * (100 - s["pci"]),
            "lighting": C.TRUE_COEF["light_deficit"] * (1 - s["lux"] / 28),
            "geometry": C.TRUE_COEF["curvature"] * s["curvature"],
            "drainage": C.TRUE_COEF["drain_deficit"] * (1 - s["drainage"]),
            "maintenance": C.TRUE_COEF["backlog"] * min(24.0, max(0.0, s["backlog_months"])),
        }
        pos = {k: max(0.0, v) for k, v in contribs.items()}
        tot = sum(pos.values()) or 1.0
        for itype, spec in C.INTERVENTIONS.items():
            comp = optimize.INTERVENTION_COMPONENT[itype]
            share = pos.get(comp, 0.0) / tot
            benefit = lam * (1.0 - np.exp(-spec["effect"] * max(0.0, contribs[comp])))
            cost = spec["cost_base"] + spec["cost_per_km"] * r["length_km"]
            days = spec["crew_days_per_km"] * r["length_km"] + 0.5
            cands.append({"segment_id": r["segment_id"], "type": itype, "label": spec["label"],
                          "cost_egp": round(cost), "crew_days": round(days, 1),
                          "est_incidents_avoided": benefit,
                          "benefit_per_egp": benefit / cost,
                          "component": comp, "share": round(share, 3), "lam": round(lam, 3)})
    return optimize.solve(cands, budget=budget, crew_days=crew_days, method="milp")


def evaluate_world(seed, asset_type=None):
    world = sim.build_world(seed)
    res = pipeline.score_all(world, asset_type=asset_type)
    rows = res["rows"]
    trained = res["trained"]
    sid = [r["segment_id"] for r in rows]
    true_lam = np.array([world["future"][s]["expected_incidents"] for s in sid])
    realized = np.array([world["future"][s]["realized_incidents"] for s in sid])
    serious = np.array([world["future"][s]["realized_serious"] for s in sid])
    truth_order = rank_of(true_lam)

    out = {"seed": seed, "models": {}, "plan": {}, "explanations": {},
           "data": {"segments": len(rows),
                    "incidents_history": len(world["incidents"]),
                    "orders_history": len(world["orders"]),
                    "future_realized": int(realized.sum()),
                    "future_expected": round(float(true_lam.sum()), 1),
                    "corridors": len({r["name"] for r in rows}),
                    "total_km": round(sum(r["length_km"] for r in rows), 1)}}

    for key in MODELS:
        order = rank_of([r["raw"][key] for r in rows])
        m = {
            "precision": {f"@{k}": round(precision_at_k(order, truth_order, k), 4) for k in KS},
            "capture": {f"@{k}": round(capture_at_k(order, realized, k), 4) for k in KS},
            "ndcg@25": round(ndcg_at_k(order, true_lam, 25), 4),
            "spearman": round(spearman([r["raw"][key] for r in rows], true_lam), 4),
            "serious_capture@25": round(float(serious[order[:25]].sum() / max(serious.sum(), 1)), 4),
        }
        # missing-data subgroup
        sub = [i for i, r in enumerate(rows) if r["lux_missing"]]
        if sub:
            m["precision@25_missing_lighting"] = round(
                precision_at_k(order, truth_order, len(sub)) if len(sub) >= 5 else None, 4)
        out["models"][key] = m

    # oracle row (sanity: precision must be 1.0)
    order = truth_order
    out["models"]["oracle"] = {
        "precision": {f"@{k}": round(precision_at_k(order, truth_order, k), 4) for k in KS},
        "capture": {f"@{k}": round(capture_at_k(order, realized, k), 4) for k in KS},
        "ndcg@25": round(ndcg_at_k(order, true_lam, 25), 4),
        "spearman": 1.0,
        "serious_capture@25": round(float(serious[order[:25]].sum() / max(serious.sum(), 1)), 4),
    }

    # ---- planning layer ------------------------------------------------
    plans = {}
    for scen, budget, days in SCENARIOS:
        row = {}
        for method in ("ranked", "greedy", "milp"):
            p = pipeline.plan(rows, trained, budget=budget, crew_days=days, method=method,
                              asset_type=asset_type)
            p["true_benefit"] = round(optimize.true_benefit(p["orders"], world, C.TRUE_COEF), 3)
            row[method] = p
        oracle = oracle_plan(world, rows, budget, days)
        row["oracle"] = {"n_orders": oracle["n_orders"], "budget_used": oracle["budget_used"],
                         "crew_days_used": oracle["crew_days_used"],
                         "true_benefit": round(float(sum(c["est_incidents_avoided"]
                                                         for c in oracle["orders"])), 3)}
        total_risk = float(true_lam.sum())
        for name, p in row.items():
            p["risk_reduction_pct"] = round(100 * p["true_benefit"] / total_risk, 2)
            p["regret_vs_oracle"] = round(1 - p["true_benefit"] / max(row["oracle"]["true_benefit"], 1e-9), 4)
            p.pop("orders", None)
            p.pop("solver", None)
        plans[scen] = {"budget_egp": budget, "crew_days": days, "planners": row}
    out["plan"] = {"network_expected_incidents_6m": round(float(true_lam.sum()), 1), "scenarios": plans}

    # ---- explanation layer ---------------------------------------------
    clean, corrupted, sim_llm = [], [], []
    for i, r in enumerate(rows[:120]):
        payload = pipeline.payload_for(r, trained, asset_type=asset_type)
        det = explain.deterministic_explain(payload)
        clean.append(explain.verify(det, payload))
        # corrupt: swap in another segment's figures (a realistic LLM failure)
        other = rows[(i + 37) % len(rows)]
        bad_payload = pipeline.payload_for(other, trained)
        mixed = {"sentences": [dict(s) for s in det["sentences"]], "backend": "corrupted"}
        for s in mixed["sentences"][:3]:
            s["text"] = s["text"].replace(str(int(r["inc_12m"])), str(int(other["inc_12m"]) + 1), 1)
        corrupted.append(explain.verify(mixed, payload))
        sim_out = explain.simulated_llm_explain(payload, error_rate=0.5, seed=i)
        sim_llm.append(explain.verify(sim_out, payload))

    def summarise(runs):
        return {
            "n": len(runs),
            "sentence_support_rate": round(float(np.mean([r["sentence_support_rate"] for r in runs])), 4),
            "claim_support_rate": round(float(np.mean([r["claim_support_rate"] for r in runs])), 4),
            "explanations_with_error": int(sum(1 for r in runs if r["n_unsupported"] > 0)),
        }

    clean_s = summarise(clean)
    corrupt_s = summarise(corrupted)
    sim_s = summarise(sim_llm)
    out["explanations"] = {
        "deterministic": clean_s,
        "corrupted_injected": corrupt_s,
        "simulated_llm_error_rate_0.5": sim_s,
        "verifier_detection_rate": round(corrupt_s["explanations_with_error"] / max(corrupt_s["n"], 1), 4),
        "verifier_false_alarm_rate": round(clean_s["explanations_with_error"] / max(clean_s["n"], 1), 4),
        "simulated_llm_detection_rate": round(sim_s["explanations_with_error"] / max(sim_s["n"], 1), 4),
        "sentences_per_explanation": round(float(np.mean([r["n_sentences"] for r in clean])), 2),
        "words_per_explanation": round(float(np.mean([r["words"] for r in clean])), 1),
        "numbers_per_explanation": round(float(np.mean([
            len(explain._parse_numbers(" ".join(s["text"] for s in explain.deterministic_explain(
                pipeline.payload_for(r, trained))["sentences"]))) for r in rows[:40]])), 1),
    }
    return world, res, out


def main(asset_id="roads"):
    from roadguard import asset_types
    asset = asset_types.get(asset_id)
    REPORTS.mkdir(exist_ok=True)
    runs = []
    primary = None
    for seed in SEEDS:
        world, res, out = evaluate_world(seed, asset_type=asset)
        runs.append(out)
        if primary is None:
            primary = (world, res, out)
        print(f"seed {seed}: " + " ".join(
            f"{k}@25={out['models'][k]['precision']['@25']:.2f}" for k in MODELS))

    # aggregate
    agg = {}
    for key in MODELS + ["oracle"]:
        agg[key] = {}
        for metric in ("precision", "capture"):
            for k in KS:
                vals = [r["models"][key][metric][f"@{k}"] for r in runs]
                agg[key][f"{metric}@{k}"] = {"mean": round(float(np.mean(vals)), 4),
                                             "sd": round(float(np.std(vals)), 4)}
        for metric in ("ndcg@25", "spearman", "serious_capture@25"):
            vals = [r["models"][key][metric] for r in runs]
            agg[key][metric] = {"mean": round(float(np.mean(vals)), 4),
                                "sd": round(float(np.std(vals)), 4)}

    plan_agg = {}
    for scen, _, _ in SCENARIOS:
        plan_agg[scen] = {}
        for name in ("ranked", "greedy", "milp", "oracle"):
            plan_agg[scen][name] = {}
            for metric in ("true_benefit", "risk_reduction_pct", "regret_vs_oracle",
                           "n_orders", "budget_used", "crew_days_used"):
                vals = [r["plan"]["scenarios"][scen]["planners"][name][metric] for r in runs]
                plan_agg[scen][name][metric] = {"mean": round(float(np.mean(vals)), 4),
                                                "sd": round(float(np.std(vals)), 4)}

    results = {"seeds": SEEDS, "runs": runs, "aggregate": agg, "plan_aggregate": plan_agg}
    (REPORTS / "eval_results.json").write_text(json.dumps(results, indent=1))

    # persist the primary world + trained models for the app
    world, res, out = primary
    DATA.joinpath("world.json").write_text(json.dumps(world))
    json.dump(res["trained"]["poisson"], open(DATA / "model_poisson.json", "w"), indent=1)
    json.dump(res["trained"]["ranknet"], open(DATA / "model_ranknet.json", "w"), indent=1)
    json.dump(res["trained"]["meta"], open(DATA / "model_meta.json", "w"), indent=1)
    pipeline.save_trained(res["trained"])

    write_markdown(results, primary)
    print("wrote reports/eval_results.json and reports/eval_report.md")


def write_markdown(results, primary):
    agg, plan_agg = results["aggregate"], results["plan_aggregate"]
    world, res, out = primary
    L = []
    L.append("# RoadGuard AI - evaluation report\n")
    L.append("All figures below are produced by `scripts/run_eval.py` over "
             f"{len(results['seeds'])} independent simulation seeds "
             f"({', '.join(str(s) for s in results['seeds'])}). "
             "Risk signals, incidents, costs and crews are **simulated**; road geometry is real "
             "OpenStreetMap data.\n")
    L.append("## Data\n")
    d = out["data"]
    L.append(f"- Segments monitored: **{d['segments']}** across {d['corridors']} corridors "
             f"({d['total_km']:.0f} km of national motorway and trunk road)")
    L.append(f"- Historical incidents (36 months): **{d['incidents_history']}**")
    L.append(f"- Historical SAP maintenance orders: **{d['orders_history']}**")
    L.append(f"- Held-out future window (6 months, never seen by any model): "
             f"{d['future_expected']} expected incidents, {d['future_realized']} realised\n")
    L.append("## Ranking quality against hidden ground truth\n")
    L.append("| Model | precision@10 | precision@25 | precision@50 | capture@25 | NDCG@25 | Spearman |")
    L.append("|---|---|---|---|---|---|---|")
    for key in ["manager", "deck", "ltr", "outcome", "outcome_count", "oracle"]:
        a = agg[key]
        L.append(f"| {MODEL_NAMES[key]} | "
                 f"{a['precision@10']['mean']:.2f} | {a['precision@25']['mean']:.2f} | "
                 f"{a['precision@50']['mean']:.2f} | {a['capture@25']['mean']:.2f} | "
                 f"{a['ndcg@25']['mean']:.2f} | {a['spearman']['mean']:.2f} |")
    L.append("")
    L.append("*precision@k = share of the model's top-k that also sits in the true top-k by "
             "expected incidents. capture@25 = share of all realised future incidents that fall "
             "inside the model's top 25 segments.*\n")
    L.append("## Constrained plan quality\n")
    L.append(f"Network expected incidents over the planning horizon: "
             f"{out['plan']['network_expected_incidents_6m']}. Three resource scenarios are "
             f"evaluated; every plan is scored with the **hidden ground truth**, so the planner's "
             f"own estimate is never used as the yardstick.\n")
    L.append("*`ranked` = fix the highest-scoring segments in order (a score but no planner); "
             "`greedy` = best expected effect per EGP; `milp` = exact constrained optimum under the "
             "model; `oracle` = optimum under the hidden truth.*\n")
    for scen, _, _ in SCENARIOS:
        s_ = out["plan"]["scenarios"][scen]
        L.append(f"**{scen}** - budget EGP {s_['budget_egp']:,}, {s_['crew_days']} crew-days\n")
        L.append("| Planner | Orders | Budget used | Crew-days | Incidents avoided (true) | Risk reduction | Regret vs oracle |")
        L.append("|---|---|---|---|---|---|---|")
        for key in ["ranked", "greedy", "milp", "oracle"]:
            a = plan_agg[scen][key]
            L.append(f"| {key} | {a['n_orders']['mean']:.0f} | EGP {a['budget_used']['mean']:,.0f} | "
                     f"{a['crew_days_used']['mean']:.0f} | {a['true_benefit']['mean']:.1f} | "
                     f"{a['risk_reduction_pct']['mean']:.2f}% | {a['regret_vs_oracle']['mean']*100:.1f}% |")
        L.append("")
    L.append("## Explanation grounding\n")
    e = out["explanations"]
    L.append(f"- Deterministic explainer: {e['sentences_per_explanation']:.1f} sentences and "
             f"{e['numbers_per_explanation']:.1f} numbers per explanation "
             f"({e['words_per_explanation']:.0f} words), "
             f"**{e['deterministic']['claim_support_rate']*100:.1f}%** of numeric claims traceable to "
             f"the score payload, {e['deterministic']['explanations_with_error']} unsupported claims "
             f"in {e['deterministic']['n']} explanations.")
    L.append(f"- Injected-hallucination set: {e['verifier_detection_rate']*100:.0f}% of corrupted "
             f"explanations caught, {e['verifier_false_alarm_rate']*100:.0f}% false alarms on clean ones.")
    L.append(f"- Simulated LLM at 50% error rate: {e['simulated_llm_detection_rate']*100:.0f}% of "
             f"explanations flagged before display.\n")
    L.append("## Per-seed detail\n")
    L.append("| Seed | manager p@25 | deck p@25 | LTR p@25 | outcome p@25 | MILP regret (medium) |")
    L.append("|---|---|---|---|---|---|")
    for r in results["runs"]:
        L.append(f"| {r['seed']} | {r['models']['manager']['precision']['@25']:.2f} | "
                 f"{r['models']['deck']['precision']['@25']:.2f} | "
                 f"{r['models']['ltr']['precision']['@25']:.2f} | "
                 f"{r['models']['outcome']['precision']['@25']:.2f} | "
                 f"{r['plan']['scenarios']['medium']['planners']['milp']['regret_vs_oracle']*100:.1f}% |")
    L.append("")
    L.append("## What this does and does not show\n")
    L.append("- It shows the pipeline can recover the latent risk structure well enough to beat a "
             "hand-tuned score and current practice on unseen incidents.")
    L.append("- It does not show real-world safety benefit: the incident generator is synthetic, so "
             "the numbers validate the method, not the roads.")
    (REPORTS / "eval_report.md").write_text("\n".join(L))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--asset", default="roads", help="asset type id (see roadguard/asset_types.py)")
    args = ap.parse_args()
    main(args.asset)
