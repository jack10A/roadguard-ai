# Attribution and third-party licences

The source code is MIT-licensed (see `LICENSE`). This repository also carries data derived
from other people's work; that data is **not** covered by the MIT licence. Each source is listed
here with its licence, and the files that carry it.

| Source | Licence | Used for | Files |
|---|---|---|---|
| OpenStreetMap contributors | ODbL 1.0 | road and rail geometry, names, classes, landuse, drains, water, crossings, stations | `data/network*.json`, `data/osm_rail_*.json`, `data/rail_network.json`, `data/osm_places_egypt.json`, `data/flood_assets.json` (in part), `data/rail_crossings_classified.json` |
| Transport for Cairo, 2024 traffic count survey | ODbL 1.0 / CC BY 4.0 | real AADT and vehicle composition on 105 segments | `data/tfc_aadt_2024.json`, `data/tfc_traffic_counts_2024.csv` |
| geoBoundaries (ADM1 Egypt) | CC BY 4.0 | governorate boundaries for the CAPMAS check | `data/egy_adm1.geojson`, `data/egy_adm0.geojson` |
| Copernicus DEM GLO-30 | © DLR e.V. 2010-2014 and © Airbus DS 2014-2018, provided under COPERNICUS by the EU and ESA | elevation, slope and the depression measure in the flood register | derived values only in `data/flood_assets.json`; the DEM tiles themselves are not redistributed |
| WorldPop 2020, 1 km | CC BY 4.0 | population per cell in the flood register | derived values in `data/flood_assets.json` |
| NASA POWER | NASA open data, no restriction | daily precipitation for the flood label conditioning | not redistributed; fetched by script |
| CAPMAS, Annual Bulletin of Car and Train Accidents 2025 (ref 71-21121-2025) | no explicit open licence | governorate deaths, population and the ten named black-spot corridors, cited | figures typed into `scripts/capmas_check.py`; the bulletin itself is not redistributed |
| iRAP Egypt Technical Report 2014 (World Bank / GARBLT, AUS17950) | World Bank publication, public disclosure authorised | five cost-per-FSI figures quoted in the plan | `scripts/build_plan.py`, `reports/plan_and_readiness.md`; the report itself is not redistributed |
| News reports on road and flood incidents | quoted by URL and title only | the incident records | `data/rail_incidents_expanded.json`, `data/flood_incidents.json` |

## What is not redistributed, and why

- **The CAPMAS bulletin PDF** is cited, not shipped. Its licence does not clearly permit
  redistribution of the tables, so the figures are typed in with a citation instead.
- **The iRAP report PDF** is cited, not shipped, for the same reason.
- **Copernicus DEM tiles** are not shipped: they are 50 MB each and downloadable from a public
  endpoint. `data/flood_assets.json` carries only derived values.
- **Mapillary imagery** is CC BY-SA 4.0 and is not shipped: the repository carries derived
  classifications, not frames.
- **NASA POWER rainfall** is fetched by script, not committed.

## If you reuse the data files

Anything derived from OpenStreetMap is ODbL 1.0: if you distribute a derived database, it must
carry the same licence and attribution. The Transport for Cairo files carry the same obligation.
