# Pre-specified external test: CAPMAS 2025 black-spot corridors

**Written before the test was run** (git commit order is the record). Everything below -
the corridor set, the hit rule, the statistic, the null, the falsification criterion and the
reporting format - is fixed here so that the result cannot be chosen after the fact. If the
test fails, the failure is reported with the same prominence as a pass.

## What the external source is, exactly

CAPMAS, *Annual Bulletin of Car and Train Accidents 2025* (ref 71-21121-2025, issued
25 June 2026). Two tables are used:

1. Road deaths by governorate, 2025 (27 governorates), and mid-year population 2025.
2. A list of ten road corridors the bulletin names as the country's most dangerous. The list
   is **highway level**: it names a route ("Cairo-Suez desert road"), not a kilometre, not a
   point, not a crash count per route.

Nothing from the bulletin is redistributed. The figures are typed in from the published
tables and cited. This is an external *check*, not a validation dataset.

## The ten corridors, as matched

| Corridor | Match rule (Arabic name of the OSM way) |
|---|---|
| Cairo-Suez desert | contains القاهرة and السويس and الصحرا |
| Cairo-Ismailia-Port Said desert | contains القاهرة and الاسماعيليه and الصحرا |
| Cairo-Alexandria agricultural | contains القاهرة and الاسكندرية and الزراع |
| Cairo-Alexandria desert | contains القاهرة and الاسكندرية and الصحرا |
| Cairo-Ismailia agricultural | contains القاهرة and الاسماعيليه and الزراع |
| Cairo-Fayoum desert | contains القاهرة and الفيوم and الصحرا |
| Cairo ring road | contains الدائري |
| Tanta-Kafr El-Sheikh | contains طنطا and كفر الشيخ |
| Fayoum-Beni Suef agricultural | contains الفيوم and بنى سويف and الزراع |
| Asyut-Aswan agricultural | contains اسيوط and اسوان and الزراع |

Normalisation: alef/hamza forms collapsed to ا, ى to ي, ة to ه, tatweel removed.

**A hit** is a network segment whose OSM name satisfies one of these rules. This is a *name*
match, not a geometric one. A segment is on a corridor because its name says so.

## The statistic

For each k in {25, 50, 100}:

```
share_on_corridors(k) = (segments in the model's top k that are hits) / k
base_share            = (network length on corridors) / (total network length)
lift(k)               = share_on_corridors(k) / base_share
```

**Primary endpoint: k = 25**, because 25 is the list length the app displays. k = 50 and
k = 100 are secondary and reported beside it.

Length is used for the base share rather than segment count, because the corridors are long
routes and our segments are unequal in length; using counts would reward a match that lands
on many short segments.

## The null and the test

Null: corridor membership is unrelated to the model's ranking, so the top-k set is a random
k-subset of the network with respect to membership. Then the number of hits in the top k is
hypergeometric: N = network segments, K = hit segments, n = k.

- p-value: one-sided upper tail, P(X >= observed | null).
- 95% interval on the lift: 2,000 bootstrap resamples of the network's segments with
  replacement; in each resample the segments are re-ranked by their score and the lift
  recomputed. Reported as the 2.5th and 97.5th percentiles.

## What counts as success, and what falsifies the claim

- **Enrichment is claimed** only if the observed hit count at k = 25 exceeds the
  hypergeometric 95th percentile **and** the lift is at least 1.5.
- **The claim is falsified** if the observed count at k = 25 is at or below the hypergeometric
  95th percentile, or if the bootstrap interval on the lift contains 1.0.
- A lift above 1.5 that is not significantly above the null is reported as "suggestive, not
  established", and must not be quoted as a result.

## Secondary, pre-specified

- Governorate level: Spearman correlation between our mean segment risk in a governorate and
  (a) CAPMAS deaths per 100 km of our network in that governorate, (b) deaths per 100k
  population. 95% bootstrap interval over governorates (2,000 resamples). No threshold is
  attached to these; they are reported as correlations with their intervals.

## What this test can and cannot establish

**Can:** whether the model's top of the list lands on the routes the national statistical
agency names as most dangerous, more often than a random selection of the same size would,
and how much more often.

**Cannot:**

- It cannot establish point-level accuracy. The source names routes, not crash locations, so a
  segment at the safe end of a named corridor counts the same as one at its worst kilometre.
- It cannot separate our ranking from a shared confounder. Both our model and CAPMAS put
  traffic-heavy inter-urban routes at the top; agreement on those routes is expected from
  exposure alone and is not independent evidence of risk modelling.
- It cannot be treated as an independent sample. Ten corridors, 27 governorates, one year.
  Every interval below is conditional on that list being right and on the name matching being
  faithful.
- It says nothing about the segments that are not on a named corridor, which is most of the
  network.

The test is reported in `reports/capmas_test.md` and `reports/capmas_test.json`, produced by
`scripts/capmas_test.py`.
