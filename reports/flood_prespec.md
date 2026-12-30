# Pre-registered test: does the flood register's physical score rank reported flood streets?

Written and committed **before** the test was run. Everything below - the score, the labels, the
endpoints, the null, the thresholds and the interpretation of each outcome - is fixed here so the
result cannot be chosen after the fact.

## The asymmetry clause, first

**A positive result is evidence for the ranking. A negative result is not evidence against it.**
The labels are news reports matched by street name, not flood observations. At 46 events, label
noise and absence of signal cannot be told apart, so a failure means *this test could not show
the score works*, not *the score does not work*. This is stated now, in advance, so that neither
side can spin the outcome later.

**Known label bias, also stated in advance.** Positives cluster where photographers go:
commercial cores, tunnels, the Corniche, and the two big cities. The year distribution tracks
storms and the search index as much as flooding: 2026 supplies 11 of 46 events, 2016 and 2017
supply 2 each. Any result is conditional on that.

## The score (fixed, no fitting on the labels)

Five register fields, equal weights, signs fixed in advance from the physics of urban flooding:

```
z(v) = (v - mean) / sd, computed within city
score = + z(depression_m)            # lower-lying relative to its surroundings = worse
        - z(drain_distance_m)        # further from a mapped drain = worse
        + z(urban_landuse_share)     # more impervious = worse
        + z(log1p(population_1km))   # more people exposed = worse
        - z(slope_pct)               # flatter = worse
```

Z-scores are computed **within each city** before pooling, because drain coverage differs by a
factor of thirty between Alexandria (1,248 mapped drain ways) and Cairo (40) and a pooled z would
rank the two cities apart for a data-coverage reason rather than a physical one.

Missing values: a unit with no `drain_distance_m` gets the city's median for that field, so the
term contributes nothing rather than a spurious extreme. This is stated here because it is a
choice.

**Nothing is fitted.** No coefficient is estimated from the labels, so there is no train/test
split and no leakage path.

## The labels

Positive = a register unit matched to a street named in a **street-resolved** flood event
(37 of 46 events). District-only and city-only events are excluded from the positive set; they
are kept in the record for transparency but do not count.

## Endpoints

**Primary: precision@25** of the score ranking against the positive set. k = 25 because that is
the list length the product shows.

**Null: label permutation.** 10,000 permutations of the 235 positive labels across the 7,574
units. p = share of permutations whose precision@25 is at least the observed value. Under the
null, positives are exchangeable with respect to the score.

**Uncertainty:** AUC (Mann-Whitney) of the score against the labels, with a 2,000-resample
bootstrap over units for its 95% interval.

**Secondary, pre-specified:** precision@50 and @100; mean percentile rank of positives; the same
primary computed within each city separately; and the score's Spearman correlation with the
number of distinct events a unit is matched to.

## Success and falsification

**Success** requires both:

1. observed precision@25 above the 95th percentile of the permutation null (equivalently
   p < 0.05, one-sided), and
2. the AUC bootstrap interval's lower bound above 0.5.

**Falsified** if either fails.

## What each outcome will be reported as

- **Both conditions met:** "the register's physical proxies rank streets that news reports flood
  above chance, precision@25 X against a null median of Y, AUC Z [lo, hi]". The asymmetry clause
  still applies to what it means.
- **Primary met, AUC interval includes 0.5:** reported as suggestive only, not a result.
- **Primary not met:** "the test did not show the score working at this label quality; this is
  not evidence that the proxies are wrong". The register stands as the deliverable.

No further variant of the score will be tried after seeing this result. If the score fails, the
next step is more and better labels, not a different weighting.

Script: `scripts/flood_test.py`. Output: `reports/flood_test.json`, `reports/flood_test.md`.
