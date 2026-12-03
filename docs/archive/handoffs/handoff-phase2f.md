Model: Opus (or Fable), effort high: next work is 0027 step 2 (pipeline + numerics) and owner rulings on the pilot; the imagery resume is routine and can go to a Sonnet subagent.

# Handoff / morning recap: Phase 2 Bahamas, night of 2026-11-30

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). Phase 2 builds the Bahamas pack under decisions
0020-0026 (ACCEPTED) and the water-routing design 0027 (ACCEPTED, step 1 pilot first). Phase 1 is still open: nothing
may change the south-florida or greater-yellowstone packs; shared modules change only backward-compatibly.

Read first: CLAUDE.md (both levels), this file, docs/water-routing-pilot.md (needs owner rulings), decisions 0026 and
0027, docs/handoff-phase2e.md (previous queue).

## Owner rulings 2026-11-30 (late evening)
- 0026 accepted; licence line "copies are not official NOAA ENC" kept (manifest metadata).
- 0027 accepted; step 1 pilot first, its figures to the owner before step 2.
- Ownership preset: hide it where a region has no ownership data.
- iPhone test of the Bahamas pack: waits for the latest version (this night's rebuild).
- Overnight: work autonomously, decide where possible, leave this recap.

## Done tonight (verified; commits on phase2-bahamas)
- c748150 POI verdicts applied: `python -m gisnav.review_bahamas apply` (validated, all-or-nothing, rerunnable from
  data/work/bahamas/research/poi-verified.pre-review.geojson). 120 verdicts: keep 63, verified 11, move 22,
  redraw 11, demote 13, drop 0; 416 features before and after.
- aa8638c 0026 / 0027 status ACCEPTED (status lines + INDEX), as recorded owner rulings.
- a0ff21f Style: a group none of whose layers can draw (source-layer missing from the manifest's vector_layers) is
  left out with its presets. Bahamas: Ownership and boundaries gone. SF 0.1.16 and GY 0.1.11 styles recomposed
  byte-identical (checked). A per-layer rule was tried and rejected: it changed the SF style.
- d20d5b8 Bahamas marine layer (0026): 16 fixed cells, clip to marine_clip, LNDARE/COALNE out of tiles, source entry
  with DOI attribution, licence and survey note. marine.pmtiles 7.24 MB (0026 estimated ~1.3 MB; 26,691 soundings
  dominate z14). Pack bahamas 0.1.1: 6 layers, 1,022.0 MB; presets boating, hiking, imagery; search 843 names.
  0003 hazard test passes for the Bahamas at z4-14; every tiling feature lies in marine_clip.
- 4568fd0 Bahamas footer attribution: regions.yaml rules.attribution replaces the fragments' SF/GY text (land
  credited US agencies; ENC said public domain). Takes effect at the next assembly.
- 0027 step 1 pilot: 99a6565, 823062c, 3b67c7e, 437aca1. Figures and the owner questions are in
  docs/water-routing-pilot.md. Short: SF depth raster 4.37 MB; 0 of 1,000 points deeper than the chart; area loss
  <= 0.33 %; laptop WebKit 0.05-1.9 s per leg; main finding: 0-6 ft depth areas close most of Biscayne Bay.
- 0026 one-off ENC vs OSM coast check (Bahamas marine-full.gpkg COALNE vs mask land): band 5 median 4 m (p90 11 m),
  band 4 median 16 m (p90 122 m), band 3 median 172 m; US3FL1BH charts 176 km2 of west Andros marsh/flats as land
  where OSM has water. No action: OSM land stays the mask; there are simply no ENC depths over those flats.

- 21bfc3b Pack bahamas 0.1.2 assembled (attribution fix in) and screenshotted: docs/screenshots/bs-*.png, 0 console
  errors in 4 views (Chromium, scripts/screenshots.py). This is the version to open on the iPhone.
- 6ae3208 Independent verifier (fresh subagent, own PMTiles reader, raw .000 cells) confirms the pilot: 2,997 points,
  98.7 % equal, 0 deeper; NOAA truncation confirmed on 165 cells. Found the Black Point entrance charted only as a
  line of soundings (option D in the pilot note).
- Full pytest at 21bfc3b: 282 passed, 2 skipped (was 263 / 3).

## Stopped: priority-class rebuild (needs the owner's word to restart)
The rebuild from the reviewed POIs (started 21:38) was killed at about 56 min by Claude Code's low-memory guard while
other sessions ran (the guard, not the job; free RAM was 42.6 GB again at 22:40). The guard's rule is not to restart
such a job unasked, so it waits. Nothing was half-written: classes.gpkg is byte-identical to classes.pre-review.gpkg
(the build writes a temp file and swaps it in). poi-verified.geojson already holds the applied verdicts. To restart
(about 68 min; run it when no other heavy session is running):

    . scripts/env.sh; export PYTHONPATH=src
    python -c "import geopandas as gpd; from gisnav import paths, priority as P; print(P.build(gpd.read_file(paths.DATA/'work'/'bahamas'/'research'/'poi-verified.geojson')))"
    python -m gisnav.estimate_bahamas areas && python -m gisnav.estimate_bahamas

Compare classes-stats.json / estimate.json / areas.json with the *.pre-review.json copies (P1 688.4, P2 10,067.3,
P3 31,225.5, P4 52,643.0 km2 before).

## Decisions taken by Claude overnight (reversible; say if you disagree)
- Ownership hiding done generically (drawable groups), not by region flag.
- Bahamas footer text: land "(c) OpenStreetMap contributors (ODbL)"; marine "Chart data: NOAA Office of Coast Survey
  ENC, doi:10.25923/jyyk-j845 (copies are not official NOAA ENC)".
- Routing feet rule: NOAA truncates feet to 0.1 m, so 3.6 m = 12 ft for routing (waterroute.charted_ft).
- 0027 step 2 not started: the decision itself says the pilot figures go to the owner first.
- Branch tangle left as is: a Phase 3 session checked out `phase3` in this tree at 22:21; commit cca1a0d
  (docs/phase3-options.md) is now on phase2-bahamas and 99a6565 (waterroute pilot) is also on phase3. Nothing lost;
  tidy at merge time. That session now uses .claude/worktrees/phase3.

## Questions for the owner (recommended default first)
1. 0027 step 2 on the pilot figures: go (recommended) / wait.
2. 0-6 ft depth areas: A now, B (red least-shallow fallback) later (recommended) / B from the start / A only.
3. Step 2 budgets: pack file < 10 MB per region; 95 % of legs < 2 s in laptop WebKit; iPhone check by the owner.
4. Phase 1 chart labels: marine.symbols.ft shows NOAA-truncated depths 1 ft shoal (3.6 m as 11 ft for a charted
   12 ft; 5.4 m as 17 for 18; 4.5 m as 14 for 15) on every SF sounding and depth label. Fix it (changes SF marine
   tiles, new SF pack version) / leave. Recommended: fix.
5. iPhone: open Bahamas once the rebuilt version is assembled (below) and report.

## Next tasks (each ends with its check)
1. Owner: say go for the class rebuild (above). Check: classes-stats.json written; areas against the pre-review
   figures; estimate.json total against the 2026-11-30 figure (imagery to build 740.0 MB, range 565-1,191).
2. Imagery after 1 (handoff 2d task 1): `B.remask(dry_run=True)` first and report the stale block counts; then
   `B.remask()`, resume `build_s2` / `build_noaa` (they resume; network reads, check the 20 GB guard figure the plan
   prints), `B.package()`, re-assemble with GISNAV_OPTIONAL_LAYERS=imagery-s2,imagery-noaa,imagery-noaa-detail.
   Check: package() succeeds; layer sizes vs pack 0.1.2 (imagery 998.7 MB); screenshots again. Routine: a Sonnet
   subagent can run it.
3. Owner rulings on docs/water-routing-pilot.md, then 0027 step 2 (gisnav.waterroute full SF build into the pack as
   routing/depth.pmtiles, manifest entry, pack-format.md section; tests per 0027). Explain the 10 unexplained
   blocked points first (verifier report). Check: 0027 step 2 tests; file < 10 MB.
4. If the owner says fix: marine.symbols.ft truncation rule (use waterroute.charted_ft's rule), rebuild SF marine,
   new SF pack version, SF screenshots before/after. Check: labels at known 12 / 15 / 18 ft soundings.
5. Optional: Maxar Melissa 2025 as a separate off-by-default layer. Scoping (research subagent 2026-11-30, read-only;
   unverified items marked): event `Hurricane-Melissa-Oct-2025` in https://maxar-opendata.s3.amazonaws.com/events/
   catalog.json, anonymous HTTPS. Event licence CC-BY-NC-4.0, but each acquisition collection says "proprietary":
   check the program terms (registry.opendata.aws/maxar-open-data) before building. Bahamas items found are all
   post-event 2025-11-04, WV02 about 0.83 m (one tile opened, 0 % cloud): 103001011D87AB00 (-73.060..-72.755,
   21.916..22.781, 149 tiles; only the far-west edge of Mayaguana is past -73.06, so west Mayaguana is mostly NOT
   covered by it), 103001011D8CE400 (-72.786..-72.497), 103001011D464F00 (-72.268..-71.994); six more bboxes not
   opened (some may be Turks and Caicos, one reaches -75.01). ARD COG tiles in EPSG:32618 (visual, ms, pan); no byte
   sizes known. Coverage stops near 22.78 N (inferred). Next step if wanted: open the remaining collections, HEAD the
   visual COGs for sizes, intersect with the P1-P3 classes.

## Morning summary (for the owner)
- Bahamas pack 0.1.2 is ready to open on the iPhone (python -m gisnav serve): ENC charts on Cay Sal and Bimini,
  boating preset, no empty Ownership preset, correct footer credits. Imagery still from the old classes.
- Water routing pilot: size is no issue (4.4 MB for all of SF); the router never shows water deeper than the chart;
  but NOAA charts much of Biscayne Bay as "0-6 ft", so at any slider value most marinas there are unreachable.
  Three questions in docs/water-routing-pilot.md.
- Found a 1 ft labelling error in the SF chart (12 ft shown as 11, etc.); fix waits for you.
- The class rebuild was stopped by a memory guard; say go and it runs again (68 min).

Follow the session-handoff rule in CLAUDE.md again: plan from 350k, target 400k, ceiling 500k. A compacted history
counts as over the target.
