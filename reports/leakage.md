# Leakage check on the headline correlation

The comparable-projects scan flagged a British open road-safety project whose 0.86
correlation turned out to be feature leakage and fell to 0.36 when fixed. Our deployed
model reports Spearman 0.86 (and 0.88 in one earlier run). This is the check.

## Where the number comes from

`scripts/run_eval.py` -> `reports/eval_results.json`: Spearman 0.86 and NDCG@25 0.86 for
`outcome_count`, the deployed ranking. `reports/technical_report.md` line 137 quotes 0.88
for the same model against the deck's 0.08. Re-running the script reproduces 0.86.

## Is anything derived from the target?

- **Time split.** History runs 2024-01 to 2026-12; the scored window is 2027-01 to
  2027-06. Disjoint. No feature reads a future month.
- **Target-derived features.** None. Every feature comes from the history panel
  (`inc_12m`, `inc_24m`, pavement, lighting, traffic, geometry).
- **Split boundary.** The evaluation is temporal on the same segments, which is the correct
  design for a forecast; there is no segment on both sides of a random split.
- **Preprocessing.** Class medians for missing pavement and lighting are computed from the
  history snapshots, before the future window, not over the full panel.

## The two experiments that settle it

| Configuration | p@10 | p@25 | NDCG@25 | Spearman | Seeds |
|---|---|---|---|---|---|
| Deployed | 0.367 | 0.480 | 0.864 | 0.861 | 3 |
| **Static attributes only** (every incident-derived feature removed) | 0.367 | 0.480 | 0.864 | 0.861 | 3 |
| **History permuted** (12-month counts shuffled across segments each month) | 0.367 | 0.520 | 0.871 | 0.849 | 3 |

Removing incident history entirely changes nothing. Shuffling it changes nothing. So the
score does not travel through the incident counts at all: it comes from the static
attributes - traffic, pavement condition, speed, junction density, geometry.

## Verdict

**No leakage.** Nothing in the model reads the window it is scored against, and the score
survives destroying the history channel.

**But the number measures something narrower than it looks.** The simulated incidents are
generated from a function of those same static attributes, so a model using them recovers
the generator's own ranking. 0.86 is close to the ceiling that recovery allows, and it is a
statement about the simulation, not about Egyptian roads. The only external evidence in the
project is the CAPMAS check: 4.9x enrichment of top-ranked segments on named black-spot
corridors, and a governorate correlation of 0.57.

The honest label for the headline, everywhere it appears: **precision@25 0.480 against
simulated ground truth**, with the CAPMAS enrichment beside it as the real-world check.

## The 0.20 "current practice" baseline

`roadguard/models.py:manager_policy_score` - a hand-written rule: 0.45 x PCI deficit +
0.30 x overdue backlog + 0.25 x (12-month incidents / 8). It is scored on the same folds and
the same held-out window as every learned model. It is **our own heuristic, not a published
benchmark**, and the About page and deck should say "a hand-written current-practice rule",
not "current practice" as though it were measured from an institution's records.
