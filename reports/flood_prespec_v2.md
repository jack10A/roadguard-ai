# Pre-registered test v2: rain-conditioned flood labels

Committed **before** the run. This supersedes nothing: the v1 test in `reports/flood_test.md`
stays on the record exactly as it was run, and this is a separate test of an improved record.

## What changed, and what did not

**Changed - the labels only.**

1. **Rain conditioning.** NASA POWER daily precipitation (`PRECTOTCORR`, free, no key) for
   Alexandria (31.20 N, 29.92 E) and Cairo (30.04 N, 31.24 E), 2014-01-01 to 2026-12-30. An
   incident counts only if there was **measurable rain in its city on the event day or the day
   before** (≥ 1.0 mm), because a street flood reported on a dry day is a labelling error or a
   non-rain cause.
2. **Storm-day-first searching.** The heavy-rain days in the record were searched directly, since
   those are exactly the days a flood would be reported. That added four events the flood-phrase
   searches had missed (Alexandria 2017-01-09, Cairo 2016-11-30, Alexandria 2021-03-24, Cairo
   2024-01-31) - a recall gap in v1, found and fixed.

**Did not change - the score.** Same five register fields, same signs, same within-city
z-scores, same missing-value rule as v1. This is a label-quality fix, not a scoring change. The
elevation resolution is unchanged at Copernicus GLO-30: no openly downloadable 10 m DEM exists for
Egypt (the `copernicus-dem-10m` S3 endpoint refuses anonymous access; GLO-10 requires a Copernicus
Data Space account and licence acceptance).

## The record under test

50 events, 2014-2026, 33 Alexandria and 17 Cairo; 41 resolve to register streets; 37 events are
wet; **31 wet street-resolved events give the positive set: 215 street units** (2.8% of 7,574).
Dry events (13) and district/city-only events stay in the record but contribute no positives.

## Endpoints, null, thresholds

Identical to v1, so the two tests are comparable:

- **Primary: precision@25** against a 10,000-draw label permutation null; success requires
  p < 0.05 (one-sided, above the 95th percentile).
- **AUC** with a 2,000-resample bootstrap interval; success also requires its lower bound > 0.5.
- Secondary: precision@50 and @100, mean percentile rank of positives, per-city results.

**Success requires both.** Falsified if either fails.

## The asymmetry clause, restated

**A positive result is evidence for the ranking. A negative result is not evidence against it** -
at 31 wet street-resolved events, label noise and absence of signal cannot be told apart. Known
label bias, stated in advance: positives cluster where photographers go, and the year distribution
tracks storms and the search index (2026 supplies 11 of 50 events).

**If this is still flat, that is the published answer**, and no further variant will be tried
without new data.

Script: `scripts/flood_test.py` with `WET_ONLY=1`. Output: `reports/flood_test_v2.json`, `reports/flood_test_v2.md`.
