Model: Opus, effort high. Phase 5 is a first land + marine mountain pack: a new coastal mask for a US region, Canadian ground and waters, and the vegetation layer outside its CONUS sources.

# Handoff: Phase 5, salish-cascades (and Phase 4 leftovers)

## Project and goal
OFFLINE GIS NAV: offline topo and marine maps for the owner's iPhone. A Python pipeline on this Windows laptop
(`python -m gisnav build --region <id> --layers <groups>`) builds region packs (PMTiles plus a MapLibre style),
shown in the web viewer (src/gisnav/viewer, the only supported app, decision 0025).

Phase 5 goal: a new pack, salish-cascades: Puget Sound, the San Juans, Olympic, North Cascades and Rainier
(docs/phase3-options.md, row 3; box -124.8, 46.7, -120.6, 49.0). It is the first land + marine mountain pack.
Follow CLAUDE.md (both levels):
- research and options before building;
- a pilot before pass criteria;
- PROPOSED decisions only;
- commit at checkpoints; push only when the owner says so.

## Where to work
- Repository C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV. Phases 2, 3 and 4 and the 2026-12-01 owner changes
  (below) are on `main`. Create `phase5` from `main`:
  `git worktree add .claude/worktrees/phase5 -b phase5 main`. Work in a worktree, not the main checkout.
- Environment (Git Bash):
  - `. "/c/Users/Pierre/Desktop/Claude/OFFLINE GIS NAV/scripts/env.sh"`
  - `export PYTHONPATH="$(cygpath -w "<worktree>/src")"`. Quote the path: it has spaces, and an unquoted cygpath
    silently falls back to the main checkout's code.
  - cd into the worktree.
- data/ and packs/ are shared with the main checkout.
- Git identity before the first commit: `git config user.name "PETRAGARRIGA"` and
  `git config user.email "362543284+pr9r77kvmb-eng@users.noreply.github.com"`. Commits end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Tests: `python -m pytest -q -m "not slow"` (about 2 min) before each code commit; the full `python -m pytest -q`
  (about 10 min) before ending. After a viewer change run `python scripts/stamp_sw.py` (CI checks the stamp).
- Steps marked `exact` run only for the regions they list: neither a template recipe nor `rules.enable_groups`
  turns them on (marine.depth and marine.tides have tables for south-florida and bahamas only). For
  salish-cascades, add the region to waterroute.REGIONS / tides.REGIONS explicitly if it gets them.

## Owner changes of 2026-12-01 (done; affect Phase 5)
- Decisions 0028, 0029, 0030 ACCEPTED; vegetation defaults kept (canopy 10 %, two tones, #cfe8ae, brush dots).
- Viewer UI (0012 ruling): map buttons are Menu, Find and Route only; GPS, Rec, Centre, pack, view, detail,
  Storage and layers are in the Menu; Route opens one panel with Plan and Tracks tabs; no night mode; no page
  zoom from the menus; no + / - buttons (pinch, double-tap, mouse wheel).
- Pipeline: day style only (assemble.PALETTES); the marine overscale hatch is cut to water (chart land of the
  finest band); harmonic tide stations carry NOAA hourly predictions, interpolated with Catmull-Rom in the viewer
  (all 35 SF harmonic stations within 3.4 mm of NOAA's 6-minute values; 0027 ruling). A new marine pack gets both.
- Hosting (0031, PROPOSED): `python -m gisnav release-index --tag data-YYYY.MM --proxy <Worker URL>` writes
  packs.json; tools/pack-proxy/worker.js is the Cloudflare Worker; Storage > Get packs online installs a pack by
  byte ranges of the release volumes. Owner steps in docs/release-packs.md. Add salish-cascades to the next release.

## Phase 4 state (verified 2026-12-01)
Decision 0030 (ACCEPTED 2026-12-01). New pipeline group and pack layer `vegetation`. Sources:

| Class | Source and rule |
| --- | --- |
| Woodland | USFS NLCD Tree Canopy Cover 2025, canopy >= 10 % |
| Closed woodland | same, canopy >= 50 % |
| Dense brush | LANDFIRE 2025 EVC, shrub cover >= 40 % |
| Marsh, wooded marsh, mangrove (submerged flag) | NWI |

Style fragment `vegetation.json` uses the USGS sheet patterns (src/gisnav/style/icons/veg-*.svg, day and night),
plus OSM orchard and vineyard patterns. Schema: docs/vegetation-schema.md. Sources: docs/sources/usfs-tcc.md,
landfire-evc.md, fws-nwi.md, mrlc-nlcd.md (tested, unused, deleted) and usgs-htmc.md (reference quads).
Symbol gaps against the sheet: docs/usgs-symbol-gaps.md.

Packs (rebuilt 2026-12-01 after the owner changes; bundles in packs/_dist):

| Pack | Version | Total | Vegetation layer | Quad check |
| --- | --- | --- | --- | --- |
| greater-yellowstone | 0.1.14 | 1,031.0 MB | 33.1 MB | Moran 1996: precision 0.74, recall 0.82 |
| canyon-country | 0.1.10 | 1,408.9 MB | 16.6 MB | Jacob Lake 1988: 0.99 / 0.79; The Windows Section: 0 % woodland |
| sierra-tahoe | 0.1.6 | 1,524.7 MB | 27.2 MB | El Portal 2004: 0.94 / 0.88 |
| south-florida | 0.1.23 | 1,202.2 MB | 21.0 MB | — (no HTMC quad compared) |
| bahamas | 0.1.8 | 858.2 MB | — | — |

- Moran's 0.74 precision is a near miss on the 0.75 bar, noted in 0030.
- Largest tile under 300 KB, against a 500 KB GDAL cap.

Pass criteria and results are in 0030. The independent verifier found a GDAL tiling loss (clockwise rings and the
default tile buffer); it is fixed and re-measured, as recorded in 0030. Quad numbers above were measured on the
built polygons and are unchanged by the tiling fix.

The method, and what was rejected:
- Masks are traced as Gaussian blur (sigma 30 m) plus gdal_contour at 0.5, in 1,024 px windows, 8 in parallel.
- The 1-acre sieve runs on the raster first.
- Inland water is cut out of every class except submerged marsh.
- Window pieces are not merged across seams (a region-wide union took over 20 minutes).
- NLCD shrub class 52 was rejected: it covered 94 % of a Moab box.
- Shrub cover at 30 % was rejected: it dotted the Moran sage flats.
- TCC at 20 % failed the Jacob Lake quad, so the threshold went to 10 %.
- The red-team review and its changes are recorded in 0030.

## Open items
1. The land layer uses the same GDAL MVT writer with its default buffer and unoriented polygons, so OSM land cover
   may lose parts the same way vegetation did. Check with a coverage test like the one in 0030; if it does, apply
   the same fix (orient the polygons, BUFFER 0 for fills).
2. Hosting is live (2026-12-01): Pages serves the viewer; Worker https://gisnav-packs.pr9r77kvmb.workers.dev;
   release data-2026.12 holds the five packs; src/gisnav/viewer/packs.json lists them. A new pack or version: bundle,
   release-index with a new tag, owner uploads, commit packs.json, push (docs/release-packs.md).
3. Great Bahama Bank in water routing (0027 ruling 2026-12-01): the owner asked whether satellite imagery can show
   the deeper water. Research of 2026-12-01 (source-finder, not verified further):
   - No ready-made, redistributable SDB grid of the whole bank.
   - The workable route is our own SDB from Sentinel-2, calibrated with NASA ICESat-2 ATL24 bathymetry points.
     ATL24 needs a free NASA Earthdata login (the owner signs up). Its licence is probably CC0 under NASA policy;
     not confirmed.
   - Method reference: Thomas et al. 2021 GRL; Thomas et al. 2022 TGRS reports 0.32 m RMSE around Andros.
   - The IEEE DataPort "Bahamas Median DEM" (CC BY 4.0, Andros only, 30 m) is a possible check; access may need a
     subscription.
   A phase-sized job: options, a PROPOSED decision and a pilot first (0021 had rejected building SDB in Phase 2).
4. iPhone test of the new UI, the rebuilt packs and a Get packs online download (after the owner's hosting steps).

## Phase 5 notes that come from Phase 4
- **Vegetation sources are CONUS only.** TCC, LANDFIRE CONUS and NWI stop at the border. The salish-cascades box
  reaches 49.0 N, so British Columbia's Gulf Islands and the Fraser lowland edge lie inside it.
  - The vegetation fragment's `overrides` hides OSM forest and scrub across the whole pack, so the Canadian part
    would draw no forest at all.
  - Before building, add a fallback: either OSM forest/scrub polygons (or a Canadian canopy source) outside TCC
    coverage, written into the vegetation layer, or a coverage-limited override.
  - Write it into the Phase 5 decision.
- Add `salish-cascades: [WA]` under `nwi_states` in src/gisnav/config/vegetation.yaml. The WA geodatabase is not
  downloaded yet; check its size first.
- A mangrove class will not occur. Estuarine woody (E2SS) in Puget Sound would currently map to "mangrove". Add a
  latitude or region rule, or map E2FO/E2SS to wooded marsh outside Florida.
- The vegetation group runs after `inland`: it cuts the inland water areas.

## Phase 5 tasks (queue; each ends at a commit)
1. Read docs/phase3-options.md row 3, docs/handoff-phase3.md (coastal mask notes) and decisions 0023, 0026, 0028
   and 0030.
2. Coastal mask for a US region (0023's osm-coastline mask is the starting point) and a cut of Canadian waters.
   PROPOSED decision before building.
3. Region definition in regions.yaml (template greater-yellowstone plus `enable_groups: [marine]`), NOAA ENC cells
   for Puget Sound / Haro / Rosario at 1:45k, tides as in SF.
4. Vegetation outside CONUS (above), then the pilot, pass criteria and build. Compare against at least one HTMC line
   quad in the Olympics (rainforest) and one in the North Cascades, with scripts/quad_check.py (criterion 1 of 0030).
   Side-by-side crops: scripts/quad_view.py.
5. Pack under 2 GB, must_contain, screenshots, full tests, an independent verifier, bundle.

## Phase 3 follow-ups still open (docs/handoff-phase3.md)
- Sevier playa in the lake imagery.
- Lake Tahoe RESARE cell-edge seams.
- State agency access points for UT/AZ/CA/NV.
- iPhone test of the packs.

## Files to read first
CLAUDE.md (both levels), this file, docs/decisions/0030 and 0028, docs/phase3-options.md, docs/handoff-phase3.md,
src/gisnav/regions.py and regions/regions.yaml, src/gisnav/vegetation/, src/gisnav/coastmask.py.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again:
finish at a natural break, commit, and write the next handoff in docs/.
