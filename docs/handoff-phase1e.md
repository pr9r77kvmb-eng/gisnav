Model: Opus, high effort. Next: finish the GY lake imagery (running), the imagery pipeline step, the SF shallow build, the gap-fill checkpoint and the Swift port: multi-file pipeline plus numerics.

# Phase 1e handoff (written 2026-11-29, end of the Phase 1d session)

## Project and goal
Offline GIS + marine nav platform. Repo: C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV (public:
github.com/pr9r77kvmb-eng/gisnav). Phase 1 = docs/handoff-phase1.md plus its 2026-11-29 addendum. This file replaces
docs/handoff-phase1d.md as the queue. Read first: CLAUDE.md, docs/phase1-issues.md (status table; rows O1, D4, O5, O6),
docs/decisions/INDEX.md, decision 0017 (imagery, with its owner amendment) and 0018 (routing, ACCEPTED).

Environment: run Python as `~/miniforge3/envs/gisnav/python.exe` with PATH, GDAL_DATA and PROJ_DATA set to the env's
`Library/bin`, `Library/share/gdal` and `Library/share/proj` (the env is not activated in this harness; without
Library/bin on PATH, ogr2ogr is not found). QGIS 4.4: conda env `qgis` (see the scripts/qgis_check.py docstring).
`gh` is not installed: read CI runs through the public GitHub API with curl.

## State (verified 2026-11-29)
- Commits on main NOT pushed (owner said "not yet" at the end of the session; ask again before pushing):
  0fb6d7f (0017 amendment), 1ce1aff (viewer-pages CI fix: the route-planner browser test reads
  tests/fixtures/routing-synthetic.json; Route mode is not live on Pages until this is pushed), 9f16466
  (water.BlockSource), b497705 (phase1-issues update), plus this handoff commit. origin/main is at 60b00bc.
- Packs on disk (re-read the manifests before quoting): greater-yellowstone 0.1.9 (396.6 MB), south-florida 0.1.15
  (130.7 MB). Neither has the new water imagery yet; SF still carries the Biscayne demo imagery layer.
- Last full suite: 209 passed, 2 skipped (Phase 1c session). No code changed since 9f16466 except docs.

## GY lake imagery build: RUNNING as a detached Windows process
- Started 2026-11-29 22:37 via WMI (survives /clear and Claude Code closing; stops if the laptop sleeps or shuts
  down). Launcher: data/work/greater-yellowstone/imagery/run-water-build.cmd (cmd PID 29532, python PID 20800).
  Log (appended): data/work/greater-yellowstone/imagery/water-build.log; a progress line every 25 blocks; the last
  lines are the printed result dict and "==== exited ... code N".
- Store: data/work/greater-yellowstone/imagery/water-greater-yellowstone-q90.sqlite (tables tiles, base, done; done
  has bytes/seconds/km2 per block). Resumable: if the process is gone and the log has no result line, run the .cmd
  again (check first that no python process holds the store: Get-CimInstance Win32_Process).
- At the restart: 1,074 of 3,789 blocks done, 20.5 GB read. Measured per block: Idaho/Montana quads (NAIP 2025,
  0.3 m) 35.0 MB and 9.4 s; Wyoming (NAIP 2024, 0.6 m) 10.5 MB and 3.8 s. Remaining 332 ID/MT + 2,383 WY blocks:
  about 37 GB more, about 57 GB total (the pilot's 36 GB sampled Wyoming only). Owner approved resuming as is (full
  resolution everywhere) on 2026-11-29.
- When it finishes: W.write_parts(db, "imagery-lakes", out_dir, bbox, meta, log=print) (signature in
  src/gisnav/imagery/water.py; test in tests/test_water.py); record the total bytes read (SUM(bytes) FROM done) and
  the pack size in phase1-issues O1.

## Owner rulings in force
- Imagery (0017 amendment): GY lakes >= 0.5 km2 at z18, full resolution. SF: shallow water under 20 ft only (Biscayne
  Bay, the Keys, Dry Tortugas, the western coast), no lakes or rivers, z17 from NAIP's 1.2 m overview (ovr="1").
- Default taken (owner did not object): keep the 87 km2 Atlantic strip north of Biscayne Bay in the SF shallow imagery.
- 0018 ACCEPTED. Planetiler task dropped.
- O6 disk clean-up audit: queued; start ONLY when the owner says so (then list sizes, propose, delete nothing without OK).

## Next tasks (numbered; each ends at a natural break with its check)
1. While GY runs: the imagery.water pipeline step. It writes the manifest part (layers from write_parts; source NAIP
   with vintage per state: WY 2024 0.6 m, ID/MT 2025 0.3 m, FL 2025 0.3 m; note the no-imagery gaps) and the style (one
   raster layer per part in the Imagery group, off by default; replaces the Biscayne demo layer). Pack contract change?
   If the manifest gains a new key, draft a PROPOSED decision first. Check: unit test on a tiny store; test_packs.
2. GY finish: write_parts -> imagery-lakes; rebuild the GY pack; screenshot at Jenny Lake (z16-18) and Yellowstone Lake.
3. SF build after GY ends (same connection): build_full('south-florida', region bbox, zmax=17, ovr="1", inland=False,
   workers=3), about 6,986 blocks and about 34 GB of reads (measured 4.8 MB/block on an 8-block probe; FL NAIP 2025 is 0.3 m, so
   ovr "1" is 1.2 m and the probe already priced it; the SF items cache holds 1 quad and fills on the first run). Launch it detached like the GY .cmd.
   Budget guard: if the measured rate after 300 blocks projects more than 45 GB, pause and ask. Then write_parts ->
   imagery-shallow, rebuild SF, screenshot at Biscayne. Full suite.
4. Gap-fill checkpoint (D4): NOAA tile indexes (data/work/south-florida/imagery/gapfill-sources.md), coverage % of
   naip-gap-south-florida.gpkg per source, COG/overviews, read size at z17, the 2019 Keys licence (its XML). Stop
   for the owner's go-ahead, then a PROPOSED decision.
5. Native app follow-ups (need a push and a green ios-build): search from search/names.json; tap-to-inspect popup with
   the PAD-US summary; route planning (port viewer/routing.js, same file and costs).
6. QField: owner copies data/work/qgis/<region>/ to the iPhone and reports (docs/qfield.md).

## Constraints that still apply
- Free only. Budget guard: ask before any single download over 20 GB, total over 100 GB, or free disk under 150 GB
  (C: had 383 GB free). The GY (about 57 GB) and SF (about 34 GB) reads are owner-approved; overruns need a new OK.
- No pushes without the owner's OK. Pack contract changes need a PROPOSED decision. 0003 hazards visible at every
  zoom. Never set a decision status other than PROPOSED. Keep phase1-issues.md current.
- Viewer shell changes: add new files to SHELL in sw.js and run scripts/stamp_sw.py (a test checks it).
- Viewer CI (viewer-pages) has no geopandas/shapely/scipy: browser tests read committed fixtures.
- Python writes on Windows: open(..., newline="\n") or the Edit tool; Path.write_text gives CRLF.
- The Planetary Computer SAS token expires (403 after about 45 min): BlockSource refreshes every 20 min and on 403.

Follow the session-handoff rule in C:\Users\Pierre\Desktop\Claude\CLAUDE.md again: plan at 350k, target 400k, write
docs/handoff-phase1f.md at the target.
