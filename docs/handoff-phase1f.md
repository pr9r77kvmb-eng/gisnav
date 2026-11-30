Model: Opus, high effort. Next: Sentinel-2 composite (new raster numerics), packaging four SF imagery layers, then
the SF pack rebuild; multi-file pipeline work.

# Phase 1f handoff (written 2026-11-30, end of the Phase 1e session)

## Project and goal
Offline GIS + marine nav platform. Repo: C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV (public:
github.com/pr9r77kvmb-eng/gisnav). Phase 1 = docs/handoff-phase1.md plus its 2026-11-29 addendum. This file replaces
docs/handoff-phase1e.md as the queue. Read first: CLAUDE.md, docs/phase1-issues.md (rows O1, D4, O2, O3),
docs/decisions/INDEX.md, decisions 0017 (imagery, with its amendment) and 0019 (gap-fill, PROPOSED).

Environment: run Python as `~/miniforge3/envs/gisnav/python.exe` with PATH, GDAL_DATA and PROJ_DATA set to the env's
`Library/bin`, `Library/share/gdal` and `Library/share/proj`. In Git Bash do NOT set MSYS_NO_PATHCONV=1 for Python runs
(PROJ_DATA then stays a /c/... path and GDAL loses proj.db); pass /vsicurl/ paths from inside Python instead.
`gh` and `node` are not installed (JS can be run in Playwright's Chromium: page.evaluate(import(data: URL))).

## State (verified 2026-11-30)
- Commits on main NOT pushed (owner: "Not yet" again on 2026-11-30; ask before pushing). origin/main = 03b7471.
  New this session: f71074a (imagery.water step), e668a61 (items cache keyed on bbox; seeded sample), 5a6ef88 (D4
  checkpoint), ffc4f68 (iOS Find), e118789 (iOS tap-to-inspect), 491afbd (BlockSource NameError fix), b1bad83 (GY
  imagery shipped), 0221f0c (decision 0019), cdcb3cc (gap-fill sources), plus this handoff commit.
- Packs: greater-yellowstone 0.1.10, 998.0 MB, with imagery-lakes (601 MB, one part, z10-18). south-florida still
  0.1.15, 130.7 MB, with the old Biscayne demo imagery-shallow.
- Full suite: 217 passed, 2 skipped (2026-11-30).
- iOS Find (Core/NameSearch.swift) and tap-to-inspect (Core/Inspect.swift) are written and unit-tested in Swift but
  NEVER COMPILED (no Swift toolchain on Windows). The ios-build workflow checks them after the owner allows a push.
  NameSearchTests expectations came from running search.js itself.
- Free disk C: 381 GB.

## Builds RUNNING as detached Windows processes (WMI; survive /clear; stop if the laptop sleeps)
All resumable: if a process is gone and its log has no result dict line, run its .cmd again (same env vars).
1. SF NAIP 2025 shallow imagery: data/work/south-florida/imagery/run-water-build.cmd (MAXB empty), log
   water-build.log, store water-south-florida-q90.sqlite. 6,986 blocks; at 05:52 426/6,686 done, ETA about 4 h.
   Sample (300 random blocks): 4.25 MB/block, 29.7 GB projected reads, about 0.94 GB of z15-17 tiles.
2. NAIP 2021 fill: run-gapfill.cmd with SRC=naip2021 (MAXB empty), log gapfill-naip2021.log (the 100-block sample
   logged to gapfill-build.log), store water-south-florida-naip2021-q90.sqlite, 1,076 blocks, about 2.4 GB of reads.
3. NOAA 2019 Keys fill: run-gapfill.cmd with SRC=noaa2019, log gapfill-noaa2019.log, store
   water-south-florida-noaa2019-q90.sqlite, 1,971 blocks, about 7.0 GB of reads.
Launch pattern (PowerShell): Invoke-CimMethod Win32_Process Create with
`cmd.exe /c "set SRC=noaa2019&& set MAXB=&& "<path>\run-gapfill.cmd""`. Two launchers must not share a log file.

## Owner rulings in force (2026-11-30)
- Gap-fill: build NAIP 2021 + NOAA 2019 Keys + Sentinel-2 (about 14 GB of reads; total imagery reads about 105 GB
  approved). NOAA 2019 Keys may be used as a US Government work with the citation "National Geodetic Survey, 2019
  NOAA NGS Ortho-rectified 4-band Mosaic of Florida Keys: Miami to Key West, FL, InPort item 63292".
- Near-miss rule set in advance: if Sentinel-2 plus the fills project past 17 GB in all, stop and ask. Fills measure
  9.4 GB, so Sentinel-2 may use at most about 7.5 GB.
- Earlier rulings (0017 amendment, 0018 ACCEPTED, O6 audit only when the owner says) still apply.

## Facts measured this session
- GY store: 3,789 blocks, 808 km2, 58.5 GB of NAIP reads (ID/MT 0.3 m cost 3.3x Wyoming). Its imagery is
  hidden under the opaque Lake depths fill unless the Imagery preset is on; the Boating preset turns on Imagery
  AND the opaque Depths / Lake depths fills, so imagery is hidden there too. This is older design; flag to the owner
  before changing the style.
- Gap-fill masks (data/work/south-florida/imagery/gapfill-masks.gpkg, layers gap0, naip2021, noaa2019, s2):
  7,023.6 / 314.0 / 1,527.6 / 5,181.9 km2. Checkpoint details: gapfill-sources.md beside it (git-ignored).
- Sentinel-2 (Earth Search STAC, collection sentinel-2-l2a): 335 scenes under 3 % cloud since 2024 on 10 MGRS tiles
  (17RMH 45, 17RLJ 61, 17RLK 43, 17RMK 19, 17RLH 35, 17RNH 12, 17RMJ 37, 17RNJ 8, 16RHN 37, 17RKH 38). TCI.tif is
  about 161 MB per tile-scene, a COG. Licence: Copernicus legal notice, not read yet.

## Next tasks (each ends at a natural break with its check)
1. Sentinel-2 composite (decision 0019, item 3): new module (for example imagery/s2.py). Per MGRS tile, the median
   of up to 5 clearest TCI scenes since 2024, read only over the s2 mask (windowed COG reads; log bytes with
   fetch.log_download, source id `sentinel-2`). Render z10-z14 with alpha = s2 mask, WebP q90, into store
   water-south-florida-s2-q90.sqlite (same tiles/base/done tables, so write_parts works). The block renderer is
   fixed to z15 blocks (BLOCK_Z) and zmax >= 15: either generalise BLOCK_Z or write z14 tiles directly from a
   per-MGRS mosaic. First a sample of 1-2 tiles: measure bytes; apply the 17 GB rule. Read the Copernicus legal
   notice and record the attribution. Check: unit test on a synthetic 3-scene median (cloud pixel removed).
2. Packaging four SF layers: extend water.BUILDS / package / write_layer so south-florida writes imagery-shallow
   (NAIP 2025) plus imagery-shallow-naip2021, imagery-shallow-noaa2019, imagery-shallow-s2 (layer ids from
   gapfill.FILLS; sources naip / noaa-ngs-2019-keys / sentinel-2 entries with edition, dates and citation;
   descriptions per 0019 item 4). Style fragment imagery.json: one layer per source, S2 lowest, all off by default,
   night entries (test_style_fragment needs them). Note: assemble's shipped_optional matches `<id>` and `<id>-N`
   only, so GISNAV_OPTIONAL_LAYERS must list all four ids. Check: test on tiny stores; test_packs.
3. When the three running builds end: confirm each log ends with a result dict and remaining_blocks 0; record
   SUM(bytes) per store in phase1-issues O1/D4. Then `GISNAV_OPTIONAL_LAYERS=imagery-shallow,imagery-shallow-naip2021,
   imagery-shallow-noaa2019,imagery-shallow-s2 python -m gisnav build --region south-florida --layers imagery`
   (from src/). Screenshots: `python scripts/screenshots.py --only "sf-z14-biscayne+imgp,sf-z17-biscayne+imgp"`
   plus a Keys reef view and a Florida Bay view (add them to VIEWS). Full suite. Commit.
4. Owner questions to batch at the end: push (enables ios-build for Find and inspect, and Pages Route mode); status
   of 0019; the Boating-preset-hides-imagery point above.
5. Route planning in the native app (port viewer/routing.js and plan.js): only after a push and a green ios-build,
   so compile errors in Find and inspect are fixed first.
6. QField: owner copies data/work/qgis/<region>/ to the iPhone and reports (docs/qfield.md).

## Constraints that still apply
- Free only. Budget guard (ask before a single download over 20 GB, totals past the approved figures, or free disk
  under 150 GB). No pushes without the owner's OK. Pack contract changes need a PROPOSED decision. 0003 hazards
  visible at every zoom. Never set a decision status other than PROPOSED. Keep phase1-issues.md current.
- Viewer shell changes: add new files to SHELL in sw.js and run scripts/stamp_sw.py.
- Python writes on Windows: open(..., newline="\n") or the Edit tool; Path.write_text gives CRLF.
- The Planetary Computer SAS token expires (BlockSource refreshes every 20 min and on 403). NOAA blobs need no token.

Follow the session-handoff rule in C:\Users\Pierre\Desktop\Claude\CLAUDE.md again: plan at 350k, target 400k, write
docs/handoff-phase1g.md at the target.
