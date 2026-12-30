# OSINT sweep: what real Egyptian road data is actually obtainable

Queried through their APIs where one exists, so the answers are the repositories'
own: Zenodo, Harvard Dataverse, Figshare, HuggingFace, HDX (OCHA), Kaggle, plus
web search in English and Arabic. Everything below was checked for whether it
downloads from here.

## Hits

| # | Source | What it contains | Granularity | Licence | Downloads here? | Field it would replace |
|---|---|---|---|---|---|---|
| 1 | HeiGIT / HDX "Egypt: Planet Road Surface, Width, and Passability" (2020 and 2024 imagery) | AI-derived paved/unpaved class, road-width class, surface change, passability index, on OSM arterial roads | 37,098 line features keyed by `osm_id` | **Non-commercial only**, contains derivatives of PlanetScope imagery, redistribution subject to Planet Labs terms | Yes, 43 MB GeoJSON / 21 MB GeoPackage | Surface (54% real today) and width (not in the model at all) |
| 2 | HeiGIT / HDX "Egypt: Road Surface Data" (Mapillary-derived) | Paved/unpaved where OSM is missing, plus OSM/DL combined classes | Line features, whole country | ODbL | Yes, 955 MB GeoPackage | Surface, but their own stats say it adds 0.4% of the network |
| 3 | HuggingFace `Hanno100/RoadDamageDetection-Egypt` | Egyptian road-damage images in YOLOv8 layout: 3,566 images (2,852 train / 357 val / 357 test) with 2 annotation classes, phone and dashcam frames | Image dataset, 204 MB zip | Apache-2.0 | Yes | Pavement condition via CV (the module's weakest link) |
| 4 | HuggingFace `electricsheepafrica/africa-egypt-capmas-survey-of-roads-and-bridges` | CAPMAS road-and-bridge indicators: national network length by authority, 2014-2022 (e.g. 163,070 km in 2014, 152,853 km in 2022) | 429 rows, national and by filter | "other" | Yes, 14 KB parquet | Context only; no segment-level values |
| 5 | EGY_PDD, Port Said University (2025) | 14,612 annotated images, 11 distress classes, plus 4,323 3D scenes with point clouds for PCI | Image + point cloud | Research licence, **access on request** (signed agreement + form) | **No** | Pavement condition, properly |
| 6 | Cairo Roadway Safety OBB dataset (AUC, 2021) | 4,732 images at 2560x1440 over 473 km of Greater Cairo roads, oriented boxes for roadway features | Image dataset | Licence agreement signed and emailed to the author | **No** | Roadway features, not condition |
| 7 | Kaggle "Egypt Road Traffic Accidents Statistics (2010-2024)" | Crash statistics by year and governorate | Tabular | Kaggle dataset licence | Needs a Kaggle account/token; not from here | Crash signal, governorate level only |
| 8 | Kaggle "egyptian-streets-dashcam" | Egyptian dashcam imagery | Image dataset | Kaggle licence | Needs a Kaggle account/token | Imagery for CV |
| 9 | CAPMAS accident bulletin 2025 | Deaths, injuries, governorate totals, black-spot road list | Governorate and road | Attribution, no open licence | Already used, cited not redistributed | Crash signal |

Nothing usable turned up in Harvard Dataverse, Figshare or Zenodo for Egyptian
road condition or counts; the pavement datasets on Zenodo are not Egyptian.

## Satellite proxies

Night-time radiance (VIIRS/DNB) and Sentinel-2 have published methods for
estimating traffic flow, and there is Egyptian literature applying Google
imagery to traffic counts. None of it is a dataset: it would be a modelling
project with its own validation problem, and it estimates flow, not condition.
Not worth it while a real count survey exists for 107 of our segments.

## The one that matters

The Planet-derived HDX layer joins to **1,806 of our 1,999 segments (90.3%,
3,785 km) by `osm_id`**, against 1,087 today from OSM tags. It is the single
biggest coverage gain available from open data, and it needs no request.

Measured effect, though, is negative: replacing the simulated pavement
observation with a PCI prior derived from its paved/unpaved class drops
precision@25 from 0.480 to 0.413 across three seeds. Same story as the OSM
surface test - "paved" is not a condition measurement, and the simulated
inspection is a better observation than a two-class satellite label.

Licence check, done after the first pass: HDX lists it as "Other - non-commercial
use only, contains derivatives of PlanetScope imagery, redistribution subject to
Planet Labs PBC licensing terms". So it can be used for personal, non-commercial
research, but the derived layer must not be committed to a public repository or
shipped in the app. Any use would have to be a local fetch step that the user
runs themselves, with the layer kept out of git - which is why it is documented
here rather than integrated.

So I would use it for what it is good at: surface and width coverage on 90% of
the network, shown honestly in the provenance panel, not as a pavement estimate -
subject to that licence limit.
The dataset that would actually move the model, and the only one in this table
that is permissively licensed for redistribution, is #3, the Apache-2.0 Egyptian
road-damage images, because the camera path is the only open route to condition
data at segment level.

## What needs a request (not open)

EGY_PDD (#5) is the best dataset in the sweep and it is not open: access needs a
signed licence agreement and a request form to Port Said University. The Cairo
roadway dataset (#6) also needs a signed agreement emailed to its author. Both
are institutional requests, so I have not touched them.
