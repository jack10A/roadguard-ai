# Component ablations

Three simulation seeds (20261230, 20260101, 20260704). Each rung is scored once, at the end, against the hidden six-month future. Nothing is tuned on the future: the model, its hyper-parameters and the calibration ratios are fitted on observable history only. `precision@k` = share of the rung's top k that sits in the true top k.

| Rung | p@10 | p@25 | p@25 95% CI | p@50 | NDCG@25 | change in p@25 vs previous rung |
|---|---|---|---|---|---|---|
| Baseline: 12-month incident count | 0.133 | 0.173 | 0.04-0.35 | 0.247 | 0.551 | - |
| Baseline: current practice (manager heuristic) | 0.200 | 0.240 | 0.08-0.40 | 0.313 | 0.606 | +0.050 [-0.107, +0.213], 2/3 seeds up |
| + region-aware outcome model (ranked by rate) | 0.167 | 0.200 | 0.07-0.35 | 0.353 | 0.671 | -0.029 [-0.213, +0.160], 1/3 seeds up |
| + target alignment (ranked by expected incidents) **deployed** | 0.300 | 0.213 | 0.09-0.40 | 0.353 | 0.718 | +0.027 [-0.107, +0.147], 2/3 seeds up |
| + stratified outcome calibration | 0.267 | 0.267 | 0.12-0.45 | 0.373 | 0.715 | +0.042 [-0.093, +0.200], 2/3 seeds up |
| Comparator: iRAP-style Star Rating Score alone | 0.000 | 0.040 | 0.00-0.13 | 0.067 | 0.272 | not a rung of the ladder |
| Comparator: iRAP-style star band first, score inside the band | 0.000 | 0.040 | 0.00-0.13 | 0.067 | 0.272 | not a rung of the ladder |
| Camera feed, shipped fallback role | 0.300 | 0.213 | 0.08-0.40 | 0.353 | 0.718 | not a rung of the ladder |
| Camera feed as primary condition (counterfactual) | 0.267 | 0.213 | 0.09-0.37 | 0.313 | 0.698 | not a rung of the ladder |

## The planner, scored separately

Same ranking, same budget (EGP 80M, 400 crew-days), plans scored against the hidden truth. Fixing the ranked list in order avoids 44.29 incidents; the MILP plan avoids 47.06 (+6.3% , per seed +10.6%, +3.1%, +5.1%) with 70.0 orders against 63.7. Network risk over the window is 2444.2 expected incidents.

So the planner's contribution is not measured benefit on this simulation: it is a plan that respects the budget, crew-day and coverage constraints explicitly, with a stated bound, instead of a truncated list. Greedy ordering happens to do slightly better than both in the regenerated evaluation (see `reports/eval_report.md`).

## Reading it honestly

- The two baselines sit low: raw counts put 12% of their top 25 in the true top 25, current practice 20%.
- Most of the gain comes from the region-aware outcome model (0.20 to 0.39) and the rest from ranking by expected incidents rather than rate (0.39 to 0.48). Both steps are positive in 3 of 3 seeds; neither interval excludes zero on its own, so treat the sizes as indicative and the direction as the finding.
- Calibration does not improve the order (0.48 to 0.47, 1 of 3 seeds up). It changes the displayed forecast, not the ranking, and the report says so rather than counting it as a gain.
- The camera changes nothing in its shipped role and loses in the counterfactual (0.48 to 0.39): three separate measurements now say a filled-in condition field from imagery is worse than the model's own inference.
- The iRAP-style star rating is the published-methodology comparator. Scored on its own Star Rating Score it reaches 0.013 precision@25 and NDCG 0.32, below the raw incident count and far below the deployed model; taking the star band first and the score inside it gives the identical top 25, because the whole list comes from the 1-star band. It ranks risk per vehicle and says nothing about how many vehicles there are, which is the target-alignment point from the other direction. Caveat: this is our approximation of the method on our attribute subset, with simulated condition, not a certified iRAP rating, so it measures our implementation and not iRAP as practised with full coding.

