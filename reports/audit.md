# Audit: every figure re-derived, after the chord bug

The infinite-line chord bug shipped in a crossing register that was relayed as fact. This
is the sweep for the same class of error, and for any figure that cannot be re-derived.

Method: re-ran the producing script or recomputed from the source data for every number
below. Nothing is confirmed by reading a stored output.

## Road side

| Claim | Where it appears | Re-derived | Status |
|---|---|---|---|
| 1,999 segments, 4,199 km | About, eval report, README | geometry summed chord by chord: 1,999 segments, 4,199.1 km; stored lengths agree to within 50 m on every segment | confirmed |
| 105 segments carry a real AADT (5.3%) | About | TfC table holds 128 OSM ways; exactly 105 segments match by `osm_way_id`; for all 105 the segment `aadt` equals the TfC value exactly | confirmed |
| precision@25 0.480, precision@10 0.367, NDCG 0.864, current practice 0.200 | README, About, eval report | re-ran `scripts/run_eval.py` over the three seeds: 0.480 / 0.367 / 0.86 / 0.20 | confirmed |
| CAPMAS black-spot lift 4.9x | About, README | `reports/capmas_check.json`: top-25 enrichment 4.94 | confirmed |

**Provenance note found during the audit (not an error, but a trap):** for the 105 joined
segments the real TfC value sits in `aadt`, and `aadt_obs` is a noisy observation of it
(about ±5%). A reader who assumes `aadt_obs` is the real column would find it matches the
TfC value on only 3 of 105 segments. The model reads `aadt_obs`, which is correct - it
should see the observation, not the truth - but the column names invite the wrong
conclusion and the About page should say which column carries the real number.

**Geometric shortcuts on the road side:** there is no chord-extension test anywhere in the
road pipeline. `side()`/cross-product intersection code exists only in the rail scripts.
Road segments are joined to TfC traffic by exact `osm_way_id`, and the Mapillary frames are
joined by a 25 m point-to-polyline radius, which is a documented proximity join and not a
substitute for a real join.

## Rail side

| Claim | Where it appears | Re-derived | Status |
|---|---|---|---|
| 4,128 segments, 6,494 km, 724 stations, 4,670 crossings | About rail card | OSM: 4,421 `level_crossing` + 249 `crossing` nodes = 4,670; 518 `station` + 206 `halt` = 724; segments and km from the network summary | confirmed |
| Crossing register: 2,335 crossings, top entry Ramses AADT 91,205 | reported to the user | **wrong**: derived against chord extensions; the top entry sat 49 km from its own rail segment | **corrected** - register withdrawn, rebuilt at 2,916 crossings |
| 43 of 60 accidents placed; 22 at a named crossing | reported to the user | placements at "exact" class were snapped to the defective crossing layer | **corrected** - against the rebuilt layer, 6 of 43 accidents sit within 100 m of a crossing, 30 within 1 km |
| Rail evaluation: p@25 0.587, regional rank correlations -0.49 / -0.60 / -0.14 / -0.26 | reports | re-ran the producing scripts; unchanged | confirmed |
| Severity weights: road 0.097, rail 0.229 deaths per event; 10.5-13.0M vs 17.6-45.6M EGP per death avoided | reports, /compare | recomputed from the same CAPMAS inputs | confirmed |

## The test that closes the crossing work

Of the 36 accident reports that name a level crossing, 23 can be located (station or
gazetteer name); 13 name a place that is in neither. Of the 23 locatable named crossings,
**8 have an OSM crossing within 500 m and 15 have none** - OSM contains a crossing at
about a third of the places where the reports say one exists.

That is the answer: OSM crossing coverage cannot support a crossing-level analysis in
Egypt. It is not a matter of classifying protection better or widening the road classes;
the crossings themselves are largely unmapped.
