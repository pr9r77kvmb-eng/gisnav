Model: Opus (or Fable), effort high: the next code work, if the owner picks 1a, is tide numerics (hourly series, interpolation, budgets); otherwise Sonnet suffices for UI follow-ups.

# Handoff: Phase 2 Bahamas + 0027 water routing and tides, 2026-12-01 (session 2h)

## Project and goal
OFFLINE GIS NAV, branch `phase2-bahamas` (not pushed; never push). Phase 2: Bahamas pack (decisions 0020-0026) and
water route planning with tide on tracks (0027 ACCEPTED, amendment 1 ACCEPTED by the owner 2026-12-01). Phase 1
packs change only on owner rulings; shared modules change only backward-compatibly.

Read first: CLAUDE.md (both levels), this file, docs/decisions/0027-water-route-planning.md (incl. amendment 1 and
the step 7 ruling), docs/pack-format.md section 1 (routing/depth.pmtiles, routing/tides.json),
docs/sources/noaa-coops.md.

Environment (verified 2026-12-01): run the env python with `envs/gisnav/Library/bin` and the env root on PATH (or
activate the env); otherwise numpy.linalg dies silently with 0xc06d007f. Assemble always with
GISNAV_OPTIONAL_LAYERS: south-florida `imagery-shallow,imagery-shallow-s2`; bahamas
`imagery-s2,imagery-noaa,imagery-noaa-detail` (without it the imagery layers drop out of the manifest).

## Owner rulings 2026-12-01 (this session)
- 0027 amendment 1: accepted. Bahamas depth raster: Cay Sal on its own datum (MLW); US5PP2U4 (Cay Sal 1:12k) stays
  on LAT. Recorded in 0027 ("Owner ruling on step 7") and INDEX.

## Done this session (commits on phase2-bahamas; tests named in each message)
- eb920a2 0027 step 4: gisnav.tides (pipeline step marine.tides, SF + Bahamas) -> routing/tides.json
  (gisnav-tides-v1), manifest routing.tides, format 0.2.2 (additive; frozen iOS reads 0.2.x); viewer/tides.js.
  NOAA hilo, MLLW, GMT, 2026-12-01..2031-12-31; calendar-year requests padded a day (5-year requests time out at the
  10 s gateway; subordinate extremes drop at request edges); NOAA hilo times vary <= 3 min / 1 mm with the window.
- fd2f865 0027 step 5 + item 5: tracks store tide samples (start, every 10 min, end; nearest station each time),
  saved routes one sample at save time, track list line in feet, GPX <extensions><gisnav:tide> (urn:gisnav:gpx:1),
  "Tide now ..." line in the water-route summary (#pl-tide).
- 6f15a70 0027 step 7: waterroute.REGIONS += bahamas; raster 1,195,214 bytes, 11,423 z14 tiles. Datums: MLLW 11,
  MLW 4 (US4PP2U0, US4PP2Z0, US4PQ1Q0, US4PQ1V0), LAT 1 (US5PP2U4); cells_not_mllw lists the 5. Raster invariant
  tests now run for every region in REGIONS.
- 4d47df9 owner rulings recorded. 199559a trend = sign of the height change (NOAA double lows/highs at Vaca Key
  8723970 and rare H/L minutes apart at Lostmans River subordinates); samples carry next_type.
- 37b0dea bench places option; Bimini run (see question 2).
- 8703d12 "No Predictions data" is retried (transient for 8723044); SF table 229 stations.

## Packs (open these on the iPhone)
- south-florida 0.1.20: 8 layers, 1,174.9 MB, routing.depth + routing.tides (229 stations, 1,643,329 extremes,
  12.9 MB; 34 harmonic; 6 stations stored with a types string).
- bahamas 0.1.7: 6 layers, 858.2 MB, routing.depth + routing.tides (18 stations, 129,314 extremes, 1.0 MB).
  0.1.4-0.1.6 were intermediate builds (0.1.6 lacked imagery: assemble run without GISNAV_OPTIONAL_LAYERS).

## Verification
- Pilot / test at 9710441: cosine vs NOAA 6-minute values, 4 months, 27,600 values: max 0.015 m, p95 0.006 m.
- Independent verifier (fresh agent, own decoder, 38 fresh NOAA calls, did not read the code): tables faithful to
  NOAA (14 stations, exact or within NOAA's window effect), edges and counts correct, selection correct; found the
  8723044 gap (fixed) and the interpolation errors below. Report:
  C:\Users\Pierre\AppData\Local\Temp\claude\9cedb476e586ee19\6593cacc-c63a-4ce0-ae98-ea5e06a0477f\scratchpad\tide-verify-report.md
  (scratchpad; may be cleared).
- Cosine error at all 35 harmonic stations (2027-07 + 2028-01, NOAA 6-minute values, cached under
  data/raw/noaa-coops/check/): max > 0.10 m at 5 (Boca Chica Marina 8724493 0.208, Loggerhead Key 8724698 0.149,
  Naples Bay 8725114 0.130, Vaca Key 8723970 0.128, Naples 8725110 0.128), > 0.05 m at 14, > 0.03 m at 23; Atlantic
  coast and Key West 0.013-0.04. Subordinate stations cannot be measured (NOAA gives them hilo only).
- Water bench, Bahamas raster, 5 Bimini / Gun Cay / Cat Cay places, 30 legs at 4/6/12 ft, WebKit 27.2: all found,
  0 bad segments, p95 0.24 s; 27 via the red fallback.
- Full suite (before 8703d12): 316 passed, 3 skipped, 2 failed: test_pmtiles_bounds_inside_region[canyon-country,
  sierra-tahoe] (phase 3 packs in the shared packs/ folder; owner: leave). After 8703d12: test_tides, test_packs
  SF/Bahamas pass.

## Decisions taken by Claude (reversible; say if you disagree)
- Calendar-year NOAA requests with a day of overlap; extremes from a request's own year win, overlap extremes are
  added only with no same-type extreme within 2 h.
- Station rule: region box and within 2 km of marine_clip (SF keeps all 229; Bahamas 18 Bahamian stations).
- Trend from the height change, not the H/L label. Route departure = save time (no picker yet).
- Tide-now line only in water mode (0027 item 5), shown once the first point is placed; packs with a depth raster
  (now both) offer water mode everywhere in the pack.
- Test budget for 9710441: 0.03 m (pilot max 0.015).

## Questions for the owner (recommended default first)
1. Tide accuracy between highs and lows at Gulf / Florida Bay stations (5 harmonic stations over 0027's 0.10 m,
   up to 0.21 m = 0.7 ft):
   a) (recommended) for the harmonic stations over 0.03 m (23 of 35), ship NOAA's own hourly predictions and
      interpolate those (hourly linear is within about 0.013 m on a 0.4 m semidiurnal tide; cubic far less); about
      +4 MB in SF; subordinates stay high/low + cosine (no NOAA alternative; nearby Gulf subordinates likely as off);
   b) accept as is and note the limit (tide is recorded on tracks only, never added to depths);
   c) the 0027 fallback: harmonic prediction in the browser (neaps), new vendored dependency.
   If unanswered: b (nothing changes).
2. Great Bahama Bank in water mode: the Bahamas band 3+ charts give the bank as one 0-18 ft depth area (17,038 km2),
   so every leg across it is red at any slider value (0027 reads an area at its shoal end):
   a) (recommended) leave as charted: red is exactly what the chart does not promise; judge on the iPhone;
   b) hide water mode in the Bahamas pack outside Cay Sal / Bimini cells with finer areas;
   c) open bank areas by soundings (0027 rejected this; would need a new decision).
3. iPhone: open SF 0.1.20 and Bahamas 0.1.7 (python -m gisnav serve); try Route -> Water and Rec; report timing,
   the tide lines, and the GPX in your other apps.

## Open issues
- A slider change while a water tap is still routing can drop that tap (from 2g).
- 24 SF subordinate stations have NOAA highs lower than the following low (8724423: 337 pairs): NOAA's offsets; the
  table copies them faithfully.
- The frozen iOS app downloads routing/tides.json as an ordinary pack file (12.9 MB SF) and ignores it.

## Next tasks (each ends with its check)
1. After question 1: if a, gisnav.tides adds an hourly series for harmonic stations over 0.03 m (format field, viewer
   reads it first); test: 6-minute values at those stations within 0.03 m; SF pack rebuilt; size reported.
2. After question 2: if b, plan.js hides water mode where the raster has no finer areas; Playwright test.
3. Departure-time picker for saved routes (0027 item 4 "default: when saved"), if the owner wants it.

Follow the session-handoff rule in CLAUDE.md again: plan from 350k, target 400k, ceiling 500k. A compacted history
counts as over the target.
