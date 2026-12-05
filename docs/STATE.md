# State (overwritten, never appended; history is in git)

Updated 2026-12-04. Reader: the owner and the next session.

## Where things stand
- Router work from the 2026-12-04 handoff is done (decision 0051 PROPOSED, owner answers recorded, items 1-6):
  routing-only satellite rasters (17RPJ Bimini, 17RQL), the owner-validated 17RQK gate, loose band-1 pixels less 2 ft,
  the 0 ft band floor lifting the 250 m rule, GEBCO deep water between the banks; east Andros routes draw above the
  imagery (b9ff50e).
- Owner lines: one line per long passage (55e4c16): router lines kept for Cat Cay and Gun Cay - Bimini and Bimini -
  Chub Cay, the AIS line for West End - Great Sale. Haulover Inlet - Bimini and - West End passages in both packs, with
  magnetic courses each way on the label (curated/passages.geojson).
- Viewer: compass rose under Route (clear, red circle, chevron = chart north, swinging needle; works offline; WMM2025
  table) and first on the Symbols page (69e7225, 69670b3, 03b5b24).
- Route case Cat Cay - Bimini: bounded by the owner's own line (49.2 km) since 7943537 (owner).
- Bimini - Chub Cay dog leg fixed (docs/bimini-chub-dog-leg.md): rt-bimini-chub-bank rebuilt on the owner's red line;
  route case tests/test_waterroute_owner_route_cases.py. Local pack Bahamas 0.1.22 (channels rebuilt), not bundled or released.
- Releases: see the release commits after this file's date; South Florida 0.1.26 (passages) and Bahamas 0.1.21 (0051
  rebuild, jobs sdbgrid0122 .. bundle0122) on data-2026.12. Jobs pack0121, bundle0121 and channels0121 are held and
  superseded by 0122: do not release them.
- Merged and done: bahamas-sdb, Phase 5 code and pilot (0040), owner items 1, 5, 6, 11, 12.
- Worktrees: `.claude/worktrees/bahamas-sdb`, `../OFFLINE GIS NAV.worktrees/phase5-code` and `rebaseline-bahamas-cases`
  are merged (cleanup candidates: ask the owner before removing); `verify-bahamas-0117` is unmerged and superseded.
- Decisions 0037-0051 are PROPOSED (owner answers recorded in several); next free number 0052.
- Unattended work runs through the shared runner (`../RUNNER`, 0037); queues in `docs/status/`.

## Tests
- Per code commit: `python -m pytest -q -m "not slow" -p no:warnings` (about 3 min). Full: `python -m pytest -q`.
- Environment: the conda env `gisnav` (`C:/Users/Pierre/miniforge3/envs/gisnav`); in Git Bash `source scripts/env.sh`,
  then `export PYTHONPATH="$(cygpath -w "$PWD/src")"`. The repo's .venv has no numpy: do not use it.
- Viewer: tests/test_viewer.py, test_glossary.py (`python -m gisnav.glossary` regenerates glossary.json),
  `python scripts/stamp_sw.py` after any viewer file change. The preview server lists viewer files at start: restart
  it after adding a file.
- Viewer test waits: `wait_ready` passes at once if `body.dataset.ready` is still '1' from an earlier load; clear it
  before an action that reloads the pack (B11, 2026-12-04: the app-update test reloaded mid-Open, so Linux WebKit
  aborted the in-flight OPFS read with NotReadableError, 1 run in 3).
- Real-raster route cases: tests/test_waterroute_bottom_cases.py (data/work/bahamas/waterroute/depth-bottom.pmtiles); owner route cases on the pack: tests/test_waterroute_owner_route_cases.py.

## Owner queue
Source `docs/status/owner_queue.yaml`; the block is rendered by the shared runner.
<!-- owner_queue:begin -->
<!-- Generated from docs/status/owner_queue.yaml by the shared runner (nightrunner.render); edit the YAML. -->
2. 2026-12-01 Releases: a new pack or pack version needs bundle, release-index with a new tag, the owner's upload, a packs.json commit and a push (docs/release-packs.md). Every release step after the commit is the owner's. Default: nothing is uploaded or pushed; new bundles wait in packs/_dist. Recommended: release when a pack changes, as data-YYYY.MM
4. 2026-12-01 iPhone test: the new UI (Menu, Find, Route), the rebuilt packs, a Get packs online download (after the hosting steps), and the Phase 3 packs with imagery on Lake Powell and Emerald Bay. Default: untested on the phone; desktop tests only. Recommended: owner tests on the phone and reports issues here
7. 2026-12-01 State agency access points: none found for UT, AZ, CA or NV (0028 Consequences). Default: left open; revisit when a state publishes a free layer. Recommended: leave open
Default taken / closed:
1. 2026-12-01 Land layer tiling loss: the land layer uses the GDAL MVT writer with its default buffer and unoriented polygons, so OSM land cover may lose parts the way vegetation did (0030). Queue a check and, if needed, the fix? Default: a screening task runs a coverage test like the one in 0030; if it shows a loss, the same fix (orient the polygons, BUFFER 0 for fills) goes in with packs rebuilt only on the owner's release. Recommended: queue the check and fix (no pack rebuild without the owner) Closed 2026-12-02: coverage check found no loss, no 0030 fix (26ebed0).
3. 2026-12-01 Great Bahama Bank depth from imagery (0027 ruling): own SDB from Sentinel-2 calibrated with NASA ICESat-2 ATL24 (free Earthdata login: the owner signs up). Work is in progress on branch bahamas-sdb (worktree .claude/worktrees/bahamas-sdb, decisions 0032-0036, its own handoff docs/handoff-bahamas-sdb.md), not on main; that worktree has uncommitted changes. Default: the bahamas-sdb branch carries this; main is unchanged until the owner merges it. Recommended: finish on bahamas-sdb, then merge into main by the owner's word Closed: bahamas-sdb merged into main; Bahamas SDB shipped in 0.1.x packs.
5. 2026-12-01 Sevier Lake playa: the dry playa (119 km2) is counted as a lake and imaged, about 15 % of the canyon-country imagery area. Drop NHD lakes with ftype playa or intermittent? Default: a screening task measures the km2 removed in canyon-country and checks that greater-yellowstone's lake list is unchanged; imagery is rebuilt only if it saves more than 50 MB. Recommended: measure first, then drop if it saves more than 50 MB Closed 2026-12-02: the filter saves 38 MB, under the 50 MB bar, so no filter (54ed4d2).
6. 2026-12-01 Lake Tahoe RESARE (40 CFR 140) no-discharge zone draws magenta seams along the ENC cell edges (chart-correct). Dissolve RESARE across cells? Default: a screening task dissolves it; acceptance: st-z11-lake-tahoe-boat shows no seam lines and the SF and Bahamas marine tiles are unchanged. Recommended: dissolve across cells Closed 2026-12-02: RESARE dissolved across ENC cell edges (2a87d48).
8. 2026-12-01 Phase 5 (salish-cascades) has not started. It needs the WA NWI geodatabase (size not yet checked against the budget guard) and a vegetation fallback outside CONUS. Default: Phase 5 starts after bahamas-sdb is merged, as an interactive session (it needs a PROPOSED decision and a pilot); downloads over the budget guard come back here first. Recommended: start after bahamas-sdb merges Closed: Phase 5 started; decision 0040 PROPOSED, owner 2026-12-04 'Accept all defaults'; pilot d39e725.
9. 2026-12-03 runner: task phase5-code (Phase 5: implement decision 0040 for salish-cascades (mask, Canada cut, nochart water, vegetation fallback)) failed after 1 attempt(s): session reported ...st]` (33.085 vs 32.904 + 0.1 km red). It fails the same way on main 04dc201 code against the current Bahamas pack (`depth.pmtiles` rebuilt 2026-12-03 17:31) and is unrelated to this branch; fix or re-baseline that case, then merge `task/phase5-code`.. Branch task/phase5-code kept; resume: `claude --resume f68a9008-e0aa-473d-966e-906cf8618dd1` in ../OFFLINE GIS NAV.worktrees/phase5-code. Default: the task stays failed and its dependents wait; nothing merged. Recommended: read the branch and session, fix the cause or the brief, then set the task back to pending. Closed: task/phase5-code merged (f6f3e21).
10. 2026-12-04 runner: task verify-bahamas-0117 (Independent check of the rebuilt Bahamas 0.1.17 pack before the owner releases it (0049 owner direction, 0050)) failed after 2 attempt(s): session reported ...cases_unchanged`). Decide on Calabash (default: add a depth to `rt-calabash-cay` and rebuild from depthconf0117) and whether to re-baseline the three cases on the 0.1.17 numbers (default: yes, same limits); details are in `out/verify-0117/report.md`.. Branch task/verify-bahamas-0117 kept; resume: `claude --resume 835298e7-a18c-4227-815e-cd0692292ef4` in ../OFFLINE GIS NAV.worktrees/verify-bahamas-0117. Default: the task stays failed and its dependents wait; nothing merged. Recommended: read the branch and session, fix the cause or the brief, then set the task back to pending. Closed: superseded by Bahamas 0.1.18 / 0.1.19 and the Calabash bound (item 11).
11. 2026-12-04 runner: task rebaseline-bahamas-cases (Re-baseline the Bahamas route cases on the rebuilt 0.1.18 rasters (owner accepted the verify-0117 defaults)) failed after 1 attempt(s): session reported BLOCKED: `test_calabash_cay_routes_over_the_sand_flat` fails on the 0.1.18 rasters (2.685 km against the 2.637 km limit). The brief says not to loosen it, so the acceptance check cannot pass until the owner decides.. Branch task/rebaseline-bahamas-cases kept; resume: `claude --resume fb3add14-00b7-4f85-a185-494ab30381b0` in ../OFFLINE GIS NAV.worktrees/rebaseline-bahamas-cases. Default: the task stays failed and its dependents wait; nothing merged. Recommended: read the branch and session, fix the cause or the brief, then set the task back to pending. Owner 2026-12-04: Calabash length bound +15 % -> +21 %; the hard-off route passes inside the reef line within the depth rule (0050). Merged and pushed.
12. 2026-12-04 Router and inferred depth (owner 2026-12-04: use inferred data where no other data is close by or the other data looks prohibitively bad; where AIS data exists default to its route, improving it only with a deeper point within 50 m). Questions: (a) MGRS tile 17RPJ (Bimini, all west of -79.03) failed the 0032 display check but passed its routing gate (false-open <= 0.09 % at 1-3 ft): may it give routing-only depths (not drawn)? (b) where the routable mask (band 3) is off but the displayed estimate exists, route on the estimate less 2.0 ft, always flagged? (c) the Bimini - Chub Cay merge (3c7e28c, average of two lines): redo it as the AIS line moved only to deeper points within 50 m? Also (owner, same day, screen recording): east Andros has the same unusable satellite depth; the router should link the two points through the deepest sections and draw the too-shallow parts red (handoff task 2b). Default: (a) no until the owner says yes (it changes a pass/fail criterion); (b) yes, 2.0 ft, flagged; (c) yes, the later message wins. Nothing is pushed until the router work is done (owner). Recommended: defaults, plus yes to (a) for routing only, flagged as satellite Closed 2026-12-04 (owner, chat): (a) yes, routing only; (b) yes, 2 ft, flagged; (c) the router line kept (similar unknowns on the bank: pick the router); then applied to every long passage (West End - Great Sale keeps the AIS line: the router line had 48 km under 8 ft). Little Bahama Bank validated on screenshots: 17RQL routing-only, 17RQK routes as through its gate (0051 item 6). East Andros: a drawing-order fix (b9ff50e).
<!-- owner_queue:end -->
