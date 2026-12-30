"""Regenerate the report figure from the evaluation and ablation reports.

Left panel: precision@25 for every ranking variant, against the hidden future.
Right panel: incidents avoided under the medium budget, scored against the
hidden truth, for each planner. Both read the JSON reports, so the figure
cannot drift from the tables.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REP = ROOT / "reports"

LABELS = [
    ("manager", "Current practice"),
    ("deck", "Deck weights"),
    ("ltr", "Learned from decisions"),
    ("outcome", "Outcome model, by rate"),
    ("outcome_count", "Outcome model, expected incidents"),
]


def main():
    ev = json.loads((REP / "eval_results.json").read_text())
    runs = ev["runs"]

    def mean_prec(key):
        return float(np.mean([r["models"][key]["precision"]["@25"] for r in runs]))

    def ci(key):
        # segment-level spread across seeds, not a confidence interval
        vals = [r["models"][key]["precision"]["@25"] for r in runs]
        return min(vals), max(vals)

    fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.5), dpi=200)
    ax = axes[0]
    names = [lab for _, lab in LABELS]
    vals = [mean_prec(k) for k, _ in LABELS]
    lo = [mean_prec(k) - ci(k)[0] for k, _ in LABELS]
    hi = [ci(k)[1] - mean_prec(k) for k, _ in LABELS]
    colors = ["#9aa5b1"] * (len(LABELS) - 1) + ["#1f5fa8"]
    y = np.arange(len(names))
    ax.barh(y, vals, color=colors, height=0.62)
    ax.errorbar(vals, y, xerr=[lo, hi], fmt="none", ecolor="#333", elinewidth=0.9,
                capsize=3)
    ax.set_yticks(y, names, fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xlabel("precision@25 against the hidden future", fontsize=8.5)
    ax.set_xlim(0, 0.8)
    for i, v in enumerate(vals):
        ax.text(v + hi[i] + 0.02, i, f"{v:.2f}", va="center", fontsize=8)
    ax.set_title("Ranking quality (bars = mean of 3 seeds, whiskers = range)",
                 fontsize=9, loc="left")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=8)

    ax = axes[1]
    medium = [r["plan"]["scenarios"]["medium"]["planners"] for r in runs]
    keys = ["ranked", "greedy", "milp", "oracle"]
    labels = ["Ranked\nlist", "Greedy", "MILP", "Oracle"]
    vals = [float(np.mean([m[k]["true_benefit"] for m in medium])) for k in keys]
    err = [float(np.std([m[k]["true_benefit"] for m in medium])) for k in keys]
    colors = ["#9aa5b1", "#1f5fa8", "#1f5fa8", "#c0392b"]
    ax.bar(np.arange(4), vals, color=colors, width=0.6, yerr=err, ecolor="#333", capsize=3)
    ax.set_xticks(np.arange(4), labels, fontsize=8.5)
    ax.set_xlabel("MILP is exact under the model; oracle under the truth", fontsize=7.5)
    ax.set_ylabel("incidents avoided, medium budget", fontsize=8.5)
    for i, v in enumerate(vals):
        ax.text(i, v + err[i] + 5, f"{v:.1f}", ha="center", fontsize=8)
    ax.set_title("Planner quality, scored against the hidden truth", fontsize=9, loc="left")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=8)
    ax.set_ylim(0, max(vals) * 1.22)

    fig.tight_layout()
    out = REP / "fig_evaluation.png"
    fig.savefig(out)
    print("wrote", out)


if __name__ == "__main__":
    main()
