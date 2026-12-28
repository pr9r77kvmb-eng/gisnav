# State (overwritten, never appended; history is in git)

Updated 2026-12-27. Reader: the owner and the next session. Current state only, at most 8 KB
(tests/test_state_size.py). Finished work goes in commit messages, not here.

## Where things stand
- Land use build 3 done (#1177, #1206; decision 0067 PROPOSED): Canyon Country 0.1.12, Sierra-Tahoe 0.1.8, Salish-Cascades 0.1.12, South Florida 0.1.30 in packs/_dist, all RELEASE READY, not released. (pg-run #1206, 2026-12-28)
- Release commands, limits, rule end dates: docs/research/2026-12-28-land-use-build-3.md. Ten Sierra-Tahoe forest orders end on 31 Dec 2026. (pg-run #1206, 2026-12-28)
- Bahamas 0.1.29 is built in packs/_dist, NOT released: `imagery-cbers` (real 2 m pictures, Acklins only, 297 km2); Exuma and Grand Bahama failed the spot check. The owner looks first; viewer entry on branch `release/bahamas-0.1.29`. (pg-run #1178, 2026-12-27)
- Note and release commands: docs/research/2026-12-27-imagery-cbers-build.md; decision 0068 PROPOSED; Mayaguana seam described there, not mended (item 88). (pg-run #1178, 2026-12-27)
- Land use builds 1b (#1184) and 1c (#1186) done: printed vehicle maps of Hebgen Lake, Gardiner, Bozeman, Livingston read in, Absaroka-Beartooth in the 2026 edition (no answer changed from 2025); PRINT READY: YES. (pg-run #1186, 2026-12-27)
- #1176 starts from `landuse-build1c/root/` (not 1b); keep `landuse-build1/root/data/raw/`. Note: docs/research/2026-12-27-land-use-build-1c.md. (pg-run #1186, 2026-12-27)
- Known failure, not land use: slow test `test_all_water_bbox_skips_terrain` (inland step, all-water box). (pg-run #1186, 2026-12-27)
- Viewer: Record keeps the screen awake by itself (#1183, decision 0012); a red box warns if the phone refuses. Not pushed yet. (pg-run #1183, 2026-12-27)
- iPhone test open: docs/iphone-setup.md H2. Unknown: Low Power Mode and Adaptive Power (docs/research/2026-12-27-record-keeps-screen-awake.md). (pg-run #1183, 2026-12-27)
- Land use build 1 of 3 (#1175): Greater Yellowstone roads and trails with today's answers, work build only; repair in code for all five packs, other four rebuilt in build 3. Decision 0065 PROPOSED. (pg-run #1175, 2026-12-27)
- Open: Big Cypress motor trails to check in build 3. See docs/research/2026-12-27-land-use-build-1.md. (pg-run #1175, 2026-12-27)
- Known errors in released packs: 3,271 km of closed tracks look open; horses "no" on park trails; motors "yes" from "N/A" (Salish 3,102 km, Sierra 353 km); state trust land and Bull Lake "Open to the public". (pg-run #1174, 2026-12-27)
- Bahamas 0.1.28 released and live, not checked on the iPhone: inferred depths from z6 (tiles/depth-sdb-overview.pmtiles, `python -m gisnav.sdb overview`); phones fetch 0.23 MB. Note: docs/research/2026-12-27-bahamas-0128-release.md. (pg-run #1160, 2026-12-27)
- Viewer: credits folded behind a 44 px "i" from the start and after a pack change (#1159). (2026-12-27)
- One short line shows for five seconds, then fades: OSM in all packs, UK MOD in the Bahamas (`SHOWN_CREDITS` in app.js; owner 2026-12-27).
- Licence reading per source: docs/research/2026-12-27-credits-folded.md. (pg-run #1159, 2026-12-27)
- Trap: in a fresh worktree `waterroute.depth_source` takes the older depth file without a word (file dates); no guard yet. (#1153)
- Coral heads (0064): marks in five areas and 14 big heads in north Exuma, 1 ft more water over them. They cost nothing on
  the owner's own lines and in charted channels (0050; owner 2026-12-27: no change).
- 17QPG (rules.sdb.hold_tiles), 17RPH and 17RPL stay blank; the rim west of Cay Sal stays blank (owner 2026-12-27: good enough). South Eleuthera and
  Cat Island cannot be checked with old charts.
- Depth warnings on: north Exuma, west of Cay Sal (0061). Depth corrections: curated/bahamas-depth-corrections.geojson, applied
  by every `sdb grid`. Boat check: `python -m gisnav.sdb boat`.
- Next pack: write sdb/manifest-part.json again and trace the bank connectors again.
- Whole-line highlight of trails, roads and tracks is live, not checked on the iPhone (0062). Pack format 0.2.3; a new land
  archive needs `python -m gisnav.search --lines <region>` until packs carry the rows.
- test_e2e all-water case fails on main too (inland tiny-osm.part.gpkg missing); the hourly tide test takes 14 to 25 min;
  the Miami - Florida Bay timing test sits at its 3 s limit while CFD runs.
- The step that installs packs on the box needs checking: 0.1.26 once went in with 4 of its 17 data files (restored). (pg-run #349, 2026-12-07)
- Packs: the viewer's packs.json (src/gisnav/viewer/packs.json) offers Bahamas 0.1.28, canyon-country 0.1.10,
  greater-yellowstone 0.1.14, salish-cascades 0.1.9, sierra-tahoe 0.1.6, south-florida 0.1.26, release data-2026.12.
- channelnet and reef build on Windows too (no fork start method needed).
- Salish: overlays switch under "Inferred features"; coastal imagery waits for the batch 2 push 2 rebuild (item 45).
- Bahamas router: decision 0055 (ACCEPTED for routing by the owner, 2026-12-07). The router always uses the kept traced
  channel pieces (plane 1 of routing/connectors.pmtiles, format v3) and reef zones (plane 2); motorboat routes that ride
  the reef front are searched again inside the reef. Route cases vs 0.1.24: 0055 "Whole bank" results. Weak points:
  at 5 ft the pack closes the Andros lagoon in two places; Staniel Cay -> George Town runs outside the reef; redundant
  pieces kept as links (item 41). Bank connectors (0054) are the fallback when the open search runs out (item 29).
- Rebuild rule: assemble ships connectors only with the raster they were traced from. After any routing-raster change
  run `python -m gisnav.connectors blocks --region bahamas --workers 2` (about 50 min) between `channels routing`
  and `build --layers assemble`.
- Known failing pack case (xfail, item 38): test_owner_bimini_andros_town_routes_along_the_owner_lines (212.2 km, no
  red, within 1.0 km of the Morgan's Bluff line, but found by the connector search).
- Water router (0053): Stop, Undo and Clear while a leg routes; 200 MB memory ceiling per leg. Not checked on the
  iPhone (item 4). Bench: scripts/waterroute_bench/run_ab.py.
- Viewer: inferred features decluttered (style only, 2026-12-07; report /data/runner/reports/gisnav-declutter/);
  compass rose under Route and on the Symbols page. Neither checked on the iPhone.
- South Florida satellite depths (0052 PROPOSED): jobs sf-sdb-refl .. sf-sdb-check queued; sf-sdb-layers .. sf-bundle
  held for the verdict table (task sf-sdb-verdicts) and owner items 19-25; sf-sdb-verify (read-only) runs before the
  release question.
- Salish-cascades 0.1.8: most of the remaining 15 % of the trail network is islands joined only by ferry (item 35).
- Jobs channels0121, pack0121 and bundle0121 (out/runner/jobs.json) are held and superseded by 0122: never release.
- Unattended work: pg-run on the box (queue.db). docs/status/task_queue.yaml is not maintained. Tasks run by pg-run
  do not edit this file or the owner queue (CLAUDE.md).

## Tests
- Per code commit: `python -m pytest -q -m "not slow" -p no:warnings` (about 3 min). Full: `python -m pytest -q`.
- Environment: the conda env `gisnav`. Laptop, Git Bash: `source scripts/env.sh`, then
  `export PYTHONPATH="$(cygpath -w "$PWD/src")"`. The repo's .venv has no numpy: do not use it.
- Viewer: tests/test_viewer.py, test_glossary.py (`python -m gisnav.glossary` regenerates glossary.json);
  `python scripts/stamp_sw.py` after any viewer file change. The preview server lists viewer files at start:
  restart it after adding a file.
- Viewer test waits: `wait_ready` passes at once if `body.dataset.ready` is still '1' from an earlier load; clear it
  before an action that reloads the pack.
- Route cases: tests/test_waterroute_bottom_cases.py (data/work/bahamas/waterroute/depth-bottom.pmtiles), owner
  cases on the pack tests/test_waterroute_owner_route_cases.py; search and memory tests/test_waterroute_memory_js.py.

## Owner queue
Open items: docs/status/owner_items.md (rendered from docs/status/owner_queue.yaml by the shared runner; edit the
YAML). Closed items: docs/status/archive/owner_queue-closed.yaml.
