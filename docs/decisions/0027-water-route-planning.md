# 0027 Water route planning with a minimum charted depth; tide state on tracks
Status: ACCEPTED (owner, 2026-11-30; step 1 pilot first, its figures go to the owner before step 2)
Date: 2026-11-30

## Context
Owner item O7 (docs/phase1-issues.md): tap points on the water and get a smooth track between them that stays in water
charted at least as deep as a slider value, 3-16 ft, default 4 ft, no safety margin. Tracks (recorded, and routes saved
as tracks) store the predicted tide (height above MLLW, rising/falling, nearest NOAA station) at the start and along
the track. Only the web viewer is in scope (0025). O5 land routing (0018) already gives the UI pattern: per-pack file
under routing/, A* in the browser (viewer/routing.js, plan.js), tap/undo, save as track, GPX.
Depth data on hand: SF ships NOAA ENC DEPARE/DRGARE with drval1_m/drval2_m (+ _ft), SOUNDG depth_m, WRECKS/OBSTRN/
UWTROC with valsou_m and WATLEV, M_QUAL catzoc, M_COVR (marine/build.py; finest band per location, 0003), all in
metres, MLLW sounding datum (docs/phase0-report.md). SF measurements (data/work/south-florida/marine/marine-full.gpkg,
2026-11-30): 11,376 depth areas (band 3: 18, 4: 3,697, 5: 7,661), 1.40 M vertices, 55,050 km2 (cells reach past the
box); DRVAL1 steps in the slider's range are 0.9, 1.8, 3.6, 5.4 m (charted 3, 6, 12, 18 ft); DRVAL1 below 1.8 m covers
3,885 km2, below 5.4 m 9,103 km2; 77,769 soundings; 3,565 point hazards (511 WRECKS, 1,921 OBSTRN, 1,133 UWTROC);
61 UNSARE; M_QUAL area by CATZOC A1 1,822, A2 176, B 19,344, C 25,647, D 8,075, U 4 km2. Bahamas: no ENC in the
pack (0023); free NOAA cells exist only for Cay Sal Bank (1:45k, 1:12k) and Bimini / western Great Bahama Bank (1:90k;
1:180k-1:350k to 78.17 W), often from pre-1940 or GB chart 1496 surveys (data/work/bahamas/research/free-charts.md);
0026 PROPOSED brings them into the pack.

## Decision
1. Depth source and datum
- Routing uses only ENC depth objects of band 3 or finer (band 2, 1:700k+, is too coarse; free-charts.md), finest band
  per location as in 0003: SF all cells; Bahamas the Cay Sal / Bimini cells once 0026 PROPOSED is accepted.
- A place is navigable at slider value d only if its depth area has DRVAL1 >= d. The test uses charted feet (0003's
  whole-foot snap): NOAA stores 3 ft as 0.9 m, below 3 x 0.3048 = 0.9144 m, so a metric test would wrongly block a
  3 ft area at 3 ft. A 3-6 ft area therefore blocks any d above 3 ft (4-6 ft need 6 ft areas, 7-12 ft need 12 ft,
  13-16 ft need 18 ft): the slider is the minimum charted depth, read at the shoal end of each area, as 0003's
  shading already does. Soundings shoaler than d block their own spot. DRVAL1 missing, drying (DRVAL1 < 0), UNSARE
  and land are blocked. DRGARE is read like DEPARE.
- Charted depth only, MLLW: tide is never added (owner ruling); tide is recorded on tracks only (item 4). Each cell's
  sounding datum (DSPM SDAT; object-level VERDAT is empty on all 11,376 SF depth areas) goes into the manifest; a
  non-MLLW cell is listed in the build report.
- No chart depths (rest of the Bahamas; inland lakes and canals outside ENC): no automatic route. A leg that starts,
  ends or would pass outside depth coverage is a straight dashed leg labelled "no chart depths", as O5 draws legs off
  its network; the owner plans those by tapping over imagery (0021). Later inputs, not designed here: O8 logged
  soundings (won't-do under 0025) and own satellite-derived bathymetry.
2. Routing representation (pipeline file routing/depth.pmtiles, optional, listed in files[])
- One raster for all slider values: each cell holds the shoalest charted depth touching it, in decimetres (uint8,
  0 = land/drying/unknown/blocking hazard, 1-250 = 0.1-25.0 m, 251 = deeper than 25 m, 255 = no depth coverage;
  a depth is stored as ceil(charted feet x 3.048) dm and the viewer tests cell >= ceil(d ft x 3.048), so charted
  3 ft is 10 and passes d = 3), plus a second byte for CATZOC (1-6, 0 none). Rasterised conservatively (all-touched,
  minimum wins), so a channel narrower than about two cells closes rather than letting a path clip its bank.
- Fine level: z14 tiles of 256 x 256 cells (8.7 m at lat 25: 40,075 km x cos 25 / 2^14 / 256). Coarse level: z11
  (69 m) holding the deepest value per coarse cell. Raw bytes, gzip tile compression, PMTiles dedups uniform tiles;
  read with the pmtiles library the viewer already vendors (viewer/vendor/pmtiles).
- Browser search per leg: A* on the coarse level over cells whose deepest value >= d (optimistic, finds the corridor);
  then A* on the fine level, 8-connected, restricted to the coarse path widened by 3 coarse cells; if that fails, widen
  once, then a fine search capped at 2 M expansions; else the dashed leg. Smoothing: greedy string-pulling, keeping
  the farthest later vertex whose straight segment passes only cells >= d (supercover line walk). Corners stay
  sharp: no curve fitting, since a curve could cut into shoaler cells. Same cost model as 0018: length only.
- Rough numbers, all unverified until step 1: SF z14 water tiles about 10,000 (box 71,500 km2 / 4.9 km2 per tile,
  about two thirds water); 1-4 kB each after gzip -> 10-40 MB per pack. A 30 km leg: about 200 k fine cells in the
  corridor, 20-30 tiles decoded, under 1 s on a recent iPhone in Safari (assumes about 1 M A* expansions/s).
3. Survey quality and hazards
- CATZOC C, D and U (codes 4-6): routes may pass. The leg is drawn with an amber dashed casing there and the summary
  gives the length in such water. No text warning (0013); no cost penalty.
- WRECKS / OBSTRN / UWTROC whose VALSOU is below d, unknown, or WATLEV 1, 2, 4 or 5 (partly submerged at high water,
  always dry, covers and uncovers, awash) block their cell and the 8 neighbours (about 9-26 m; tunable, not derived).
  Hazards with VALSOU >= d do not block. Area/line OBSTRN block their footprint the same way. 0003's finest-band rule
  decides which hazards exist.
- Out of scope here: bridges and air draft, restricted areas (RESARE), anchoring areas.
4. Tide recording (pipeline file routing/tides.json)
- Source: NOAA's own predictions (an existing tool; no new JS dependency), downloaded at build time from CO-OPS
  (product=predictions, interval=hilo, datum=MLLW, metres, GMT), one request per station: hilo allows 10 years per
  request, and subordinate stations allow only hilo and only MLLW (api.tidesandcurrents.noaa.gov/api/prod, read
  2026-11-30). Window: 2026-12-01 to 2031-12-31.
- Stations: every tide-prediction station inside the region's marine area. NOAA station list (2026-11-30) inside the
  SF box: 229 (34 harmonic, 195 subordinate); inside the Bahamas box 165 (33 / 132), which includes Florida stations
  the region polygon removes. Example check: Nassau TEC4623 is subordinate to Settlement Point 9710441 (high -8 min x
  0.98, low -3 min x 1.44) and returned MLLW hilo values 0.02-0.85 m for 2026-12-01/02.
- Size, unverified: about 1,410 extremes per station-year (4 per 24.84 h lunar day) -> SF 229 x 5 x 1,410 = 1.6 M
  extremes; delta-encoded integers (minutes, cm) about 10-13 MB raw, a few MB gzip.
- Browser: height between two extremes by cosine interpolation (usual tide-table practice; NOAA calls values between
  subordinate extremes approximations); rising if the next extreme is a high. Station = nearest to the fix (great
  circle), re-chosen at every sample.
- Stored per track: tide {station id, name, distance m, samples [{t, h_m, trend, next_t, next_h_m}]}, taken at the
  start, every 10 min (M2 alone at Settlement Point changes at most about 0.2 m/h: 0.405 m x 2 pi / 12.42 h, NOAA
  harcon) and at the end. Feet shown, metres kept. GPX: in a gisnav extensions element. A route saved as a track gets
  one sample at its departure time (default: when saved). Past 2031-12-31 no tide is recorded and the viewer says so.
5. UI: O5's Route panel with a Land / Water switch (remembered per pack). Water mode adds the slider (3-16 ft, step 1,
  default 4, remembered), re-routes all legs when it moves, and tints charted areas with drval1_m below the slider on
  the marine layer (a style filter on data already in the tiles). Summary: distance in nautical miles and km, shoalest
  charted depth on the route, length in CATZOC C/D/U water, tide now at the nearest station. Undo, save as track, GPX
  as in O5.
6. Implementation steps, each ending with tests passing
  1. Pilot on Biscayne Bay: build depth.pmtiles for one sub-box; measure size and narrow-channel loss; time the viewer
     search in Playwright WebKit and on the iPhone. Run PathFinding.js (grid A* + smoothenPath) on the same tiles
     before writing our own search. Set the size and time budgets from this. Test: cells vs raw DEPARE at 1,000 points.
  2. Pipeline gisnav.waterroute: full SF build, manifest entry, pack-format.md section. Tests: no navigable cell lies
     in a DEPARE with DRVAL1 < its value; every blocking hazard's cell is 0; uniform-tile dedup works.
  3. Viewer search + string-pulling (waterrouting.js). Tests (Playwright): every output segment crosses only cells
     >= d on fixture tiles; a known channel route is found at 4 ft and refused at 16 ft.
  4. Tides: gisnav.tides download + tides.json; viewer interpolation. Tests: the table matches a fresh API call for
     9710441 and TEC4623; interpolated extremes equal NOAA's; 6-minute NOAA values at 9710441 within 0.10 m (budget
     set after the pilot).
  5. Tracks store tide samples; GPX extension. Tests: a logged fixture track carries start/10 min/end samples.
  6. UI water mode, slider, shallow tint, summary. Tests: Playwright phone-width layout, slider persistence.
  7. Bahamas cells after 0026 is accepted: rebuild, datum report reviewed by the owner.

## Alternatives considered
- Depth-area polygons + navigation mesh (constrained triangulation, triangle A*, funnel algorithm; JS libraries:
  navmesh, recast-navigation-js): exact edges and no closed channels, but the mesh is vertex-bound and SF depth areas
  are 22 MB of geometry already (0003); simplifying the polygons could cut into shoal water. Second choice if the
  pilot's raster closes channels the owner uses.
- One raster or mesh per slider value: 14 copies; the single shoalest-depth raster serves all values.
- Visibility graph over shoal polygons: graph size explodes in Florida Bay's banks. Not chosen.
- Using soundings to open part of a 3-6 ft area at 4 ft: guesses depth between soundings. Not chosen.
- No-coverage water: advisory routing on GEBCO (450 m cells, 0021) or Allen Coral Atlas SDB (about 3.7 m reported
  accuracy, free-charts.md): errors larger than the slider range. Not chosen.
- Tide in the browser from harmonic constants with an existing MIT library (neaps / @neaps/tide-predictor; NOAA
  harcon 9710441 has 37 constituents; the project reports a 5 mm median height error against NOAA hilo at 3,370
  stations, self-reported, not run here) plus NOAA subordinate offsets: about 100 kB, no expiry window, but a new
  vendored dependency whose subordinate-tide handling is not documented. Kept as the fallback; pilot it on 9710441
  against the API before choosing it if the table's size or expiry matters.
- Own harmonic summation (node factors, equilibrium arguments): error-prone, no gain over the two above.
- Avoid CATZOC C/D/U water: 61 % of SF's assessed area (33,722 of 55,068 km2) is C or D, and the old-survey Bahamas
  cells would likely drop out too. Cost penalty for it: closer to a margin, which the owner ruled out.

## Consequences
- New optional pack files routing/depth.pmtiles and routing/tides.json; no change to existing files.
- Weakest points: (a) conservative rasterisation at 8.7 m can close real narrow channels and cuts, the main risk to
  usefulness, measured in step 1; (b) DRVAL1 reading makes the slider act in charted steps (3, 6, 12, 18 ft ...);
  (c) old surveys (Florida Bay, pre-1940 Bahamas) mean "charted" may differ from real; (d) the Bahamas cells' datum
  may not be MLLW, and NOAA MLLW at Bahamian stations is derived; (e) cosine interpolation between extremes is an
  approximation at mid-tide; (f) iPhone timings and all sizes above are estimates.
- What would change it: a pilot pack over about 50 MB or legs over 2 s on the iPhone (move to a mesh or coarser
  cells); owner wanting tide added to charted depth (a new decision); a free large-scale Bahamas depth source.

## Amendment 1 (owner rulings 2026-12-01 on the step 1 pilot; status ACCEPTED, owner 2026-12-01)
Pilot figures: docs/water-routing-pilot.md. The owner ruled:
- Step 2 goes ahead (full SF build, routing/depth.pmtiles).
- No-passage legs: option B from the start, replacing "else the dashed leg" in item 2. When no route keeps every cell
  >= d, the search returns the least-shallow route through any charted water (cells 1 to d-1 cost 20 x their length;
  land, drying and blocked cells and cells without depth coverage stay closed), and the viewer draws the stretches
  below d in red with "N km charted shallower than d" in the summary. Not a margin or tide allowance: the red stretch
  is exactly the water the chart does not promise at d. A leg with no charted-water route at all, or one that leaves
  depth coverage, is still the straight dashed leg. The pilot's B took 1.4-13.9 s single-level, so it needs a
  cost-aware coarse level (coarse cells below d cost 20, so the corridor search stays a lower bound) to meet the budget.
- Budgets for the step 2-3 tests: routing/depth.pmtiles under 10 MB per region; 95 % of legs under 3 s in Playwright
  WebKit on the laptop (raised from 2 s); iPhone timing checked by the owner once the route panel exists. Under
  "What would change it", 2 s on the iPhone reads 3 s.

## Owner ruling on step 7 (2026-12-01)
Build the Bahamas raster with the Cay Sal cells on their own datum, not converted to MLLW. Built (pack bahamas 0.1.5):
11 cells MLLW (Bimini and the western Great Bahama Bank), 4 Cay Sal 1:45k cells MLW (US4PP2U0, US4PP2Z0, US4PQ1Q0,
US4PQ1V0) and the Cay Sal 1:12k cell US5PP2U4 on LAT. All five are listed in the manifest's
routing.depth.cells_not_mllw. Depths are used as charted (no datum shift).

## Owner rulings 2026-12-01 (session 2h questions)
- Tide between highs and lows: the tide table also carries NOAA's own hourly predictions, and the viewer
  interpolates those (Catmull-Rom cubic). Done for every harmonic station, not only the 23 of 35 whose cosine curve
  is more than 0.03 m off: about 2 MB more in south-florida and no per-station threshold to maintain. Check
  2026-12-01: cubic on hourly values is within 3.4 mm of NOAA's 6-minute values at all 35 south-florida harmonic
  stations (linear would be 23 mm; the cosine was up to 0.21 m); NOAA's hourly values equal its 6-minute values on
  the hour (8724493, July 2027). Subordinate stations stay high/low with the cosine curve (NOAA gives them
  high/low only).
- Great Bahama Bank (charted as one 0-18 ft area, so every water leg across it is red): the owner asks whether
  satellite imagery can show the deeper water so routing follows it. Open: research of free satellite-derived
  bathymetry first; any use needs its own decision (0021 rejected building SDB in Phase 2). Until then the bank
  stays as charted.

## Owner answer (2026-12-05, box conductor session): the 10 MB pack budget is dropped
- Asked whether to keep amendment 1's "routing/depth.pmtiles under 10 MB per region" (the shipped Bahamas raster is
  167 MB since the satellite, fill and GEBCO steps), the owner answered: "Budget dropped; fix test (Recommended)".
- tests/test_waterroute.py test_dedup_and_pack_size keeps the dedup check, on the work and the shipped raster, and
  reports the shipped size without a bound. The 3 s leg budget is unchanged.
