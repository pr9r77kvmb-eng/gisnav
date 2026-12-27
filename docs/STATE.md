# State (overwritten, never appended; history is in git)

Updated 2026-12-26. Reader: the owner and the next session. Current state only, at most 8 KB
(tests/test_state_size.py). Finished work goes in commit messages, not here.

## Where things stand
- Coral heads (#1140): 5 areas pass, 54,047 marks as work files (coralheads-1140/out/marks-map.csv, note section 7 for the next pack); 0064 PROPOSED. Whole-batch depth check: IMPROVEMENT YES. (pg-run #1140, 2026-12-26)
- Next pack: write sdb/manifest-part.json again and trace the bank connectors again. (pg-run #1140, 2026-12-26)
- Coral heads from pictures: north Exuma FAILED its test (28 % false marks, limit 25; 95 % found). Nothing on map or routes; yellow warning stays; one more try queued (item 72). (pg-run #1121, 2026-12-26)
- Decision 0064 PROPOSED; note 2026-12-26-bahamas-coral-heads.md; data work/bahamas/coralheads-1121. (pg-run #1121, 2026-12-26)
- Newest Bahamas layer: data/work/bahamas/fixes-1120 (replaces newlayer-1111; decision 0063). Not packed. (pg-run #1120, 2026-12-26)
- IMPROVEMENT NO only until the owner decides on the laser pass west of Andros (item 70); no patch open elsewhere. (pg-run #1120, 2026-12-26)
- 17QNG refitted to laser + NOAA lidar soundings, 1 km rim/shoal strip blank; 17QPG and 17RPH stay blank. (pg-run #1120, 2026-12-26)
- Build steps for 0.1.27: 2026-12-25-bahamas-batch-second-opinion.md s. 7; note 2026-12-26-bahamas-fixes.md. (pg-run #1120, 2026-12-26)
- TCarta wording settled (item 62): approved sentence in source entry, layer description, map footer. (pg-run #1131, 2026-12-26)
- Marine routing disclaimer in the route panel (water only) and Symbols page; the one exception to 0013. (pg-run #1131, 2026-12-26)
- Before the Bahamas pack: write sdb/manifest-part.json again with code that includes #1131. (pg-run #1131, 2026-12-26)
- Depth warnings on: north Exuma, west of Cay Sal (0061). Thomas warning failed its test, off. (pg-run #1085, 2026-12-26)
- Note and build steps: 2026-12-25-bahamas-batch-second-opinion.md, sections 1, 5, 7. (pg-run #1085, 2026-12-26)
- Old-chart check done (#1084), no depth changed; verdicts: data/work/bahamas/oldcharts-1084/out/certainty-verdicts.geojson. (pg-run #1084, 2026-12-26)
- 17QPG, 17RPH, 17RPL stay blank. South Eleuthera and Cat Island not checkable with old charts. (pg-run #1084, 2026-12-26)
- Bahamas new depth layer built and checked, not packed (#1111, decision 0059 ACCEPTED): TCarta + Thomas as inputs, 17RPJ drawn at 20 m. (pg-run #1111, 2026-12-26)
- Depth corrections are a tracked list: curated/bahamas-depth-corrections.geojson, applied by every `sdb grid`. (pg-run #1111, 2026-12-26)
- New list rules.sdb.hold_tiles keeps 17QPG blank although its own score passes (0058 items 8-10). (pg-run #1100, 2026-12-25)
- Whole-line highlight for trails, roads and tracks (search and tap) is published alone (GitHub head 0a15f7f, 2026-12-25), not checked on the iPhone (#1107, decision 0062 ACCEPTED); all else on main since 12-07 push 2 is not. Pictures: /data/runner/reports/gisnav-highlight/. (pg-run #1107, 2026-12-25)
- Pack format 0.2.3; a new land archive needs `python -m gisnav.search --lines <region>` until packs carry the rows. (pg-run #1107, 2026-12-25)
- test_e2e all-water case fails on main too (inland tiny-osm.part.gpkg missing); the hourly tide test ran over 25 min. (pg-run #1107, 2026-12-25)
- Bahamas steps 6 and 2 built, not packed (#1082, decision 0058): 17RQL drawn (2,348 km2), 18RVN drawn and routed (730 km2), other tiles identical. (pg-run #1082, 2026-12-25)
- Boat check is standing: `python -m gisnav.sdb boat`. (pg-run #1082, 2026-12-25)
- Next Bahamas assemble copies them in from data/work/bahamas. Note: docs/research/2026-12-25-bahamas-batch-tide-lights-rocks.md. (pg-run #1081, 2026-12-25)
- Miami - Florida Bay timing test sits at its 3 s limit while CFD runs, on main too. (pg-run #1081, 2026-12-25)
- The step that installs packs on the box needs checking: 0.1.26 once went in with 4 of its 17 data files (restored). (pg-run #349, 2026-12-07)
- Packs: the viewer's packs.json (src/gisnav/viewer/packs.json) offers Bahamas 0.1.26, canyon-country 0.1.10,
  greater-yellowstone 0.1.14, salish-cascades 0.1.9, sierra-tahoe 0.1.6, south-florida 0.1.26, release data-2026.12.
  Bahamas 0.1.26 (owner's South Bight lines own-andros-south-bight-*, 6 lines, no depth; built on the laptop during
  the box RAM swap) is in packs/_dist/bahamas-0.1.26 (1,547,018,240 B, sha256 b5039580...94803a). Driggs Hill ->
  open water west: 35 of 46 km on the owner lines, red about 0.4 km more than 0.1.25 (no depth, item 43); Bimini,
  Chub Cay and Morgan's Bluff cases identical to 0.1.25. 0.1.25's tree: data/work/bahamas/packs-prev/bahamas-0.1.25.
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
