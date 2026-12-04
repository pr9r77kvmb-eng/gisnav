# State (overwritten, never appended; history is in git)

Updated 2026-12-02. Reader: the owner and the next session.

## Where things stand
- On `main`: Phases 1-4 and the owner changes of 2026-12-01. Decisions 0028, 0029 and 0030
  are ACCEPTED. Release data-2026.12 is live: five packs (south-florida, greater-yellowstone,
  canyon-country, sierra-tahoe, bahamas), served through the Worker. The viewer's packs.json
  lists them.
- On branch `bahamas-sdb` (worktree `.claude/worktrees/bahamas-sdb`, not merged): Bahamas
  SDB and composite imagery, decisions 0032-0036, and the owner rulings of 2026-12-02. That
  worktree has uncommitted work. Its brief is `docs/handoff-bahamas-sdb.md` on that branch.
- Phase 5 (salish-cascades) has not started. Its brief, still current, is
  `docs/archive/handoffs/handoff-phase5.md`.
- Unattended work runs through the shared runner (`../RUNNER`, decision 0037 PROPOSED).
  The queues are in `docs/status/`, the config is `.claude/runner.yaml`, and the owner
  queue is below.
- Old handoff prompts are in `docs/archive/handoffs/`. New ones go to
  `docs/handoffs/YYYY-MM-DD-topic.md`.

## Tests
- Per code commit: `python -m pytest -q -m "not slow"` (about 2 min). Full suite:
  `python -m pytest -q` (about 10 min).
- Environment (Git Bash): `. scripts/env.sh`, then
  `export PYTHONPATH="$(cygpath -w "$PWD/src")"`. Keep the quotes.

## Owner queue
Source `docs/status/owner_queue.yaml`; the block is rendered by the shared runner.
<!-- owner_queue:begin -->
<!-- Generated from docs/status/owner_queue.yaml by the shared runner (nightrunner.render); edit the YAML. -->
2. 2026-12-01 Releases: a new pack or pack version needs bundle, release-index with a new tag, the owner's upload, a packs.json commit and a push (docs/release-packs.md). Every release step after the commit is the owner's. Default: nothing is uploaded or pushed; new bundles wait in packs/_dist. Recommended: release when a pack changes, as data-YYYY.MM
3. 2026-12-01 Great Bahama Bank depth from imagery (0027 ruling): own SDB from Sentinel-2 calibrated with NASA ICESat-2 ATL24 (free Earthdata login: the owner signs up). Work is in progress on branch bahamas-sdb (worktree .claude/worktrees/bahamas-sdb, decisions 0032-0036, its own handoff docs/handoff-bahamas-sdb.md), not on main; that worktree has uncommitted changes. Default: the bahamas-sdb branch carries this; main is unchanged until the owner merges it. Recommended: finish on bahamas-sdb, then merge into main by the owner's word Status: owner rulings of 2026-12-02 are recorded on branch bahamas-sdb (0032, 0033, 0034, 0035, 0036).
8. 2026-12-01 Phase 5 (salish-cascades) has not started. It needs the WA NWI geodatabase (size not yet checked against the budget guard) and a vegetation fallback outside CONUS. Default: Phase 5 starts after bahamas-sdb is merged, as an interactive session (it needs a PROPOSED decision and a pilot); downloads over the budget guard come back here first. Recommended: start after bahamas-sdb merges
9. 2026-12-03 runner: task phase5-code (Phase 5: implement decision 0040 for salish-cascades (mask, Canada cut, nochart water, vegetation fallback)) failed after 1 attempt(s): session reported ...st]` (33.085 vs 32.904 + 0.1 km red). It fails the same way on main 04dc201 code against the current Bahamas pack (`depth.pmtiles` rebuilt 2026-12-03 17:31) and is unrelated to this branch; fix or re-baseline that case, then merge `task/phase5-code`.. Branch task/phase5-code kept; resume: `claude --resume f68a9008-e0aa-473d-966e-906cf8618dd1` in ../OFFLINE GIS NAV.worktrees/phase5-code. Default: the task stays failed and its dependents wait; nothing merged. Recommended: read the branch and session, fix the cause or the brief, then set the task back to pending.
10. 2026-12-04 runner: task verify-bahamas-0117 (Independent check of the rebuilt Bahamas 0.1.17 pack before the owner releases it (0049 owner direction, 0050)) failed after 2 attempt(s): session reported ...cases_unchanged`). Decide on Calabash (default: add a depth to `rt-calabash-cay` and rebuild from depthconf0117) and whether to re-baseline the three cases on the 0.1.17 numbers (default: yes, same limits); details are in `out/verify-0117/report.md`.. Branch task/verify-bahamas-0117 kept; resume: `claude --resume 835298e7-a18c-4227-815e-cd0692292ef4` in ../OFFLINE GIS NAV.worktrees/verify-bahamas-0117. Default: the task stays failed and its dependents wait; nothing merged. Recommended: read the branch and session, fix the cause or the brief, then set the task back to pending.
1. 2026-12-01 Land layer tiling loss: the land layer uses the GDAL MVT writer with its default buffer and unoriented polygons, so OSM land cover may lose parts the way vegetation did (0030). Queue a check and, if needed, the fix? Default: a screening task runs a coverage test like the one in 0030; if it shows a loss, the same fix (orient the polygons, BUFFER 0 for fills) goes in with packs rebuilt only on the owner's release. Recommended: queue the check and fix (no pack rebuild without the owner)
4. 2026-12-01 iPhone test: the new UI (Menu, Find, Route), the rebuilt packs, a Get packs online download (after the hosting steps), and the Phase 3 packs with imagery on Lake Powell and Emerald Bay. Default: untested on the phone; desktop tests only. Recommended: owner tests on the phone and reports issues here
5. 2026-12-01 Sevier Lake playa: the dry playa (119 km2) is counted as a lake and imaged, about 15 % of the canyon-country imagery area. Drop NHD lakes with ftype playa or intermittent? Default: a screening task measures the km2 removed in canyon-country and checks that greater-yellowstone's lake list is unchanged; imagery is rebuilt only if it saves more than 50 MB. Recommended: measure first, then drop if it saves more than 50 MB
6. 2026-12-01 Lake Tahoe RESARE (40 CFR 140) no-discharge zone draws magenta seams along the ENC cell edges (chart-correct). Dissolve RESARE across cells? Default: a screening task dissolves it; acceptance: st-z11-lake-tahoe-boat shows no seam lines and the SF and Bahamas marine tiles are unchanged. Recommended: dissolve across cells
7. 2026-12-01 State agency access points: none found for UT, AZ, CA or NV (0028 Consequences). Default: left open; revisit when a state publishes a free layer. Recommended: leave open
Default taken / closed:
11. 2026-12-04 runner: task rebaseline-bahamas-cases (Re-baseline the Bahamas route cases on the rebuilt 0.1.18 rasters (owner accepted the verify-0117 defaults)) failed after 1 attempt(s): session reported BLOCKED: `test_calabash_cay_routes_over_the_sand_flat` fails on the 0.1.18 rasters (2.685 km against the 2.637 km limit). The brief says not to loosen it, so the acceptance check cannot pass until the owner decides.. Branch task/rebaseline-bahamas-cases kept; resume: `claude --resume fb3add14-00b7-4f85-a185-494ab30381b0` in ../OFFLINE GIS NAV.worktrees/rebaseline-bahamas-cases. Default: the task stays failed and its dependents wait; nothing merged. Recommended: read the branch and session, fix the cause or the brief, then set the task back to pending. Owner 2026-12-04: Calabash length bound +15 % -> +21 %; the hard-off route passes inside the reef line within the depth rule (0050). Merged and pushed.
<!-- owner_queue:end -->
