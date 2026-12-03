Model: Opus (or Fable), effort high: next work is 0027 steps 4-5 (tides: NOAA predictions, interpolation, numerics) and step 7 (Bahamas datum review); routine imagery checks can go to a Sonnet subagent.

# Handoff: Phase 2 Bahamas + 0027 water routing, 2026-12-01

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). Phase 2 builds the Bahamas pack (decisions
0020-0026) and water route planning (0027, ACCEPTED; amendment 1 PROPOSED). Phase 1 packs change only on owner
rulings; shared modules change only backward-compatibly.

Read first: CLAUDE.md (both levels), this file, docs/decisions/0027-water-route-planning.md (incl. amendment 1),
docs/water-routing-pilot.md (all routing figures), docs/pack-format.md section 1 (routing/depth.pmtiles).

## Owner rulings 2026-12-01
- 0027 step 2: go. No-passage legs: option B (red least-shallow fallback) from the start. Budgets: depth file
  < 10 MB per region; 95 % of legs < 3 s in laptop WebKit; iPhone timing by the owner. (0027 amendment 1, PROPOSED.)
- SF chart feet labels (NOAA truncation): fix. Done.
- Class rebuild: restart (done). Route UI before tides. Phase 3 packs in the shared packs/ folder: leave as is.

## Done this session (commits on phase2-bahamas, all tests named in each message)
- 8bc7dd7 O7 row in docs/phase1-issues.md (left uncommitted by an earlier session).
- a759c53 Pilot: the 10 "unexplained" blocked verifier points explained (7 land edges, 2 OBSTRN foul area, 1 awash rock).
- 1074608 SF feet labels: marine.symbols.ft reads NOAA's truncated metres (3.6 m = 12 ft); equals
  waterroute.charted_ft at whole feet. Pack south-florida 0.1.17. Tile diff: only *_ft / labels, all +0..1 ft.
- 8197af1 0027 step 2: pipeline step marine.depth (SF only, waterroute.REGIONS), band >= 3, depth-report.json with
  DSPM SDAT per cell; assemble ships routing/depth.pmtiles + manifest routing.depth; format 0.2.1 (schema).
  SF raster 4,369,420 bytes (14,847 z14 / 4,717 distinct, 280 z11), byte-identical to the pilot. Datums: MLLW 168,
  MLW 2 (US4PP2Z0, US4PQ1V0: Cay Sal Bank, inside the SF box). Pack south-florida 0.1.18 (1,162.0 MB;
  GISNAV_OPTIONAL_LAYERS=imagery-shallow,imagery-shallow-s2).
- 1e6f156 0027 step 3: waterrouting.js routeLeg with B (cells below d cost 20 x on both levels), pieces split by
  step, coarse retry in a 4 x wider window, third corridor width 27. Bench run_legs.py: 108 legs (36 Biscayne pairs x
  4/6/12 ft), all routed (78 via B), p50 0.21 s, p95 0.91 s, max 1.81 s (WebKit 27.2, laptop). Independent verifier
  (own reader, exact line walk, negative controls): 0 bad segments of 10,125.
- 7c33d51 0027 step 6: Route panel Land / Water switch, slider 3-16 ft (remembered per pack, re-route on release),
  red pieces, dashed tap connectors, amber CATZOC C/D/U casing + length, depth-area tint from z12 (below z12 the
  tiles show a coarser band than the router reads), nm summary with shoalest depth. Screenshots
  docs/screenshots/sf-water-route-4ft*.png. Viewer/JS/waterroute tests pass.
- Bahamas class rebuild (121 min, alone in memory): P1 688.4 -> 548.5, P2 10,067.3 -> 9,052.5, P3 31,225.5 ->
  31,580.1, P4 52,643.0 -> 53,443.1 km2, outside 24,598.6. Imagery estimate (recommended) 740.0 -> 680.2 MB.
  Files: data/work/bahamas/priority/classes.gpkg, classes-stats.json, estimate.json (*.pre-review.* kept).
- Full suite at 1e6f156: 299 passed, 3 skipped, 2 failed: test_pmtiles_bounds_inside_region[canyon-country,
  sierra-tahoe] (phase3 packs in the shared packs/ folder; their regions are only on branch phase3). Owner: leave.

## Bahamas imagery (handoff 2f task 2): done
- B.remask(): S2 0 stale blocks, NOAA 648 of 2,479 z15 blocks (55,587 tiles deleted; mask noaa_hi 523.5 -> 442.2
  km2, noaa and s2 unchanged); build_noaa re-rendered them in 64 min; build_s2 nothing to do; package().
- Pack bahamas 0.1.3 (format 0.2.1; GISNAV_OPTIONAL_LAYERS=imagery-s2,imagery-noaa,imagery-noaa-detail, --layers
  land): 6 layers, 855.9 MB (0.1.2: 1,022.0). imagery-s2 152.5 MB (same), imagery-noaa 148.7 -> 148.2,
  imagery-noaa-detail 697.5 -> 532.0, land 3.5, marine 7.2, coast 7.2. Screenshots bs-* retaken, 0 console errors;
  test_packs (bahamas) and test_contract pass. This is the version to open on the iPhone.

## Decisions taken by Claude (reversible; say if you disagree)
- Format 0.2.1 (not 0.3.0): additive optional key, so the frozen iOS app (reads 0.2.x) still opens packs.
- Bahamas depth raster not built: 0027 step 7 needs the owner's review of the datum report; Cay Sal cells are MLW.
- Tint only from z12 (see above). Amber casing by the CATZOC of each segment's midpoint cell.
- Water taps are taken one at a time while a leg routes (status message), to keep tap order.

## Open issues
- A slider change while a water tap is still routing can drop that tap (rare; reroute snapshots taps at its start).
- Endpoints snap up to ~0.5 km to water (by design; the connector is dashed).
- The Black Point entrance is charted only as soundings in a 0-6 ft area: at 4 ft it routes red (by design, 0027).

## Questions for the owner (recommended default first)
1. iPhone: open SF 0.1.18 (python -m gisnav serve), Route -> Water, try Biscayne legs; report timing and feel.
   Also open Bahamas 0.1.3 (refreshed imagery).
2. 0027 amendment 1: accept (recommended) / change.
3. Bahamas depth raster (0027 step 7): build it with Cay Sal on MLW, listed in cells_not_mllw (recommended) / wait.

## Next tasks (each ends with its check)
1. 0027 step 4 tides: gisnav.tides downloads NOAA CO-OPS hilo predictions (MLLW, GMT, 2026-12-01..2031-12-31, one
   request per station inside the marine area; data/raw/noaa-coops/ cached), writes routing/tides.json; viewer
   cosine interpolation. Tests per 0027 step 4 (table vs a fresh API call for 9710441 and TEC4623; extremes equal;
   6-min values at 9710441 within 0.10 m). Check size against the 0027 estimate (a few MB gzip).
2. 0027 step 5: tide samples on recorded tracks and routes saved as tracks; GPX extension. Test per 0027.
3. Tide-now line in the water route summary (0027 item 5).
4. 0027 step 7 after the owner's answer: waterroute.REGIONS += bahamas, build, datum report to the owner.

Follow the session-handoff rule in CLAUDE.md again: plan from 350k, target 400k, ceiling 500k. A compacted history
counts as over the target.
