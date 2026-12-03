Model: Opus, high effort, if the owner allows a push (iOS compile fixes, then porting route planning to Swift).
Sonnet would do if only owner-facing questions and small doc edits remain.

# Phase 1g handoff (written 2026-11-30, end of the Phase 1f session)

## Project and goal
Offline GIS + marine nav platform. Repo: C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV (public:
github.com/pr9r77kvmb-eng/gisnav). Phase 1 = docs/handoff-phase1.md plus its 2026-11-29 addendum. This file replaces
docs/handoff-phase1f.md as the queue. Read first: CLAUDE.md, docs/phase1-issues.md (rows D4, O1, O2, O3, O5),
docs/decisions/INDEX.md, decision 0019 (gap-fill, PROPOSED, with amendment 1, PROPOSED) and
docs/imagery-coverage-sf.md.

Environment: run Python as `~/miniforge3/envs/gisnav/python.exe` with PATH, GDAL_DATA and PROJ_DATA set to the env's
`Library/bin`, `Library/share/gdal` and `Library/share/proj`. In Git Bash do NOT set MSYS_NO_PATHCONV=1 for Python runs.
`gh` and `node` are not installed. Bash heredocs can mangle backslashes and quotes: write complex scripts with the
Write tool.

## State (verified 2026-11-30)
- Commits on main NOT pushed: 25 ahead of origin/main 60b00bc (with this handoff). The owner has said "Not yet" twice and said "do not
  push anything" at the start of this session. This session: c20da90 (Sentinel-2 composite), 4720494 / e7d2089 (fill
  layers), c6567d6 (red-team fixes), 696c800 (gapfill.holes), 6d4eb9d (Boating preset shows lake imagery), 9e4c6ac
  (two SF imagery layers, 0019 amendment 1), 8c787d0 (threaded merge), e34a658 (SF pack 0.1.16), plus this handoff.
- Packs: south-florida 0.1.16, 8 layers, 1,157.7 MB; greater-yellowstone 0.1.11, about 998 MB.
- SF imagery (D4 and O1 done):
  - imagery-shallow (1,027 MB, z10-17) merges NAIP 2025, NAIP 2021 and NOAA 2019 Keys in priority order
    (gapfill.merge_stores, store water-south-florida-aerial-q90.sqlite).
  - imagery-shallow-s2 (3.4 MB, z10-14) is the Sentinel-2 median composite.
  - Both are off by default; the Imagery preset shows them.
  - NAIP 2025 store: 6,986 blocks, 6,304 km2, 29.03 GB read.
  - Fill reads: 10.49 GB in all.
  - gapfill.holes: 0.1 km2 of 13,371 km2 uncovered, so the quad-footprint masks stand.
- Known cosmetic seams (recorded in D4; no fix planned unless the owner asks):
  - Sentinel-2 is darker than NAIP.
  - NAIP 2021 quad margins, about 200 m of real but pale imagery, rim the Sentinel-2 area. Visible in
    docs/screenshots/sf-z11-florida-bay-imgp.png.
- Full suite: 234 passed, 2 skipped (2026-11-30, after the pack build).
- iOS Find (Core/NameSearch.swift) and tap-to-inspect (Core/Inspect.swift) are written but NEVER COMPILED. The
  ios-build workflow checks them only after a push.
- No detached builds running. Free disk C: 375 GB.

## Facts worth knowing
- WebP encode costs about 0.45 s per 256 px tile in water.encode, so the z14-z10 pyramid of a large store takes
  about 20 minutes on one core with no log line until z14 is written. A silent log after the last block is normal.
- The decision 0019 amendment 1 text, the coverage doc and the manifest notes all name the source per area. When a
  newer edition of a source appears, follow docs/imagery-coverage-sf.md "When a newer edition appears".

## Owner questions (batched; ask at the start if the owner has not answered)
1. Push the 25 commits? Recommended: yes. This runs ios-build, which compiles Find and inspect, and Pages for the
   web Route mode. Default if unanswered: do not push (it sends data off the machine).
2. Decision 0019 and its amendment 1: accept? Claude never sets the status; it stays PROPOSED until the owner rules.
3. Optional: worth softening the Sentinel-2 / NAIP colour seams (for example a per-tile colour match of the S2
   composite to neighbouring NAIP)? Recommended: no, they are cosmetic. Default: leave them.

## Next tasks (each ends at a natural break with its check)
1. Wait for the owner's answers above. Nothing else is queued that does not depend on them, except task 4.
2. If pushed: watch the ios-build and viewer-pages workflows (no `gh`; the owner can report, or read
   github.com/pr9r77kvmb-eng/gisnav/actions with the web-fetch agent). Fix compile errors in NameSearch.swift and
   Inspect.swift. Check: green ios-build.
3. Route planning in the native app (O5; decision 0018 ACCEPTED): port viewer/routing.js and plan.js to Swift, reading
   routing/trails.json. Only after a green ios-build. Check: Swift unit tests whose expectations come from running the
   JS (as NameSearchTests did), plus a green ios-build.
4. QField: the owner copies data/work/qgis/<region>/ to the iPhone and reports (docs/qfield.md). Owner action.
5. O6 disk clean-up audit: only when the owner says so.

## Constraints that still apply
- Free only. Budget guard (ask before a single download over 20 GB, totals past the approved figures, or free disk
  under 150 GB). No pushes without the owner's OK. Pack contract changes need a PROPOSED decision. 0003 hazards
  visible at every zoom. Never set a decision status other than PROPOSED. Keep phase1-issues.md current.
- Viewer shell changes: add new files to SHELL in sw.js and run scripts/stamp_sw.py.
- Python writes on Windows: open(..., newline="\n") or the Edit tool; Path.write_text gives CRLF.
- SF imagery packaging: `GISNAV_OPTIONAL_LAYERS=imagery-shallow,imagery-shallow-s2 python -m gisnav build --region
  south-florida --layers imagery` (from src/). It never reads the network and refuses stores that are incomplete or
  older than the masks.

Follow the session-handoff rule in C:\Users\Pierre\Desktop\Claude\CLAUDE.md again: plan at 350k, target 400k, write
docs/handoff-phase1h.md at the target.
