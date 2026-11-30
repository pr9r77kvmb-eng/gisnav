Model: Opus, high effort. Next comes a multi-source imagery build plan with a budget-guard checkpoint, plus pipeline robustness and the QGIS/QField gate.

# Phase 1c handoff (written 2026-11-29 at the end of the Phase 1b session)

## Project and goal
Offline GIS + marine nav platform. Repo: C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV (public:
github.com/pr9r77kvmb-eng/gisnav). Phase 1 = docs/handoff-phase1.md plus its 2026-11-29 addendum (sections A-F; the
addendum wins where they conflict). Phase 1b (docs/handoff-phase1b.md) queued tasks 1-5. Tasks 1-3 are done. This
file records state and queues the rest. Read first: CLAUDE.md, docs/phase1-issues.md (the status table, kept
current), docs/decisions/INDEX.md, decisions 0007 and 0017 (imagery), 0014 (hosting), docs/handoff-phase1.md
addendum section C.

## Done and verified this session (commits on main, NOT pushed)
- 55027cd **B4 web tracking** (src/gisnav/viewer/tracks.js, decision 0012 PROPOSED).
  - Rec toggle; rules in one CFG: 5 s / 5 m, drop accuracy > 30 m, drop jumps > 40 kn (the 3rd in a row is
    accepted); a gap > 60 s is drawn dashed.
  - Resumes after reload; track list (show/hide, colour, rename, delete with confirmation, Hide all past, GPX,
    Share GPX); Keep screen awake.
  - Track layers sit below gisnav:order 900 (hazards, aids, labels), above every fill and line.
  - Test: tests/test_viewer.py::test_tracking_logging_gaps_persistence_and_gpx.
  - iPhone check written: docs/iphone-setup.md section H.
- 9f30d40 **Duplicate-band test (D3)**: tests/test_marine.py::test_aids_and_lines_one_band_per_location, slow,
  z6/8/10/11/12/14, Goulds box and whole region. Builds the 0003 band map from raw M_COVR and checks every tile aid
  and line comes from the band drawn there, and that every expected raw aid is present.
  - All 12 cases pass. Region z12/z14: 3346 expected aids, all present.
  - Mutation check (z12 map for z11 tiles) is caught.
  - D3 finding: not a duplicate. 22 distinct Black Point Channel daybeacons (4-29), one cell per zoom. They merge
    visually at z11. Tiling unchanged. Optional, the owner's choice: smaller aid symbols at z11.
- e27775d **O3 + O4**.
  - Style metadata gisnav:presets, from src/gisnav/config/presets.yaml: Boating, Hiking, Ownership, Imagery.
  - Ownership legend: gisnav:legend on land-protected-fee.
  - Web viewer: View select, legends under groups, PAD-US popup summary (padus.js).
  - iOS: StyleResolver presets, legends and group overrides. This also fixes the older bug that a group shipped
    hidden could not be turned on. An independent review found no compile errors; not yet built in CI.
  - pack-format.md section 3 documents both keys.
- b98df5c **O2 offline search**.
  - src/gisnav/search.py (run in assemble) writes packs/<id>/search/names.json; format in pack-format.md section 1.
  - Web viewer Find (search.js).
  - Tests: tests/test_search.py and test_offline_search_finds_and_shows_names.
  - Quality run on the real packs: all expected names found except "Stiltsville" (in no source).
  - Native app search not built.
- cfcd556 docs: ios-build-and-install.md section 4 (weekly Sideloadly re-sign; SideStore HTTP 503, issue #1745)
  and section 6 (public repo); README Phase 1 status.
- Packs on disk (re-read packs/<id>/manifest.json before quoting):
  - south-florida 0.1.13: 7 layers, 109.4 MB, imagery-shallow demo included. Rebuild SF with
    GISNAV_OPTIONAL_LAYERS=imagery-shallow.
  - greater-yellowstone 0.1.8: 6 layers, 381.5 MB.
- Tests at the end of the session: fast suite 147 passed, 2 skipped. Viewer suite 12 passed, 1 skipped (Windows
  WebKit has no OPFS). test_marine 36 passed. The full-suite result is recorded in the final commit message of
  this session (read it with `git log -1`).

## Verified facts vs assumptions
- Verified: everything in "Done" above, by the named tests and screenshots (docs/screenshots/o3-*, o4-*; headless
  Chromium checks in data/work/viewer-check-*.png).
- Not verified:
  - The iOS changes compile. They were reviewed by reading only; CI runs after a push.
  - The PAD-US code meanings in padus.js were written from memory of the PAD-US data dictionary and were not
    re-checked against the document.
  - Tracking on a real iPhone: wake lock and GPX download in a Home Screen app.

## Owner answers 2026-11-29 (after this file was first written)
Pushed (fc85e40); Pages enabled; iPhone tests G and H pass; decisions 0011-0017 ACCEPTED; aids smaller at z11
(6e484d9, not pushed yet). New request O5 route planning (task 5 below).

## Owner actions / open questions (as asked at the end of Phase 1b)
1. **Push**: 5 commits, including ios/ (triggers ios-build). Recommended: yes. Then confirm the ios-build run is
   green and re-sign the new IPA with Sideloadly. The current install expires about **2026-12-06**.
2. **Enable Pages** (from 1b): Settings > Pages > Source: GitHub Actions, then re-run viewer-pages. URL:
   https://pr9r77kvmb-eng.github.io/gisnav/.
3. **iPhone tests**: docs/iphone-setup.md G (offline) and H (tracking). Record the results in phase1-issues.md
   rows B and B4.
4. Decisions to accept, edit or reject: 0011-0017, all PROPOSED.
5. D3 style option: smaller aid symbols at z11? Default: leave as is.
6. 0017 still open: the minimum lake size for lake imagery. It is set together with the size estimate.

## Next tasks (numbered; each ends at a natural break with its check)
1. **C: full packs with water imagery** (decision 0017: no land imagery; SF shallow mask + lakes at z19, GY lakes
   at z18, WebP q90, q85 fallback rule in 0017).
   - a. Read src/gisnav/imagery/ (sizing.py, shallow.py, tiles.py, __init__.py: the Phase 0 sizing study and the
     biscayne-bay shallow demo). Add a full-build mode, keep the sizing study, and build a lake mask from the
     inland-water `water` polygons.
   - b. Pilot: Biscayne Bay shallow mask at z18 and z19, WebP q90. Measure bytes/km2 per zoom and the download
     volume. Check: pilot numbers written to data/work/<region>/imagery/ and summarised for the owner.
   - c. Gap-fill research (addendum C2), in priority order:
     1. NOAA NGS/OCM ortho mosaics (Digital Coast Data Access Viewer; InPort 76332, Western Florida Bay 2023);
     2. USGS coastal orthomosaics;
     3. a Sentinel-2 composite, last.
     - Report coverage % of the shallow mask per source. No Esri/Google/Bing.
     - Use the source-finder agent for this.
   - d. **Checkpoint (budget guard)**: area, download GB, pack size per layer (split above 1.9 GiB), and build
     time, against 80 % of the iPhone quota (from test G). Stop for the owner's go-ahead. Do not download the full
     set before it.
   - e. Then build, record source and vintage per area plus the remaining no-imagery gaps (D4) in the manifest,
     and draft a PROPOSED decision on gap-fill sources.
2. **R1**: an all-water tiny bbox must skip terrain instead of failing.
   - Today terrain.dem raises "no 3DEP tiles intersect the bbox" (src/gisnav/terrain/build.py step_dem). Every
     later terrain step (hillshade, slope, terrain_rgb, contours, topobathy, manifest) must then skip, and the
     manifest part must omit those layers.
   - Check: a tests/test_e2e.py case with an all-water bbox (pick one inside the SF shallow mask, no land).
3. **Planetiler proposal** (0002 follow-up): try it on one region's OSM land tiles. Per CLAUDE.md, install and run
   on one known case before judging. Draft a PROPOSED decision with the measured time and size. Do not switch the
   default.
4. **QGIS/QField gate** (Phase 1 step 7, docs/qfield.md; vector PMTiles need pmtiles_to_mbtiles for QGIS). Ask
   before any admin install; a portable or zip QGIS is fine. Write down exactly what works.
5. **O5 route planning** (owner request 2026-11-29): options given in chat (A trail graph + tap-to-add with
   shortest-path fill, B manual section picking, C external planner + GPX import). Build the option the owner picks;
   see docs/phase1-issues.md O5 for the connectivity measurement.
6. Native app follow-ups (each needs a push and the owner's OK): search from search/names.json, and a tap-to-inspect
   popup with the PAD-US summary.

## Constraints that still apply
- Free only. Budget guard: ask before any single download over 20 GB, total over 100 GB, or free disk under 150 GB
  (391 GB free on 2026-11-29).
- No pushes without the owner's OK. Pack contract changes need a PROPOSED decision. 0003 hazards visible at every
  zoom; the raw-ENC hazard test and the one-band test must keep passing. Never set a decision status other than
  PROPOSED. Keep phase1-issues.md current.
- Every viewer shell change: add new files to SHELL in sw.js and run scripts/stamp_sw.py (a test checks this).
- Bash heredocs that contain JS/Swift quotes or backticks break in this harness. Write a script file to the
  scratchpad, or use the Edit tool.

Follow the session-handoff rule in C:\Users\Pierre\Desktop\Claude\CLAUDE.md again: plan at 350k, target 400k, write
docs/handoff-phase1d.md at the target.
