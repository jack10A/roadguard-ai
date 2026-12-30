# Provenance and blind spots

Every field the model reads, where it comes from, under what licence, and how much of the 1,999-segment network it actually covers. Coverage is counted from the per-segment provenance labels in the world data, not typed in.

## Per-field provenance

| Field | Source | Licence | Dated | Real coverage |
|---|---|---|---|---|
| `geometry` | OpenStreetMap (Overpass API) | ODbL 1.0 | 30 Dec 2026 | 100.0% |
| `name` | OpenStreetMap | ODbL 1.0 | 30 Dec 2026 | 100.0% |
| `highway_class` | OpenStreetMap | ODbL 1.0 | 30 Dec 2026 | 100.0% |
| `lanes` | OpenStreetMap | ODbL 1.0 | 30 Dec 2026 | 50.0% |
| `speed_kph` | OpenStreetMap | ODbL 1.0 | 30 Dec 2026 | 38.7% |
| `surface` | OpenStreetMap | ODbL 1.0 | 30 Dec 2026 | 54.4% |
| `lit` | OpenStreetMap | ODbL 1.0 | 30 Dec 2026 | 2.3% |
| `aadt` | Transport for Cairo 2024 traffic count survey | ODbL 1.0 / CC BY 4.0 | 2024 survey | 5.3% |
| `truck_share` | Transport for Cairo 2024 survey | ODbL 1.0 / CC BY 4.0 | 2024 survey | 5.3% |
| `pavement_condition` | simulated inspection | - | - | 0.0% |
| `incidents` | simulated | - | - | 0.0% |
| `costs` | simulated | - | - | 0.0% |
| `junction_density` | simulated | - | - | 0.0% |
| `fog_index` | simulated | - | - | 0.0% |

## Sources used outside the model

| Item | Source | Licence | Dated | Use |
|---|---|---|---|---|
| Governorate boundaries | geoBoundaries ADM1 (EGY) | CC BY 4.0 | 30 Dec 2026 | used for the governorate-level CAPMAS correlation |
| Black-spot corridors | CAPMAS Annual Bulletin of Car and Train Accidents 2025, ref 71-21121-2025 | no explicit open licence - cited, not redistributed | issued 25 Jun 2026 | ten named routes; used only as an external check, never as a model input |
| Street-level imagery (CV module) | Mapillary | CC BY-SA 4.0 | 2020-2021 captures | 227 segments (470 km, 11.4%) have a real pavement/lighting observation |
| Rail network | OpenStreetMap | ODbL 1.0 | 30 Dec 2026 | second asset type: 4,670 crossings, 724 stations, no predictive claim |

## What the CAPMAS list actually is

The bulletin's black-spot table is a list of named locations, and for many corridors it carries kilometre markers (for example a desert road with a village or a tunnel and a km range). It is not a crash-level dataset: there is no record per crash, no coordinates in machine-readable form, and no count of crashes per named point that can be joined to a 2 km segment.

**The test in `reports/capmas_test.md` matches whole corridors by name, not the kilometre markers.** That is coarser than the source allows. A km-level match is possible and is not done here; until it is, the external test understates what could be checked and should be read as a corridor-level check only.

## Blind spots

- **Pavement condition is the field the ranking leans on most, and it is entirely simulated.** No open PCI dataset exists for Egypt; GARBLT holds biannual PCI by 2 km section and does not publish it.
- **Crash records do not exist at segment level.** The evaluation's ground truth is generated. The only real crash evidence is the CAPMAS corridor check and the governorate correlation.
- **Traffic is real on 5.3% of segments** (Greater Cairo only). Outside Cairo the AADT is generated, and AADT is the exposure term.
- **Enforcement and driver behaviour are unmeasured everywhere.** This is the factor the generator applies and no dataset carries; it is why the model recovers 89% of the achievable ordering rather than 100%.
- **Street lighting is real on 2.3% of segments**; the rest is generated.
- **Junction density is generated** even though it could be derived from OSM nodes.
- **Rail** is a second asset type with open network data and news-located incidents; it carries no predictive claim.
