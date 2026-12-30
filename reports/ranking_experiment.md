# Ranking experiments: what moved the number and what did not

Three seeds (20261230, 20260101, 20260704). Every variant sees only the segment's own
history, its covariates and the calendar. Hyper-parameters are chosen on a time split of the
observed panel (last six observable months held out), never on the future window. The hidden
truth is used once, to score the output.

| Variant | precision@10 | precision@25 | precision@50 | NDCG@25 |
|---|---|---|---|---|
| Ranked by rate (previous behaviour) | 0.267 | 0.387 | 0.500 | 0.816 |
| **Ranked by expected incidents (deployed)** | **0.367** | **0.480** | **0.560** | **0.864** |
| + temporal features (recency, trend, year-on-year) | 0.067 | 0.187 | 0.227 | 0.636 |
| + per-segment random intercept (Gamma-Poisson) | 0.067 | 0.240 | 0.320 | 0.692 |

## Is the gain real?

Per seed, the paired difference in precision@25 between ranking by rate and ranking by
expected incidents: +0.147, +0.050, +0.135. It is positive in all three seeds, mean +0.111.

A paired segment-level bootstrap (400 resamples, same resample for both rankings) gives the
difference precision@25 by seed:

- seed 20261230: mean +0.147, 95% interval [+0.040, +0.280]
- seed 20260101: mean +0.050, 95% interval [-0.120, +0.240]
- seed 20260704: mean +0.135, 95% interval [+0.000, +0.320]

So the honest statement is: the direction is consistent, one of three intervals excludes zero
and two touch it, and at 1,999 segments with k=25 the size is not statistically separable from
sampling noise on a single seed. It is a defensible change on decision-theoretic grounds (the
decision is about expected incidents, not risk per vehicle) and it is kept for that reason,
not because the number is decisively better. The same table, with the component ladder and the
camera rows, is in `reports/ablations.md`.

## What did not work

- **Per-segment random intercept.** A Gamma-Poisson multiplier estimated from each segment's own
  monthly history correlates only 0.08 with the simulator's true latent effect at these counts;
  the snapshot features already carry the trailing 12- and 24-month counts, so what the multiplier
  sees is mostly Poisson noise. Precision@25 0.240 against 0.480.
- **Temporal features** (recency-weighted rate, trend, year-on-year ratio): 0.187. Same cause.
- **Gradient-boosted trees** (hand-rolled, depth 2, Poisson loss, `roadguard/boosting.py`):
  0.160, below the linear model on every metric (`scripts/experiment_boosting.py`).

## Real traffic counts

Transport for Cairo's 2024 Greater Cairo counts (open data, joinable by `osm_id`) give real AADT
on 105 of the 1,999 segments (251 km). They are in the shipped world, so the number above
already includes them. `scripts/experiment_aadt.py` shows what counts are worth: perfect AADT
on every segment leaves precision@25 at 0.480, while counts with 35% error drop it to 0.413.
The value of a count is avoiding a bad one, not gaining from a good one - exposure on those 105
segments is measured rather than invented.
