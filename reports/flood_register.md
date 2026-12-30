# Street flooding: asset register and incident record

Third asset type, same engine. This note covers only what the asset **is** - the register and
the incident record. No model has been fitted, and none should be until the record is judged
good enough to test against.

## 1. The asset register

`data/flood_assets.json` - **7,574 street units of about 250 m**: 4,000 in Alexandria and 3,574
in Cairo. Built by `scripts/build_flood_register.py` from open data only.

Each unit carries the physical proxies that make a street flood-prone:

| Field | Source | Licence | Coverage | What it is |
|---|---|---|---|---|
| geometry, street name, class | OpenStreetMap (Overpass) | ODbL 1.0 | 100% | 24,410 named ways in Alexandria, 56,014 in Cairo |
| `elevation_m` | Copernicus DEM GLO-30 | Copernicus, attribution | 100% | 30 m DSM, sampled at the unit centroid |
| `slope_pct` | Copernicus DEM GLO-30 | Copernicus, attribution | 100% | rise over the unit's own length |
| `depression_m` | Copernicus DEM GLO-30 | Copernicus, attribution | 100% | mean elevation in a ~1 km window minus the unit's elevation; positive = sits below its surroundings |
| `drain_distance_m` | OSM `waterway=drain|ditch` | ODbL 1.0 | 82% | nearest mapped storm drain or ditch |
| `water_distance_m` | OSM `natural=water`, canal, stream, river | ODbL 1.0 | 99.9% | nearest open water |
| `urban_landuse_share` | OSM `landuse` | ODbL 1.0 | 100% | share of eight points on a 150 m ring inside urban landuse - an imperviousness proxy |
| `population_1km` | WorldPop 2020, 1 km | CC BY 4.0 | 100% | population of the cell containing the centroid |

Distribution over the 7,574 units: elevation median 19.8 m (p10 3.4, p90 39.7); slope median
3.5% (p10 0.8, p90 10.2); depression median -2.0 m, and **1,547 units (20%) sit more than 2 m
below their 1 km surroundings**; population median 24,500 per cell; urban landuse share median
0.25.

**The drainage field is asymmetric between the two cities, and it is a real finding, not a bug.**
Alexandria has 1,248 mapped `waterway=drain` ways and 5,279 drain vertices; Cairo has 40 ways
and 505 vertices. Only 461 of the 7,574 units (6.1%) are within 500 m of a mapped drain. In
Alexandria the drainage network is largely in OSM; in Cairo it is largely absent, so the field
means something different in each city and must not be compared across them without saying so.

## 2. The incident record

`data/flood_incidents.json` - **38 news-reported flood events, 2014-2026**, each with its source
URL, title, date, city and the places the report names. Built by
`scripts/build_flood_incidents.py`.

- By city: **26 Alexandria, 12 Cairo.**
- By year: 2014 (3), 2015 (3), 2016 (2), 2017 (2), 2018 (2), 2019 (2), 2020 (4), 2021 (2),
  2022 (3), 2023 (1), 2024 (4), 2025 (4), 2026 (6). Every year from 2014 to 2026 is represented.
- Article bodies fetched and scanned: **31 of 38.**
- **Precision: 30 events resolve to at least one register street, 1 to a district only, 7 to the
  city only.** District-only and city-only events are **not** counted as positives.
- **194 distinct street units are matched** - 113 in Alexandria, 82 in Cairo, 2.6% of the
  register.

How resolution works: the article body is normalised (alef/hamza forms, ta-marbuta, street
prefixes stripped) and scanned for register street names in that city. A "street" hit means the
report names a street with that name in that city, not that the flood was observed on that exact
250 m unit. **Common street names are not allowed to match on their own**: a name such as النصر,
الجمهورية, ناصر, المدينة or الكورنيش only counts if the same article also names a district or
landmark. A wrong label is worse than a missing one, so that rule costs recall and protects
precision.

## 3. What is real and what is a proxy

Real: street geometry and names, elevation, slope, landuse, water and drain geometry, population.
Derived from real data: depression, urban landuse share, distances.
Proxy, not measurement: imperviousness (landuse share stands in for it), drainage (mapped drains
are a fraction of the real network, and Cairo's is mostly unmapped), and the incident record
itself (news reports, not a flood observation network).

## 4. What the data cannot see

- **No official flood record exists in open data.** The incident record is news: it over-represents
  events with photographs, events in the two big cities, and recent years. The 2026 peak in the
  record is a search-index artefact as much as a weather one.
- **Street-name matching is a proxy.** Common names ("النصر", "الحرية") can match a street other
  than the flooded one. This inflates recall and deflates precision, and it is not corrected here.
- **A 30 m DEM cannot resolve street-scale ponding.** It gives the neighbourhood's shape, not the
  depth at a kerb. Micro-topography, kerb heights, gully positions and drain capacity are all
  below its resolution.
- **Rainfall is not in the register.** Without rainfall intensity and duration, a flood incident
  cannot be separated from the storm that caused it, so any model would be predicting exposure to
  storms as much as vulnerability of streets.
- **Drainage is unmapped in Cairo**, which is exactly where a drainage model would matter most.
- **Population is a 2020 snapshot at 1 km**, so daytime population movement (which is what floods
  a commercial street at 8 a.m.) is invisible.

## 5. Is it testable?

**Partly. It can carry a coarse test, and the test would be asymmetric.**

194 matched units out of 7,574 is a 2.6% positive rate, so chance precision@25 is 0.026 and the
record is now large enough that a strong ranking would separate from chance. Three things stop it
being a clean test:

- **The labels are news, not observations.** A null result could mean the model is wrong or that
  the labels are too noisy; the two cannot be told apart at this size. A positive result would be
  evidence, a negative one would not be evidence against the model. That asymmetry has to be
  stated in any pre-registration, so the result cannot be spun either way after the fact.
- **The positives cluster.** News photographers go where the flooding is visible and where the
  story is: commercial cores, tunnels, the Corniche. That is a real pattern in the hazard, but it
  is also a pattern in the coverage.
- **The year distribution is uneven** (2026 has 6 events, 2023 has 1), because it reflects storms
  and the search index as much as flooding. A temporal split would be lopsided.

What would make it cleaner, in order of value: more events per year (cheap, mechanical), rainfall
data to separate storm severity from street vulnerability (needs a real source), and a proper
flood observation record (does not exist openly for Egypt).

**Verdict: the record is as good as the sources honestly allow at this effort, and it is enough
to test a model with wide intervals and an asymmetric interpretation. The register stands as the
deliverable if the test is not run.**
