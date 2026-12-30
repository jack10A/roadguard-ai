# Flood register test: result

Pre-specified in `reports/flood_prespec.md`, committed as `5e39034` before this was run.
Script `scripts/flood_test.py`, machine output `reports/flood_test.json`.

## Verdict: the test did not show the score working

| Endpoint | Observed | Null median | Null 95th pct | p | Result |
|---|---|---|---|---|---|
| **precision@25 (primary)** | **0.000** | 0.040 | 0.080 | 1.000 | **fails** |
| precision@50 | 0.040 | 0.020 | 0.080 | 0.453 | fails |
| precision@100 | 0.070 | 0.030 | 0.060 | 0.031 | passes, but see below |
| AUC (Mann-Whitney) | **0.501** | 0.5 | - | - | 95% CI 0.463-0.537 |
| Mean percentile rank of positives | 0.5005 | 0.5 | - | - | indistinguishable from chance |
| Spearman, score vs number of events a unit is matched to | -0.017 | 0 | - | - | none |

7,574 units, 235 positive units (3.1%), 46 events of which 37 are street-resolved. 10,000
label permutations, 2,000 bootstrap resamples.

Both success conditions failed: the primary endpoint sits at zero, below the null's median, and
the AUC interval spans 0.5 from 0.463 to 0.537. The score is not separating reported flood
streets from the rest of the register.

The k = 100 endpoint reaching p = 0.031 is not evidence to the contrary and is reported only
because it was pre-specified: with three correlated endpoints, one marginal p-value below 0.05 is
what chance produces, and the AUC - which uses every unit and every label - is flat. A single
endpoint passing while the overall statistic is null is the pattern of noise, not of signal.

Per city, both flat: Cairo precision@25 0.04 against a null 95th percentile of 0.08, AUC 0.503;
Alexandria 0.04 against 0.08, AUC 0.499.

## What this means, with the asymmetry clause applied

As stated in the pre-registration, before the result was known: **a positive result would have
been evidence for the ranking; this negative result is not evidence against the physical proxies.**
The labels are news reports matched by street name. They are noisy, they cluster where
photographers go, and at 46 events a flat AUC is what one expects even if the proxies were
partly right.

What the result does establish:

- **The register's five-field score, as pre-specified, does not rank these labels.** No claim of
  predictive skill for street flooding will be made anywhere in this project.
- **The label quality is the binding constraint**, not the absence of a plausible mechanism: 20%
  of units sit more than 2 m below their surroundings, which is a real flood trap, and it is in
  the score. The score does not find the reported streets anyway.

## What is not done next, and what is

Not done: no re-weighting of the score, no dropping of a field, no switching to a fitted model
after seeing this. The pre-registration rules that out, and re-weighting five fields on 235 noisy
labels would fit the noise.

What would actually change the answer, in order:

1. **Better labels** - a flood observation record rather than news: municipal drainage call-outs,
   traffic-authority road closures, or social-media geotagged reports with coordinates. None is
   openly available for Egypt today; this is the real blocker.
2. **Rainfall** - without storm intensity and duration, the labels mix "this street floods" with
   "a storm happened here", which no register of street attributes can separate.
3. **Street-scale elevation** - a 30 m DEM cannot resolve kerb-level ponding, so the field doing
   most of the work in the score is the least reliable one at the scale the hazard occurs.

**The register stands as the deliverable.** It is a documented, open-data description of 7,574
street units in the two cities where street flooding is a recurring documented problem, with
every field labelled by source, licence and coverage. The honest statement about it is: this is
what the open data can describe, and this is the test that failed to show it predicts where
flooding is reported.
