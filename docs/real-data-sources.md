# Real road data for Egypt: what exists, what it can replace

Research note, 30 Dec 2026. Nothing in the code has been changed yet.

Legend: **DL** = I downloaded it from this environment and checked the contents.
**URL only** = found and cited, not downloaded.

## 1. Street-level imagery

### Mapillary - usable, and there is a lot of it
- **Licence:** images are CC BY-SA 4.0 (Mapillary Terms of Use s.3(b); Mapillary help "CC-BY-SA license for open data"). Commercial use for training and product development is explicitly permitted (Terms s.12). Attribution to the creator listed in each image's JSON is required.
- **API:** `graph.mapillary.com` and `tiles.mapillary.com` both require a free client token; unauthenticated calls return 403. Token from mapillary.com/dashboard/developers (needs a free account).
- **Bulk access without an account - verified:** HuggingFace dataset `masterofaudio2077/egyptian-streets` mirrors **every Mapillary image inside Egypt**, 2048 px JPEG, **39.6 GB in 465 tar files**, each image with a JSON of lon/lat, capture time, compass angle, creator, sequence and camera. Public, not gated, downloadable over plain HTTPS. (Kaggle mirror `yassienwasfy/egyptian-streets-dashcam`, 39.32 GB, tagged Apache-2.0.)
- **Coverage I measured** by summing tiles that intersect each corridor's bounding box (bbox totals overlap, so they are upper bounds):

| Corridor bbox | Tiles | Size |
|---|---|---|
| Cairo ring road (31.10-31.40 E, 29.95-30.15 N) | 10 | ~17 GB |
| Cairo-Alexandria desert road (30.45-31.20 E, 30.05-31.20 N) | 45 | ~6.3 GB |
| Cairo-Ain Sokhna (31.30-32.70 E, 29.70-30.10 N) | 14 | ~14.5 GB |
| Cairo-Aswan desert road (30.70-32.20 E, 24.10-30.05 N) | 69 | ~19.3 GB |
| Alexandria (29.80-30.05 E, 31.10-31.30 N) | 10 | ~4.7 GB |
| Egypt, whole country | 216 | 39.6 GB |

- **DL, opened:** tile `391_375` (274 MB, Cairo) holds **1,299 images** around lon 31.306 / lat 30.030 (Nasr City / ring road), captured 2020-2021. Sample frames in `docs/cairo_mapillary_samples.jpg`: multi-lane road under a flyover, palm-lined boulevard with lamp columns, open highway. Pavement, lighting and geometry are all visible - exactly what the CV module needs.
- **What it replaces:** the procedurally generated images in `roadguard/vision.py`, and with them the "synthetic images" caveat on the CV evaluation. Per-image GPS lets predictions join to OSM segments.
- **Limits:** frames are dashcam-quality, taken in daylight, and coverage is uneven (some tiles are 0.2 MB, others 680 MB). Not an inspection survey: no fixed camera geometry, no reference surface, so a classifier trained on it cannot output a calibrated PCI without ground-truth labels.

### KartaView / OpenStreetCam - effectively no coverage
- **DL:** API `api.kartaview.org/2.0/photo/` works (Berlin, Amman, Casablanca all return photos), but **0 photos within 500 m of eight Egyptian test points** (Cairo centre, ring road, Cairo-Alex desert road, Zagazig, Sohag, Hurghada, Alexandria, Aswan). Not usable for Egypt.

### Google Street View
- Partial coverage in Egypt but proprietary: not usable in an open project.

## 2. Crash statistics

### CAPMAS annual bulletin of vehicles and trains accidents 2024 - the best real crash source
- **DL:** PDF, 15.5 MB, English and Arabic, `metadata.capmas.gov.eg/en/index.php/catalog/749/download/2205`.
- **Contents:** 2024 national totals (76,362 injuries, +7.5%; 5,260 deaths, -10.3%; 4.9 deaths per 100,000), then **governorate tables** (Cairo 766 deaths, Suez 6; Dakahlia 15,563 injuries), by month, road user, vehicle type and age group.
- **Table 26 is the valuable one:** "Most dangerous points on the roads" - a **named black-spot list with kilometre markers**, e.g. Cairo-Suez desert road (behind Mubarak camp, in front of the Rehab cemetery, km 23-24), Cairo-Alexandria agricultural road (km 114, 118, 123, 129, named villages), Cairo-Aswan eastern desert road (Senour tunnel, Mallawi entrance, Beni Hassan, km 25, Abu Saleh tunnel).
- **Granularity:** national and governorate, plus ~50-100 named points. Nothing at 2 km segment level.
- **Licence:** no explicit open licence on the bulletin. It is published for decision-makers and researchers; treat as attributable public statistics and confirm reuse terms with CAPMAS before redistributing the tables.
- **What it replaces:** the simulated incident counts, *partially* - as validation targets for the black-spot list, and as the source for governorate-level calibration. It cannot be attributed to arbitrary segments.

### WHO Global status report on road safety 2023, Egypt profile
- URL only: `who.int/publications/m/item/road-safety-egy-2023-country-profile` (PDF 222 KB; the IRIS copy refused my download with 403, the data are in the search index).
- **Contents:** reported 7,101 deaths (2021), WHO estimate 10,263 (95% CI 9,121-11,405), 9.4 per 100,000, 125,312 paved km, plus law and policy indicators.
- **Licence:** CC BY-NC-SA 3.0 IGO.
- **Granularity:** national only. Cannot be attributed to a segment; useful only to sanity-check the scale of the simulated incident rate.

### Egyptian open-data portal
- `data.gov.eg` did not respond from here (connection failed). No usable Egyptian government open-data API found for roads.

### Transport for Cairo open data
- **DL:** `data.transportforcairo.com/data/` - 14 Greater Cairo datasets, licences **ODbL 1.0** and **CC BY 4.0**.
- **Contents:** GTFS for metro and road transport, public-transport flows, and a **2024 traffic count survey: 145 directional road segments at 60 survey locations, matched to OSM ways** (`traffic_survey_locations.gpkg.zip`), with counts and vehicle occupancy in companion tables.
- **What it replaces:** the simulated AADT for those 145 Cairo segments. Real traffic counts, OSM-matched, openly licensed.

## 3. Road condition

### GARBLT pavement condition data - exists, not published
- GARBLT's Central Administration for Road Maintenance collects **biannual pavement condition data** and computes **PCI per ASTM D6433** in **2.0 km sections**, from 19 distress types defined in the Egyptian Code (ECP-104-2008), collected by walking survey.
- Documented in the peer-reviewed work that uses it: Markov-chain deterioration models for the Alexandria-Cairo agricultural road (220 km, 133 sections, PCI 2006/2008/2010) and Alexandria-Matrouh (300 km, PCI 2008/2010/2012); an MDPI *Sustainability* 2024 study on 80.3 km in Fayoum.
- **Access:** by request to GARBLT. No open dataset, no published bulk figures. This is the only real PCI source at a useful granularity, and it is the one to ask for.

### iRAP Egypt technical report (World Bank, Dec 2014) - real star ratings and traffic
- **DL:** PDF, 8 MB, `documents1.worldbank.org/curated/en/950391468279543027/...iRAP-Egypt-Technical-Report...pdf`, report AUS17950.
- **Contents:** 2,139 km of GARBLT roads surveyed (**3,273 carriageway km**), 13 sections coded to iRAP specification, with **published star ratings per road user**, AADT per section (Road 21 F02 35,830), operating speeds and a Safer Roads Investment Plan. Vehicle-occupant distribution: 5 stars 0%, 4 stars 6%, 3 stars 40%, 2 stars 36%, 1 star 18%. Cairo-Alexandria (Road 21): 64% of the section is 1-star for vehicle occupants. Aswan-Abu Simbel (261 km): 79% 3-star.
- **Licence:** World Bank publication, public disclosure authorised; the underlying ViDA data is not open. Citable as a benchmark.
- **What it replaces:** it is a **validation benchmark for the star rating** (my current network rates 34.3% at 3 stars or better against their 46% - same ballpark, slightly harsher), and a source of real section-level AADT and speeds for corridors already in the model.

## 4. Labelled road-damage image datasets

### RDD2022 (CRDDC'2022)
- **DL:** Figshare `figshare.com/articles/dataset/.../21431547`, public, **13.26 GB**, one zip.
- **Contents:** 47,420 images from Japan, India, Czech Republic, Norway, USA and China, 55,000+ annotated instances of four damage types (D00 longitudinal crack, D10 transverse crack, D20 alligator crack, D40 pothole), Pascal VOC XML annotations.
- **Licence: inconsistent across sources** - the Figshare page says CC BY 4.0, the CRDDC'2022 paper says CC BY-SA 4.0, the GitHub repo says MIT. Confirm before redistribution.
- **Transfer to Egypt:** none of the six countries is in Africa or the Middle East, the cameras are vehicle-mounted at fixed geometry, and the labels are damage *instances*, not a PCI class. Expect a domain gap in lighting, road marking style and damage morphology. Useful as a pre-training or comparison set, not as an Egyptian ground truth.

### Other options
- No open Egyptian pavement-condition image dataset was found.

## Recommendation: the two to integrate first

**1. Mapillary Egypt imagery (HuggingFace mirror).** It is the only source that fixes the weakest link in the project - a CV module evaluated on images I generated myself. It is verified downloadable, licence-clean with attribution, per-image GPS joins to the OSM segments, and it covers both roads he asked about (ring road ~17 GB, desert road corridor ~6.3 GB). The honest caveat to keep: dashcam frames are not an inspection survey, so the output stays a condition *class*, not a calibrated PCI, until GARBLT-style ground truth exists.

**2. iRAP Egypt 2014 section data.** It turns the star rating from "my own index" into something comparable to a published assessment on the same corridors, and gives real AADT and speeds for Cairo-Alexandria, Cairo-Suez, Cairo-Ain Sokhna and Aswan-Abu Simbel. Low effort, high credibility, no licence friction beyond citation.

**Third, when the licence question is settled:** CAPMAS Table 26 black spots. It is the only real, geolocatable crash-risk signal for Egypt, and it would let the ranking be scored against something the Ministry itself publishes - but the reuse terms need confirming first, and geocoding Arabic place names plus kilometre markers is real work.
