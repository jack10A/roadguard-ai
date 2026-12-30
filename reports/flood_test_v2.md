# Flood register test v2: result

Pre-registered in `reports/flood_prespec_v2.md`, committed as `21faf7c` before the run. Script
`scripts/flood_test.py` with `WET_ONLY=1`, output `reports/flood_test_v2.json`. The v1 test in
`reports/flood_test.md` stands unchanged.

## Verdict: still flat, and marginally worse

| Endpoint | v1 (all events) | v2 (rain-conditioned) | Null median | Null 95th pct | p (v2) |
|---|---|---|---|---|---|
| **precision@25 (primary)** | 0.000 | **0.000** | 0.040 | 0.080 | 1.000 |
| precision@50 | 0.040 | 0.040 | 0.020 | 0.080 | 0.413 |
| precision@100 | 0.070 | 0.060 | 0.030 | 0.060 | 0.061 |
| AUC | 0.501 [0.463-0.537] | **0.485 [0.446-0.523]** | 0.5 | - | - |
| Mean percentile rank of positives | 0.5005 | 0.4849 | 0.5 | - | - |

Positive set: 215 street units from 31 wet, street-resolved events (2.8% of 7,574). By city:
Cairo AUC 0.470, Alexandria AUC 0.496, both flat.

Both success conditions fail again. The AUC interval now sits mostly *below* 0.5, which is a
little worse than v1 and still indistinguishable from chance.

## What the improvements did and did not do

- **Rain conditioning worked as a filter**: 13 of 50 events were dropped for having no measurable
  rain on the event day or the day before, and the positive set fell from 235 to 215 units.
- **Storm-day-first searching found real recall gaps**: four events the flood-phrase searches had
  missed (Alexandria 2017-01-09, Cairo 2016-11-30, Alexandria 2021-03-24, Cairo 2024-01-31). The
  v1 record was incomplete, and that is now fixed.
- **Neither changed the answer.** The score is flat against the better labels too.

## Two things this result exposes

1. **NASA POWER misses some real storms.** Cairo 2024-11-04, which had wide news coverage of
   flooded streets and basements, shows 0.0 mm at the grid point. POWER is a reanalysis on a
   ~50 km grid; a convective cell over part of a city can fall between its cells. So the rain
   filter removes some true events along with the false ones, and a finer rainfall product would
   do better than this one.
2. **Elevation resolution cannot be improved with open data.** No anonymously downloadable 10 m
   DEM covers Egypt: the `copernicus-dem-10m` endpoint refuses anonymous access and GLO-10 needs
   a Copernicus Data Space account and licence acceptance. Copernicus GLO-30 is the best open
   option, so the field doing most of the work in the score stays at 30 m, which cannot resolve
   kerb-level ponding.

## The published answer

Two pre-registered tests, a doubled incident record, rain conditioning and a recall fix: **the
register's physical score does not rank streets that news reports flood above chance.** Under the
asymmetry clause written before both runs, that is not evidence the physical proxies are wrong -
it is evidence that these labels, at this count, cannot carry the claim.

No further variant will be tried without new data. What would change the answer: a flood
observation record (municipal drainage call-outs, traffic-authority closures, geotagged reports),
finer rainfall, and street-scale elevation. None is openly available for Egypt today.

**The register stands as the deliverable**, with its two failed tests beside it.
