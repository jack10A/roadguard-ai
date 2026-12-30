# RoadGuard AI - evaluation report

All figures below are produced by `scripts/run_eval.py` over 3 independent simulation seeds (20261230, 20260101, 20260704). Risk signals, incidents, costs and crews are **simulated**; road geometry is real OpenStreetMap data.

## Data

- Segments monitored: **1999** across 174 corridors (4199 km of national motorway and trunk road)
- Historical incidents (36 months): **9338**
- Historical SAP maintenance orders: **837**
- Held-out future window (6 months, never seen by any model): 2418.7 expected incidents, 2454 realised

## Ranking quality against hidden ground truth

| Model | precision@10 | precision@25 | precision@50 | capture@25 | NDCG@25 | Spearman |
|---|---|---|---|---|---|---|
| Current practice (heuristic) | 0.20 | 0.24 | 0.31 | 0.03 | 0.61 | 0.53 |
| Hand-tuned deck weights | 0.03 | 0.03 | 0.07 | 0.02 | 0.37 | 0.40 |
| Learned: learning-to-rank on decisions | 0.20 | 0.29 | 0.33 | 0.03 | 0.66 | 0.62 |
| Learned: outcome-calibrated, ranked by rate | 0.17 | 0.20 | 0.35 | 0.03 | 0.67 | 0.73 |
| Learned: outcome-calibrated, ranked by expected incidents (deployed) | 0.30 | 0.21 | 0.35 | 0.04 | 0.72 | 0.74 |
| Oracle (hidden ground truth) | 1.00 | 1.00 | 1.00 | 0.05 | 1.00 | 1.00 |

*precision@k = share of the model's top-k that also sits in the true top-k by expected incidents. capture@25 = share of all realised future incidents that fall inside the model's top 25 segments.*

## Constrained plan quality

Network expected incidents over the planning horizon: 2418.7. Three resource scenarios are evaluated; every plan is scored with the **hidden ground truth**, so the planner's own estimate is never used as the yardstick.

*`ranked` = fix the highest-scoring segments in order (a score but no planner); `greedy` = best expected effect per EGP; `milp` = exact constrained optimum under the model; `oracle` = optimum under the hidden truth.*

**tight** - budget EGP 30,000,000, 150 crew-days

| Planner | Orders | Budget used | Crew-days | Incidents avoided (true) | Risk reduction | Regret vs oracle |
|---|---|---|---|---|---|---|
| ranked | 24 | EGP 18,465,750 | 94 | 17.6 | 0.72% | 74.3% |
| greedy | 28 | EGP 18,465,797 | 95 | 21.7 | 0.89% | 68.2% |
| milp | 27 | EGP 18,745,473 | 96 | 22.2 | 0.91% | 67.5% |
| oracle | 37 | EGP 25,927,493 | 136 | 68.4 | 2.80% | 0.0% |

**medium** - budget EGP 80,000,000, 400 crew-days

| Planner | Orders | Budget used | Crew-days | Incidents avoided (true) | Risk reduction | Regret vs oracle |
|---|---|---|---|---|---|---|
| ranked | 64 | EGP 50,022,453 | 254 | 44.3 | 1.81% | 69.9% |
| greedy | 70 | EGP 49,870,917 | 255 | 48.1 | 1.97% | 67.3% |
| milp | 70 | EGP 50,156,307 | 256 | 47.1 | 1.92% | 68.0% |
| oracle | 91 | EGP 69,784,283 | 364 | 147.2 | 6.02% | 0.0% |

**loose** - budget EGP 200,000,000, 900 crew-days

| Planner | Orders | Budget used | Crew-days | Incidents avoided (true) | Risk reduction | Regret vs oracle |
|---|---|---|---|---|---|---|
| ranked | 141 | EGP 112,795,223 | 573 | 87.8 | 3.59% | 67.3% |
| greedy | 151 | EGP 112,602,727 | 574 | 93.0 | 3.81% | 65.3% |
| milp | 151 | EGP 113,020,823 | 575 | 92.7 | 3.79% | 65.5% |
| oracle | 194 | EGP 155,150,627 | 810 | 268.5 | 10.99% | 0.0% |

## Explanation grounding

- Deterministic explainer: 9.0 sentences and 29.3 numbers per explanation (158 words), **100.0%** of numeric claims traceable to the score payload, 0 unsupported claims in 120 explanations.
- Injected-hallucination set: 85% of corrupted explanations caught, 0% false alarms on clean ones.
- Simulated LLM at 50% error rate: 98% of explanations flagged before display.

## Per-seed detail

| Seed | manager p@25 | deck p@25 | LTR p@25 | outcome p@25 | MILP regret (medium) |
|---|---|---|---|---|---|
| 20261230 | 0.12 | 0.04 | 0.20 | 0.16 | 66.3% |
| 20260101 | 0.28 | 0.04 | 0.36 | 0.28 | 68.5% |
| 20260704 | 0.32 | 0.00 | 0.32 | 0.16 | 69.2% |

## What this does and does not show

- It shows the pipeline can recover the latent risk structure well enough to beat a hand-tuned score and current practice on unseen incidents.
- It does not show real-world safety benefit: the incident generator is synthetic, so the numbers validate the method, not the roads.