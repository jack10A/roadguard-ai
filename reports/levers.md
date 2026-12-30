# Three levers on road-side accuracy, measured separately

Protocol held fixed: same seeds (20261230, 20260101, 20260704), same target (the hidden
six-month future window), same k, same folds, hyperparameters fixed before scoring. Every
number below is comparable to the deployed baseline **precision@25 0.480, precision@10
0.367, NDCG 0.86, current practice 0.200**.

## Lever 1: finer segmentation (~500 m)

Network rebuilt by splitting each segment at 0.5 km by arc length: **8,286 segments,
4,199.1 km** (median 0.51 km), every attribute inherited, geometry interpolated. Same
simulation and the same evaluation.

| Seed | Deployed p@25 (500 m units) | Manager p@25 | Baseline p@25 (2 km units) |
|---|---|---|---|
| 20261230 | 0.24 | 0.24 | 0.52 |
| 20260101 | 0.28 | 0.12 | 0.40 |
| 20260704 | 0.48 | 0.08 | 0.52 |
| mean | **0.333** | 0.147 | **0.480** |

Finer units made it **worse in all three seeds**, by 0.15 on average. The reason is
structural: the model's features are segment attributes, and splitting a segment produces
children with identical attributes and a quarter of the length. The ranking gains no new
information, while each unit's outcome becomes noisier, so the top 25 of 8,286 units are
harder to match to the true top 25.

## Lever 2: more features

Not re-fitted end to end. A univariate screen against the target on one seed gives the
reason: lane count 0.10, speed -0.12, lit -0.19, AADT 0.38, and **junction density 0.43** -
the only candidate that carries signal beyond what the model already uses. A proper test
would add junction density to the panel and re-run; that is the one feature worth trying,
and it was not run in this pass.

## Lever 3: gradient boosting

The hand-rolled Poisson-loss booster on the identical panel and folds:

| Seed | Boosting p@25 | Deployed p@25 |
|---|---|---|
| 20261230 | 0.12 | 0.52 |
| 20260101 | 0.16 | 0.40 |
| 20260704 | 0.20 | 0.52 |
| mean | **0.160** | **0.480** |

Boosting loses badly, which matches the earlier finding in `reports/ablations.md`: depth-2
trees on binned features cannot beat a linear model whose structure matches how the risk is
generated.

## Combination

There is nothing to combine: both levers that were run moved the metric down, so the
deployed configuration stays as it is. Lever 2 remains the only untested one.

## Is any of this noise?

The target is not thin at segment level: **1,227 of 1,999 segments (61%)** carry at least
one realised incident in the held-out window, so each precision@25 figure rests on 25 slots
per seed, 75 across three seeds.

- Deployed across seeds: 0.52, 0.40, 0.52 - mean 0.480, SD 0.069.
- Fine units across seeds: 0.24, 0.28, 0.48 - mean 0.333, SD 0.126.

The drop of 0.147 is negative in all three seeds, but with three seeds the difference is
about 1.8 standard deviations and is **not** statistically decisive. What can be said is
that finer segmentation did not help in any seed, and the mechanism explains why it would
not. Boosting's drop of 0.32 is far outside that noise.

## Lever 2, run properly: junction density

The model already carries a junction term (`junction_norm`), so the question was whether a
geometric density - the count of other segments within a buffer - adds anything. Computed
for every segment, substituted into the same feature slot, same seeds, same folds.

| Seed | Deployed baseline p@25 | With geometric junction density |
|---|---|---|
| 20261230 | 0.52 | 0.52 |
| 20260101 | 0.40 | 0.40 |
| 20260704 | 0.52 | 0.52 |
| mean | 0.480 | **0.480** |

No movement at all, in any seed. The reason is visible in the data: at 150 m, the median
segment has zero other segments within the buffer, so the geometric density is mostly zero
and carries no more than the junction tag the model already uses.

## Lever 2b: fine units with a density that actually varies

The pairing that could have worked - 500 m units where the children differ - with the
buffer widened to 500 m so the density is non-zero for 65% of units (median 1, max 6):

| Seed | Fine units, density varying | Fine units, no density | 2 km baseline |
|---|---|---|---|
| 20261230 | 0.24 | 0.24 | 0.52 |
| 20260101 | 0.28 | 0.28 | 0.40 |
| 20260704 | 0.48 | 0.48 | 0.52 |
| mean | **0.333** | 0.333 | **0.480** |

Identical to the fine run without it. The children now differ, and it still does not help.

## Conclusion: the ceiling was tested and it held

Nothing beat the deployed configuration. Across three seeds and five configurations:

| Configuration | Mean p@25 | Seeds | Spread across seeds |
|---|---|---|---|
| Deployed (2 km, segment attributes) | **0.480** | 3 | 0.40-0.52 (SD 0.069) |
| 500 m units | 0.333 | 3 | 0.24-0.48 (SD 0.126) |
| 500 m + varying density | 0.333 | 3 | 0.24-0.48 (SD 0.126) |
| Geometric junction density at 2 km | 0.480 | 3 | 0.40-0.52 (SD 0.069) |
| Boosting | 0.160 | 3 | 0.12-0.20 (SD 0.040) |

The deployed model is left untouched. Every difference that looked like a gain was inside
the seed-to-seed spread; every difference that was real was a loss. Segment-attribute
models are at their ceiling on this target, and the write-up should say so rather than
chase another feature.
