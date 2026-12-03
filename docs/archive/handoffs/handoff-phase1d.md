Model: Opus, high effort. Next comes the water-imagery full build at the owner's chosen zoom (long, resumable), the gap-fill checkpoint, and the native-app port of search, inspect and route planning (Swift, built in CI).

# Phase 1d handoff (written 2026-11-29 at the end of the Phase 1c session)

## Project and goal
Offline GIS + marine nav platform. Repo: C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV (public:
github.com/pr9r77kvmb-eng/gisnav). Phase 1 = docs/handoff-phase1.md plus its 2026-11-29 addendum. This file replaces
docs/handoff-phase1c.md as the queue. Read first: CLAUDE.md, docs/phase1-issues.md (status table),
docs/decisions/INDEX.md, decisions 0017 (imagery) and 0018 (routing, PROPOSED), docs/qfield.md.

Environment: run Python as `~/miniforge3/envs/gisnav/python.exe` with PATH, GDAL_DATA and PROJ_DATA set to the env's
`Library/bin`, `Library/share/gdal` and `Library/share/proj` (the env is not activated in this harness; without
Library/bin on PATH, ogr2ogr is not found). QGIS 4.4: conda env `qgis` (see scripts/qgis_check.py docstring for its
variables: PYTHONPATH=<env>/Library/python, QGIS_PREFIX_PATH=<env>/Library, QT_QPA_PLATFORM=offscreen).

## Done and verified this session (commits on main)
Pushed at the start: fc85e40..36c69a6. NOT pushed: everything below.
- 32acb78 **R1**: an all-water tiny bbox skips terrain (no-land.json marker; manifest omits hillshade, contours, slope,
  terrain-rgb), land (no layer) and inland (empty layers). Test: tests/test_e2e.py::test_all_water_bbox_skips_terrain.
- ff09324 **USFS allowed-use bug**: EDW *_managed fields are seasons, not Y/N; every USFS trail (and the OSM trails
  the merge copies them onto) had foot=horse=bicycle=motor=0. Now season -> 1, empty -> unknown. GY and SF land rebuilt.
- d0a3681 **O5 route planning, option A** (owner's choice): gisnav/routing.py -> packs/<id>/routing/trails.json;
  viewer routing.js + plan.js (Route button). Decision 0018 PROPOSED; pack-format.md section 1.
  Tests: tests/test_routing.py; test_viewer route planner (JS route length = scipy Dijkstra within 1.5 m).
- a198a52 **Water imagery build + pilots** (gisnav/imagery/water.py, tests/test_water.py). End-to-end full build
  tested on 9 real blocks (132 s, 2 workers, PMTiles parts split by zoom and columns).
- d2026c6 + the handoff commit: **QGIS gate** for both packs (scripts/qgis_check.py, docs/qfield.md "Tested in QGIS 4.4").
- Packs on disk (re-read manifests before quoting): greater-yellowstone 0.1.9 (396.6 MB, routing 15.1 MB, 31,142 km,
  92.7 % in one piece); south-florida 0.1.15 (130.7 MB, routing 21.4 MB, 27,270 km, 86.9 %). SF was rebuilt with
  GISNAV_OPTIONAL_LAYERS=imagery-shallow.
- Tests: full suite 209 passed, 2 skipped (260 s) at the end of the session.
- Also checked: the ios-build run at fc85e40 (O3/O4 iOS changes) is green.

## Imagery checkpoint (decision 0017 step d): numbers (verified by an independent re-computation, within 2 %)
Files: data/work/south-florida/imagery/water-pilot-biscayne-bay.json, water-estimate-south-florida.json;
data/work/greater-yellowstone/imagery/water-pilot-teton-jackson.json, water-estimate-greater-yellowstone.json.
- iPhone quota (owner): 490.7 MB used of 41.23 GB; 80 % = 32.98 GB for all packs. Storage does not limit.
- SF water inside NAIP 2025: shallow 6,277 km2 + inland >= 0.05 km2 302 km2. Blocks (z15): 9,006 (7,719 at 0.5 km2).
  - z19 (as 0017 rules): pack 15.1 GB q90 / 10.0 GB q85; reads 48.1 MB/block -> about 434 GB (bootstrap 405-461).
  - z18 from NAIP's 0.6 m overview: pack about 3.3 GB; reads 14.4 MB/block -> 130 GB (111 GB at 0.5 km2).
  - z17 from the 1.2 m overview (8-block probe): reads 4.8 MB/block -> 43 GB (37 GB at 0.5 km2); tiles 25 % smaller
    than z17 from full resolution (slightly softer); pack about 0.7-1.0 GB (estimate, not measured as a whole).
- GY lakes z18 (NAIP WY 0.6 m, full resolution): 0.43 MB/km2 q90 -> 0.40 GB for 917 km2; reads 9.5 MB/block x
  5,635 blocks = 54 GB; at 0.5 km2: 3,789 blocks = 36 GB, 808 km2 (all named lakes kept).
- Recommended to the owner: SF z17 (1.2 m overview) + GY z18, minimum water body 0.5 km2: about 73 GB reads.
- Weak points: Biscayne may not represent Florida Bay, Keys reef or the Gulf shelf (pack density per block varies
  0.7-4.5 MB/km2); "covered" area may be about 18 % below the mask area (then pack sizes are about 18 % high).
- Read speed seen: 3-5 MB/s per warp; budget hours accordingly (blocks run 3 in parallel).

## Owner answers (2026-11-29, end of session)
- Imagery (0017 amendment, recorded in the decision): GY lakes >= 0.5 km2 at z18 full resolution; SF shallow water
  under 20 ft only (no lakes or rivers) at z17 from NAIP's 1.2 m overview. Pushed: 36c69a6..60b00bc.
  Decision 0018 ACCEPTED. Planetiler task dropped (no decision depends on it; see decision 0002's measurement).
- Open: whether to keep the 87 km2 Atlantic strip north of Biscayne Bay (Haulover to Fort Lauderdale) in the SF
  shallow imagery. Default: keep it (about 1 GB of reads, 10 MB of pack).
- GY build started 2026-11-29 in the background: build_full('greater-yellowstone', region bbox, zmax=18, min_km2=0.5,
  workers=3); log data/work/greater-yellowstone/imagery/water-build.log; store water-greater-yellowstone-q90.sqlite.
  Resumable: run the same call again to continue.

## Next tasks (numbered; each ends at a natural break with its check)
1. Read the owner's answers (below) and record them in phase1-issues.md and the decisions they touch.
2. Imagery build (0017 amendment). GY: finish/resume the build above, then W.write_parts(db, "imagery-lakes", ...).
   SF: build_full('south-florida', region bbox, zmax=17, ovr="1", inland=False, workers=3) (about 6,986 blocks, about
   34 GB of reads), then write_parts(db, "imagery-shallow", ...). Then a pipeline step (imagery.water) that writes the
   manifest part (layers from write_parts; source naip with vintage per state; note the no-imagery gaps) and the
   style (one raster layer per part in the Imagery group, off by default; replaces the biscayne demo layer). Check:
   packs rebuild, test_packs passes, screenshots at Jenny Lake and Biscayne.
3. Gap-fill checkpoint (addendum C2, D4): open the NOAA tile indexes (tileindex zips; see
   data/work/south-florida/imagery/gapfill-sources.md), measure coverage % of naip-gap-south-florida.gpkg per source,
   whether the tiles are COGs with overviews, and the read size at the chosen zoom; confirm the 2019 Keys licence
   (its XML). Stop for the owner's go-ahead. Then draft a PROPOSED decision on gap-fill sources.
4. QGIS gate: done for both packs on the laptop (docs/qfield.md). Remaining: the owner copies
   data/work/qgis/<region>/ to QField on the iPhone and reports; optionally check labels in desktop QGIS with a
   screen (headless rendering drew boxes).
5. Native app follow-ups (need a push and a green ios-build): search from search/names.json; tap-to-inspect popup
   with the PAD-US summary; route planning (port viewer/routing.js; same file and costs). Check: ios-build green,
   owner re-signs and tests.

## Constraints that still apply
- Free only. Budget guard: ask before any single download over 20 GB, total over 100 GB, or free disk under 150 GB.
- No pushes without the owner's OK. Pack contract changes need a PROPOSED decision. 0003 hazards visible at every
  zoom. Never set a decision status other than PROPOSED. Keep phase1-issues.md current.
- Viewer shell changes: add new files to SHELL in sw.js and run scripts/stamp_sw.py (a test checks it).
- Python writes on Windows: use open(..., newline="\n") or the Edit tool; Path.write_text turns \n into CRLF.
- The Planetary Computer SAS token expires (403 after about 45 min): water.Vrt rebuilds it every 20 min and on 403.
- Full builds use water.BlockSource: a small VRT per block over the 1-4 NAIP quads that touch it (quad list cached in
  data/work/<region>/imagery/naip-items-<region>.json, no token). A region-wide VRT (about 2,000 GY quads) took longer
  to build than the token lives. Measured: 9 SF blocks at z17 from the overview in 29 s with 3 workers.
- Viewer CI (viewer-pages) has no geopandas/shapely/scipy: browser tests read fixtures (routing-synthetic.json).
  The run for 60b00bc failed on that and did not deploy; 1ce1aff fixes it and is NOT pushed yet.

Follow the session-handoff rule in C:\Users\Pierre\Desktop\Claude\CLAUDE.md again: plan at 350k, target 400k, write
docs/handoff-phase1e.md at the target.
