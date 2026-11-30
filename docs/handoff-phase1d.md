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
Pushed at the start: 064904d..7e86340. NOT pushed: everything below.
- 391b248 **R1**: an all-water tiny bbox skips terrain (no-land.json marker; manifest omits hillshade, contours, slope,
  terrain-rgb), land (no layer) and inland (empty layers). Test: tests/test_e2e.py::test_all_water_bbox_skips_terrain.
- 420c3b1 **USFS allowed-use bug**: EDW *_managed fields are seasons, not Y/N; every USFS trail (and the OSM trails
  the merge copies them onto) had foot=horse=bicycle=motor=0. Now season -> 1, empty -> unknown. GY and SF land rebuilt.
- 864f466 **O5 route planning, option A** (owner's choice): gisnav/routing.py -> packs/<id>/routing/trails.json;
  viewer routing.js + plan.js (Route button). Decision 0018 PROPOSED; pack-format.md section 1.
  Tests: tests/test_routing.py; test_viewer route planner (JS route length = scipy Dijkstra within 1.5 m).
- c83066a **Water imagery build + pilots** (gisnav/imagery/water.py, tests/test_water.py). End-to-end full build
  tested on 9 real blocks (132 s, 2 workers, PMTiles parts split by zoom and columns).
- 2b0ae39 + the handoff commit: **QGIS gate** for both packs (scripts/qgis_check.py, docs/qfield.md "Tested in QGIS 4.4").
- Packs on disk (re-read manifests before quoting): greater-yellowstone 0.1.9 (396.6 MB, routing 15.1 MB, 31,142 km,
  92.7 % in one piece); south-florida 0.1.15 (130.7 MB, routing 21.4 MB, 27,270 km, 86.9 %). SF was rebuilt with
  GISNAV_OPTIONAL_LAYERS=imagery-shallow.
- Tests: full suite 209 passed, 2 skipped (260 s) at the end of the session.
- Also checked: the ios-build run at 064904d (O3/O4 iOS changes) is green.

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

## Owner questions asked at the end of this session (defaults in brackets)
1. Water imagery zoom: [A: SF z17 from the 1.2 m overview + GY z18, min water 0.5 km2, about 73 GB]; B: SF z18 from
   the 0.6 m overview (about 147 GB with GY, lifts the 100 GB guard); C: z19 as 0017 says (about 490 GB).
   A or B changes 0017's zoom rule: needs the owner's word (do not assume the default for this one; it is a goal change).
2. Push the session's commits (adds Route to the Pages viewer; no ios/ change). [yes]
3. Decision 0018 (route network): accept / edit / reject. [stays PROPOSED until answered]
4. Planetiler (old task 3): not re-run. Decision 0002 already measured 8x faster at the same size; the land tiles
   build in 30.6 s now, so no decision depends on it. [drop it]

## Next tasks (numbered; each ends at a natural break with its check)
1. Read the owner's answers (below) and record them in phase1-issues.md and the decisions they touch.
2. On the owner's imagery answer: wire water.build_full into a pipeline step (imagery.water) with the chosen zoom
   (z17 from overview = warp at z17 with ovr "1"; add a `ovr` parameter to build_full/warp_block, and drop z18/z19),
   min water km2, q90; manifest part (layers from write_parts, sources naip with vintage per state; notes: no-imagery
   gaps); style: one raster layer per part in the Imagery group, off by default. Run GY first (smaller), then SF;
   both resumable (SQLite store in data/work/<region>/imagery/water-<region>-q90.sqlite). Check: packs rebuild,
   test_packs passes, screenshots at Jenny Lake and Biscayne.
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

Follow the session-handoff rule in C:\Users\Pierre\Desktop\Claude\CLAUDE.md again: plan at 350k, target 400k, write
docs/handoff-phase1e.md at the target.
