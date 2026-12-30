# Real imagery: coverage, labelling and honest accuracy

Everything here is measured on real Mapillary photographs, not renders. The synthetic
benchmark is kept in `reports/vision_report.md` for comparison only.

## What the imagery is

- Source: Mapillary street-level imagery inside Egypt, mirrored on HuggingFace as
  `masterofaudio2077/egyptian-streets` (39.6 GB, 216 tiles of 0.08 degrees, one tar per
  tile holding `<image_id>.jpg` + `<image_id>.json` with GPS, capture time, compass angle,
  sequence and creator).
- Licence: Mapillary contributor imagery, CC BY-SA 4.0. The contributor for every frame
  used is named in `data/mapillary/sample.json`; credit them if the images are reused.
- Frames are placed by their recorded GPS point and joined to a segment when that point is
  within 25 m of the segment polyline.

## Coverage (this is the limit on everything below)

- 311 of 1,999 segments (15.6%, 629 of 4,199 km) fall inside a mirrored tile at all.
  Red Sea, Sinai and everything east of longitude 31.44 has no coverage in the mirror.
- Recency: 216 tiles scanned, 1,973 frames sampled. 2.9% were captured in 2023 or later;
  31 tiles contain any post-2022 frame. The newest capture in the sample is 30 May 2026.
  The bulk is 2017-2022 with a 2021 peak, and the freshest pockets are the north Delta
  coast (May 2026), the Sohag desert road (28 Dec 2025) and the Cairo-Alexandria corridor
  (Jun-Jul 2025).
- Twelve tiles were downloaded for this work (Cairo ring road, Cairo-Alexandria desert road,
  Alexandria, Alexandria-Matrouh coast, and eight more around Cairo and the Delta). 576 frames
  were extracted from them and labelled; the first four tiles alone hold 3,509 frames with GPS.

## How the labels were made

576 frames were labelled in two blocks, by eye from 16-up contact sheets at 480x360 per
frame, one labeller, one written rule:

- **Block A240** - the original 240 frames, drawn evenly across four tiles and their capture
  months (2017-2022).
- **Block B336** - 336 more frames from eight further tiles (383_377, 386_373, 388_373,
  392_375, 392_376, 392_378, 373_389, 346_389, 372_388), 2015-2025, chosen to widen the
  capture years, the time of day and the surface conditions seen.

The rule (recorded verbatim in `reports/real_frame_labels_full.json`):

- **Pavement** - GOOD: intact surface, crisp markings, no visible cracking, potholes or
  patching. FAIR: patching, edge break-up, sand or debris on the carriageway, worn markings.
  POOR: rutting, alligator cracking, potholes or missing surface over a visible stretch.
  SKIP: the road surface is not visible enough to judge (dashboard fills the frame, toll
  booth, heavy glare, camera inside the vehicle).
- **Lighting** - LIT: street-lighting columns along the carriageway. UNLIT: none. SKIP: cannot tell.

| Block | Frames | GOOD | FAIR | POOR | SKIP | FAIR share of judgeable |
|---|---|---|---|---|---|---|
| A240 | 240 | 165 | 33 | **0** | 42 | 16.7% |
| B336 | 336 | 186 | 106 | **0** | 44 | 36.3% |
| **Total** | **576** | **351** | **139** | **0** | **86** | **28.4%** |

Two findings are in those counts. The 86 skips are one frame in seven: a dashcam frame often
has no usable view of the road. And POOR is empty in both blocks - see below.

## The POOR class: zero out of 490

Not one frame in 490 judgeable ones shows rutting, alligator cracking, potholes or missing
surface over a visible stretch. That is a property of the imagery, not of the rule: the
mirror is a commuter's dashcam on maintained roads - ring road, desert highway, and city
arterials in Alexandria and Cairo - and its worst surfaces are patched, edge-broken or
sand-covered, which the rule classes as FAIR. Eight of the most worn-looking urban frames
were re-opened at full resolution to check whether the contact sheets were hiding potholes;
they show intact asphalt.

So the classifier is binary because the data is binary, and a three-class GOOD/FAIR/POOR
model cannot be validated on this source. If a POOR class matters to the product it needs a
different source - municipal condition surveys, or imagery of unpaved and failed rural roads -
and more Mapillary labels of this kind will not produce it.

## Accuracy on real frames

Models retrained on the labels (logistic regression on the same image features as the
synthetic module). The split is grouped by Mapillary **sequence**, so near-duplicate
consecutive frames from one drive never sit on both sides, and the numbers below are pooled
out-of-fold results from 3 repeats of 5-fold CV - not one lucky split.

| Task | Training frames | Accuracy | Balanced accuracy | Majority baseline | Per-class recall |
|---|---|---|---|---|---|
| Pavement GOOD vs DEGRADED | 240 (block A) | 76.9% ± 17.5 | 0.661 ± 0.193 | 71.6% | GOOD 0.88, DEGRADED 0.45 |
| Pavement GOOD vs DEGRADED | **576** | **77.4% ± 9.4** | **0.689 ± 0.087** | 71.6% | GOOD 0.88, DEGRADED 0.50 |
| Lighting LIT vs UNLIT | 240 (block A) | 63.3% ± 21.7 | 0.621 ± 0.173 | 73.9% | LIT 0.70, UNLIT 0.54 |
| Lighting LIT vs UNLIT | **576** | **78.0% ± 8.9** | **0.677 ± 0.081** | 73.9% | LIT 0.90, UNLIT 0.45 |
| Synthetic models, 240 held-out frames (pavement) | - | 47.8% | 0.62 | - | GOOD 0.29, DEGRADED 0.95 |
| Synthetic models, 240 held-out frames (lighting) | - | 33.3% | 0.34 | - | LIT 0.30, UNLIT 0.39 |

Read this honestly:

- The synthetic models **do not transfer**. On real frames they call almost everything
  DEGRADED and UNLIT; their 63.9% / 98.9% synthetic scores were measuring whether they
  recovered what the renderer drew.
- The pavement model sits 6 points above the majority baseline on accuracy, and its balanced
  accuracy of 0.69 against a 0.50 baseline shows a real signal. It is much better at
  confirming good pavement than at finding the damaged third: DEGRADED recall is 0.50.
- An earlier version of this section quoted 75.4% / 0.69 for the 240-frame model from a
  single 69-frame test split. That split was small enough to be luck; the sequence-grouped CV
  above is the number to trust, and it lands in the same place for accuracy while being far
  more stable.
- Lighting improved the most with data (63.3% to 78.0%) because lamp columns are a large,
  consistent visual feature. The gain came from LIT recall (0.70 to 0.90); UNLIT recall fell
  from 0.54 to 0.45, so the model now leans toward calling a lit road lit.

## What the extra 336 labels bought

Measured inside the same CV: each fold's training set starts at block A240 and grows in
blocks of 84 added frames, scored on the same held-out folds every time. Chart:
`docs/learning_curve.png`.

| Added frames | Mean train frames | Pavement accuracy | Pavement balanced | DEGRADED recall | Lighting accuracy | Lighting balanced |
|---|---|---|---|---|---|---|
| 0 (block A only) | 158 | 73.9% | 0.652 | 0.446 | 55.7% | 0.605 |
| +84 | 232 | 76.1% | 0.668 | 0.460 | 72.2% | 0.668 |
| +168 | 305 | 76.5% | 0.675 | 0.479 | 76.9% | 0.688 |
| +252 (all available) | 377 | 76.7% | 0.689 | 0.503 | 77.4% | 0.673 |

What that says:

- Pavement gains **+3.1 points of balanced accuracy for 252 extra frames** (paired over the 15
  folds, standard error 1.9 points, so about 1.6 standard errors) and **+3.9 points of DEGRADED
  recall** (0.446 to 0.503, about 2 standard errors). The steps are monotone but none of them
  clears fold noise on its own, so the total is suggestive rather than established.
- The clearest pavement effect is not the mean at all, it is the spread: accuracy standard
  deviation across folds falls from 17.5 points to 9.4. More labels bought a steadier model
  more than a better one.
- Lighting is the opposite: the first block of 84 frames is worth +6.3 points of balanced
  accuracy (2.2 standard errors, so real), the next two add nothing beyond it (+8.3 and +7.7
  points over the block-A-only model, 2.5 and 2.1 standard errors). Its UNLIT recall falls as
  data grows (-14.7 points at the first block) - more frames made the model lean harder toward
  calling a road lit, which is where the accuracy gain came from.
- So the answer to "is more labelling still worth it": not much, on this imagery. The curve
  is flat within noise after the first ~100 added frames, and the binding constraint is the
  label distribution (no POOR at all) rather than the label count. Two things would pay more
  than another 300 labels: better features than these hand-built ones, and covering more of
  the network - see below.

## Coverage, which is the real limit

The 576 labelled frames sit on **20 of the 1,999 segments** (40.7 km, 1.0% of the network) -
about 29 frames per segment. So the labelled set alone would inform 1% of the network, and a
pavement signal covering 1% of segments cannot move a top-25 ranking.

That is why the next step was coverage rather than more labels: extracting frames for every
segment that has imagery. It is done - 227 segments, 470 km, 11.4% of the network - and the
next section reports what it bought (a 10x coverage gain, and no ranking improvement).

## Network coverage: how much of the road the camera actually sees

The 576 labelled frames were a sample. This is the full pass: every segment that has
Mapillary imagery, joined by GPS, classified with the real-frame models.

| Step | Segments | km | Share of network |
|---|---|---|---|
| Segment geometry falls inside a mirrored tile | 337 | 687 | 16.4% |
| A frame within 25 m of the carriageway (joined) | **227** | **470** | **11.4% / 11.2%** |
| Before this pass | 20 | 41 | 1.0% |

So a real pavement and lighting observation now exists for **227 segments instead of 20** -
about a tenth of the network, not the 15.6% the raw imagery coverage suggests, because the
mirror passes near many roads without capturing them. Per segment the observation is the
majority class over 2-7 frames spread across sequences and capture years (2015-2024, mostly
2021), with a confidence-weighted PCI and the capture window recorded, so a stale or
single-frame observation can be told apart from a well-covered one.

What it says about the roads: 196 GOOD, 31 DEGRADED (13.7%), 186 lit, 41 unlit.

### What it does to precision@25: nothing, and that is the honest result

| Ranking | precision@10 | precision@25 | precision@50 |
|---|---|---|---|
| Deployed ranking, no camera feed | 0.50 | 0.40 | 0.56 |
| Camera in its fallback role (the shipped rule) | 0.50 | 0.40 | 0.56 |
| Camera as the primary condition value on the 227 covered segments | 0.40 | 0.28 | 0.54 |

Two separate reasons, both worth stating plainly:

1. In the shipped design the camera only fills in where the inspection record is missing or
   older than 12 months. Of the 227 covered segments, only 9 qualify, and none of them is in
   the top 25 - so the ranking is bit-identical. The camera is not a ranking lever until the
   inspection record is missing, and in this world it almost never is.
2. If the camera is made the primary condition value on those segments, the ranking gets
   **worse** (precision@25 0.40 to 0.28). A dashcam class is a noisier estimate of pavement
   condition than the inspection it would replace - the same conclusion the field audit
   reached for OSM surface and the Planet layer, now measured on the full network rather than
   a 20-segment sample.

### What the pass cost

| Item | Measured |
|---|---|
| Tiles needed | 157 of the mirror's 216 (Cairo, Delta, Alexandria, the desert roads, the north coast) |
| Download | 35.7 GB of tar (the whole mirror is ~40 GB), about 7 minutes at 6 parallel streams |
| Disk while working | 35.7 GB of tar + 130 MB of extracted JPEGs (665 frames) |
| Indexing (metadata only) | 142,470 frames in about 20 s |
| Extraction | 665 JPEGs, 25.9 GB of tar read, 5.2 s |
| Classification | 665 frames, 18.6 s |
| Kept afterwards | 130 MB of frames; the tars are deleted (`--purge`), so a re-run re-downloads them |

The whole pass is 28 s of compute once the tiles are on disk; the download dominates, and the
storage is the real constraint - which is why the script purges the tars and keeps only the
extracted frames. Reproduce with `python3 scripts/mapillary_coverage.py --purge` after
fetching the tiles (the tile list and the URL pattern are in
`data/mapillary/mirror_tiles.json`).

## What this means for the product

The camera path is now backed by real Egyptian photographs and honest numbers, and the
numbers are modest. The score uses vision only where the inspection record is missing or
older than 12 months, and every segment page names the source of its pavement and lighting
values. Nothing here is a calibrated PCI: a dashcam frame gives a condition class from one
direction at one moment.

The limit to be plain about: the real-frame model is a research result, not a deployed field.
It is trained and validated on 576 real frames that sit on 20 segments, so it cannot inform
the ranking beyond those; the app's per-segment vision feed is still the synthetic-inspection
model, which is the better observation where no camera exists. Promoting the real model is a
coverage problem first and a modelling problem second.

## Reproduction

```
python3 scripts/build_real_frames.py         # stratified frame sample + contact sheets
python3 scripts/train_real_vision.py         # 240-frame model, reports/real_vision_train.json
python3 scripts/train_real_vision_full.py    # 576-frame model, grouped CV, learning curve,
                                             #   reports/real_vision_full.json
```

Both training scripts need `data/mapillary/frames/` populated, which is gitignored (the
mirror is 39.6 GB); `scripts/build_real_frames.py` and the tile index in
`roadguard/mapillary.py` are the documented way to rebuild it.

## CAPMAS 2025 as the external check

Source: CAPMAS Annual Bulletin of Car and Train Accidents 2025, ref 71-21121-2025,
issued 25 June 2026 (5,829 road deaths, 84,553 injuries, 5.4 deaths per 100k). Figures are
cited with attribution; nothing from the bulletin is redistributed here - the two tables
used (15 and 26) are typed into `scripts/capmas_check.py` and the script is the only copy.

**Black-spot corridors.** Table 26 names the roads with the most dangerous points. Six of
those roads could be matched unambiguously to our corridors: 259 segments, 510 km, 12.2% of
the network. Our deployed ranking is enriched on them:

| Cut | Share of our picks on CAPMAS black-spot roads | Share of the network | Lift |
|---|---|---|---|
| top 25 | 40.0% | 12.2% | 3.29x |
| top 50 | 34.0% | 12.2% | 2.80x |
| top 100 | 30.0% | 12.2% | 2.47x |

Mean priority score on black-spot segments is 61.1 against 50.0 network-wide. So the model,
trained only on simulated incidents and simulated maintenance history, independently puts
about three times the share of its top picks on the roads the national crash bulletin calls
the worst in the country.

**Governorate level.** Spearman correlation between our mean segment score per governorate
and CAPMAS 2025 deaths:

- per 100 km of our network in that governorate: **+0.58**
- per 100k population: **-0.18**

The second one is the honest caveat: our score ranks road segments by incident risk per
vehicle-km, so it tracks deaths per network length, not deaths per head of population.
Urban governorates (Cairo, Alexandria, Dakahlia) carry high deaths per capita on a small
share of our network, and a segment-level engineering ranking is not built to explain that.
