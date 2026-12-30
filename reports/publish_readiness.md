# Publish readiness

Prepared 30 December 2026. **Nothing has been pushed, no remote exists, nothing is deployed.**

## What the repository would contain

- **Code**: `roadguard/` (engine, models, planner, rail, flood register builders, SAP mock),
  `scripts/` (24 analysis and build scripts), `webapp/` (Flask app, EN and AR templates),
  `tests/` (50 tests, all passing).
- **Data**: 39.9 MB tracked, of which the largest are `data/flood_assets.json` (6.7 MB),
  `data/network_fine.json` (6.5 MB), `data/osm_rail_lines.json` (6.3 MB), `data/rail_network.json`
  (3.0 MB). Everything else is under 2.5 MB.
- **Reports**: 40+ markdown/JSON reports including every pre-registration, every failed test, the
  leakage audit, the ceiling method note, the provenance sheet and the data-readiness assessment.
- **Docs and screenshots**: `docs/` plus refreshed captures of the app (About EN/AR, readiness
  EN/AR, plan, overview, segment, audit, orders, compare).
- **Licence**: MIT for code (`LICENSE`), per-source licences and attribution for data
  (`ATTRIBUTION.md`).

## Size, and one decision it forces

| Measure | Value |
|---|---|
| Working tree, tracked files | **39.9 MB** |
| Git history (`.git`) | **614 MB** |
| Commits | 83 |

The history is fifteen times the working tree because early commits contain large generated files
that are now ignored: `data/world.json` at 30.9 MB and 8.1 MB in two revisions,
`data/osm_egypt.json` at 19.9 MB, plus repeated revisions of the network files.

**Recommendation: publish from a fresh repository with a single squashed commit, or strip the
history first.** No single file exceeds GitHub's 100 MB hard limit, so a push would succeed, but
614 MB of history for a 40 MB project is a needless download for anyone who clones it, and the
large blobs are generated files that a reader does not need. Either way the working tree that
gets published is the same; only the history differs.

## Secrets and personal data: none found

- No API keys, tokens, passwords or private keys in tracked files. The only matches for
  "password" are dummy credentials inside `tests/test_roadguard.py` (`user="u", password="p"`).
- No personal data: no name, phone number, email address or home location of the project owner in
  any tracked file. Git author identities in the history are generic
  (`Instinct Agent <agent@instinct.com>`, `RoadGuard <agent@instinct>`, `roadguard <dev@local>`).
- No environment files, no `.env`, no credential stores. `data/roadguard.db` and the SQLite
  journal are ignored.

## Third-party material, and what it needs before publication

| Item | Status | Action needed |
|---|---|---|
| OpenStreetMap-derived data (network, rail, crossings, places, flood assets) | ODbL 1.0, share-alike | `ATTRIBUTION.md` states it. Keep the attribution in the README as well |
| Transport for Cairo 2024 counts | ODbL 1.0 / CC BY 4.0 | attributed; same share-alike note |
| geoBoundaries ADM1 | CC BY 4.0 | attributed |
| Copernicus DEM GLO-30 (derived elevation values only) | attribution required | attributed in `ATTRIBUTION.md`; tiles not shipped |
| WorldPop 2020 | CC BY 4.0 | attributed |
| NASA POWER rainfall | open, no restriction | not shipped; fetched by script |
| **CAPMAS 2025 bulletin figures** | **no explicit open licence** | figures are typed into `scripts/capmas_check.py` with a citation, and the bulletin is not shipped. Publishing derived figures is a judgement call: the bulletin is published for decision-makers and researchers, but the terms are not explicit. Safest is to keep the citation prominent and offer to remove the typed tables on request |
| **iRAP Egypt 2014 cost-per-FSI figures** | World Bank publication, public disclosure authorised | five figures quoted with the table number; the report is not shipped. Fair quotation, but a reviewer may ask |
| News headlines and URLs in the incident records | factual reporting, short quotes | keep the URL beside every headline; no article text is reproduced |
| Mapillary imagery | CC BY-SA 4.0 | not shipped; only derived classifications, attributed |

## Things a reader will notice, and should

- The README leads with what failed: the CAPMAS corridor test's primary endpoint, both flood
  tests, the two-stage hybrid's inconclusive gain, and the fact that two of three asset types
  support no claim.
- Every headline number carries its sample size and interval, and the About page says which of
  its figures are simulated.
- `reports/` contains the pre-registrations next to the results they governed, in commit order.

## Clean-clone check

A fresh `git clone` was tested, not assumed:

- **Before the fix**: 8 of 19 test classes errored with `FileNotFoundError: data/world.json`,
  because the world is generated and deliberately gitignored. A public clone would have looked
  broken on the first command anyone runs.
- **After the fix**: `pipeline.load_world()` and the test suite build the world on demand
  (deterministic seeds, about 30 seconds), so **a clean clone now passes all 50 tests with no
  manual step**. Verified by cloning to a temporary directory and running the suite there.

The clone is 658 MB on disk, which is the history problem above rather than the working tree.

## What is still missing before a public push

1. A decision on public vs private (with the owner).
2. The history decision above: squash to one commit, or push 614 MB of history.
3. A repository description and topics, and a decision on whether the SAP mock is presented as
   part of the project or as a separate demo.
4. Nothing else: the tree is clean, tests pass, and no secret or personal file is present.
