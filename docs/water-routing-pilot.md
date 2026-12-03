# Water routing pilot (decision 0027, step 1): figures for the owner

Reader: the owner, before step 2 (full pipeline build). Decision asked at the end. Run 2026-11-30 on the laptop.
Code: src/gisnav/waterroute.py (raster, measurements), src/gisnav/viewer/waterrouting.js (search, not wired into the
app), scripts/waterroute_bench/ (Playwright timing). Data: data/work/south-florida/waterroute/.

## Size (0027 limit: about 50 MB per pack)
| Raster | z14 tiles | z11 tiles | File |
|---|---|---|---|
| Biscayne Bay sub-box (-80.45 25.25 -80.10 25.80) | 493 (312 distinct) | 15 | 423 kB |
| Whole SF box | 14,847 (4,717 distinct) | 280 | 4.37 MB (build 5 min) |

0027 estimated 10-40 MB; uniform tiles are stored once, so the real file is about a tenth. Size is not a constraint.

## Accuracy
- 1,000 random points in charted water vs the raw DEPARE/DRGARE value: 988 equal, 12 shoaler (all-touched edges,
  hazards, soundings), 0 deeper. Test in tests/test_waterroute.py on synthetic data; the 1,000-point figure is from
  `python -m gisnav.waterroute report` (pilot-report.json).
- Navigable area lost to rasterisation and hazard blocks, Biscayne box: 0.04 % (3 ft) to 0.33 % (16 ft).
- Feet: NOAA stores feet-compiled depths truncated to 0.1 m (12 ft = 3.6 m, 18 ft = 5.4, 15 ft = 4.5, 21 ft = 6.4;
  SF soundings 3.6 m x 1,285 vs 3.7 m x 43). The router reads them correctly. The existing chart labels do not: see
  "Found on the way".

Independent check (fresh subagent, own PMTiles reader, depth areas read straight from the raw .000 cells, finest
band by M_COVR; report in the 2026-11-30 session scratchpad, verify/verify_report.md): 2,997 points, 98.7 % equal,
38 shoaler, 0 deeper, provided charted 0 ft water counts as code 1 (as built; now stated in the format text).
28 of the 38 shoaler points lie within one pixel of a shoaler area. The other 10 are blocked (code 0) by rules the
check did not model; explained 2026-12-01 by re-rendering each cell stage by stage: 7 (six in 0 ft areas, the 6 ft
one) touch a same-band LNDARE or UNSARE polygon 0.3-6.8 m from the cell centre (all-touched land burn, the same edge
effect as the 28); 2 lie in an 86,000 m2 OBSTRN foul area (CATOBS 6, VALSOU unknown, so it blocks); 1 is next to an
awash rock (UWTROC WATLEV 5, 13 m away; blocks its cell and the 8 around it). All follow the stated rules. The
truncation finding was confirmed on 165 cells (24,489 soundings fit only truncation, 564 only rounding; 20 ft = 6.096 m
is stored as 6.0, so it is a floor, not a biased rounding).

## Timing (0027 limit: 2 s per leg on the iPhone; measured in Playwright WebKit 27.2 on the laptop only)
| Leg (SF raster, cold tile cache) | Result at 4 / 6 ft | Our search | PathFinding.js 0.4.18 |
|---|---|---|---|
| Matheson Hammock - Stiltsville, 8.6 km straight | 8.45 km | 0.05 s | 0.10 s, 8.84 km |
| Dinner Key - Crandon Marina, 7.6 km | 8.44 km | 0.14-0.17 s (needed the window fallback) | 0.11 s |
| Crandon Marina - Elliott Key, 29.6 km | 35.4 km | 1.4-1.9 s (window fallback 1.2 s) | 0.9-1.3 s |
| Fowey Rocks - Rodriguez Key, 69 km | 73.0 km | 0.28 s | 3.7-4.2 s (32 M-cell grid) |
| Stiltsville - Elliott Key, 22 km | no passage | 0.6 s to say so | - |

PathFinding.js was run as 0027 asked: it works, but it needs a full grid of the leg's bounding box, so long legs
cost seconds and hundreds of MB. Our search keeps memory to the corridor. Weak point: when the coarse level (deepest
value per 69 m block) proposes a corridor that is closed at 8.7 m, the search falls back to a full window and long
legs approach 2 s on the laptop; the iPhone is slower (not measured; needs the owner and a served page).

## Main finding: 0-6 ft depth areas close most of Biscayne Bay
NOAA charts much shallow water as one depth area from 0 to 6 ft (DRVAL1 0, DRVAL2 1.8 m): 395 such areas in the
Biscayne box, e.g. 21 km2 at Boca Chita, 9 km2 off Black Point Marina, 7 km2 at Homestead Bayfront. 0027 reads an area
at its shoal end, so these areas never pass, at any slider value. Black Point Marina, Homestead Bayfront and Boca
Chita have no passable cell within 500 m; Dinner Key - Black Point, Crandon - Homestead and Black Point - Boca Chita
find no route at 4 or 6 ft. This follows the owner's rule (slider = minimum charted depth) exactly: the chart does
not promise 4 ft there.

Options measured:
- A. Keep 0027 as is. A leg with no passage is drawn straight and dashed ("no passage at 4 ft"), as legs without
  chart depths are. Safe; the user taps through the flats over imagery.
- B. Fall back to the least-shallow route: if no route exists at d, route through any charted water with cells below
  d costing 20 x their length, and draw those stretches red with "N km charted shallower than d" in the summary.
  Found 4 of 5 failing legs: Dinner Key - Black Point 36.6 km with 6.5 km below d; Black Point - Boca Chita 17.2 km,
  7.5 km below; Crandon - Homestead 41.9 km, 2.8 km below; Stiltsville - Elliott Key 26.1 km, only 0.09 km below
  (so a 90 m shoal is what closes that leg at 4 ft). Too slow as measured (1.4-13.9 s, single-level search); needs a
  cost-aware coarse level before it is usable. Not a margin and not a tide allowance: the red stretch is exactly the
  water the chart does not promise.
- C. Use soundings inside 0-6 ft areas (a cell passes if every sounding within 100-200 m is at least d): adds
  15-115 km2 of scattered patches, connects none of the failing legs. Rejected.

- D (not measured): soundings lines as channels. The verifier found the Black Point entrance charted only as a line
  of soundings (2.7 m at 475 m, 3.6 m at 1.2 km, 3.9 m at 1.6 km ESE of the marina) inside a 0-6 ft area, with no
  dredged area or fairway within 3 km. C's 100-200 m radius cannot join soundings that far apart; a channel needs a
  different rule (e.g. corridors between consecutive soundings >= d along a recommended track), which is a new
  design question.

Recommended: A now (step 2 to 6 as written), B as a later step once A works on the phone, because B changes what the
route means (it will route across water the chart calls 0-6 ft) and that is the owner's call.

## Decisions for the owner
1. Go to step 2 (full SF build, pack file routing/depth.pmtiles, about 4.4 MB) on these figures? Recommended: yes.
2. 0-6 ft areas: A (dashed "no passage" leg) now, B (red least-shallow fallback) later, or B from the start?
   Recommended: A now, B later.
3. Budgets for step 2 tests (0027 asks the pilot to set them): pack file under 10 MB per region; 95 % of legs under
   2 s in Playwright WebKit on the laptop; iPhone timing checked by the owner once the route panel exists.

## Owner rulings 2026-12-01
1. Step 2: go. 2. B (red least-shallow fallback) from the start. 3. Budgets: file under 10 MB per region; 95 %
of legs under 3 s in laptop WebKit; iPhone timing by the owner. Recorded as 0027 amendment 1 (PROPOSED). The feet
labelling fix below: fix (owner); done in SF pack 0.1.17.

## Step 3 search with B, 2026-12-01 (scripts/waterroute_bench/run_legs.py, Playwright WebKit 27.2, laptop)
All 36 pairs of 9 Biscayne places at 4, 6 and 12 ft, cold tile cache each (108 legs, raster sf-depth.pmtiles):
108 routed (78 through the B fallback), p50 0.21 s, p95 0.90 s, max 1.83 s; every leg under the 3 s budget.
Every segment of every piece re-checked cell by cell: 0 deep segments touching water below d, 0 red segments touching
land or uncharted cells. Two changes were needed. (1) The coarse search retries once in a window 4 x wider (3.3 km
to 13 km pad): Homestead Bayfront - Elliott Key leaves the narrow first window. (2) A third corridor width (27
coarse cells) before the window search: the coarse level reads any water in a 69 m block as open, so at 12 ft its
corridor can run through blocks the fine level cannot cross. A diagonal step between deep cells past a shallow
corner is drawn red (pieces are split by step, not by cell).
Independent check (fresh subagent, own PMTiles reader, exact rational line walk with the corner rule, negative
controls; pack 0.1.18 raster): 4,946 deep and 5,179 red segments, 0 failures; pieces join; shallow_km within storage
rounding (0.3 %); no red piece made only of deep cells. Endpoints snap up to about 0.5 km from the tap (the snap
radius, by design): the step 6 UI draws that connector dashed.

## Channels and troughs (0039), 2026-12-03 (scripts/waterroute_bench/run_channels.py, Playwright WebKit 27.2, laptop)
Question: can the search follow channels and troughs and keep off the shoal edge without longer or slower legs?
Measures per leg, 4, 6 and 12 ft, cold tile cache: channel share (route length inside FAIRWY or DRGARE or within 50 m
of RECTRC / NAVLNE, marine-full.gpkg), edge share (length of deep pieces within one cell, 9 m, of a cell closed at
the slider, from the raster), length against the 0027 route of the same leg, time. Leg sets: SF channel places
(Government Cut sea buoy, Miami River mouth, Dinner Key Channel, Haulover Inlet, Turkey Point Channel, Card Sound ICW:
45 legs), the 9 Biscayne places above (108), Bahamas (Bimini entrance, Gun Cay cut, Mackie Shoal, Chub Cay, Nassau
harbour, Great Harbour Cay, each the deepest cell within 500 m: 45). Records: out/waterroute/*-legs.json.

Cost variants (a = depth term over `band` dm above the slider minimum, b = clearance term fading over 4 cells):
| Variant | SF channels: channel / edge share | SF 9 places: channel / edge | Bahamas edge | Length vs 0027, max |
|---|---|---|---|---|
| 0027 (length only) | 13.7 % / 12.3 % | 3.8 % / 10.7 % | 7.3 % | 1 |
| b = 1 only | 14.3 % / 9.5 % | 4.0 % / 9.9 % | 6.0 % | 1.02 - 1.04 |
| a = 0.25 over 1 m, b = 1 (chosen) | 15.8 % / 6.2 % | 4.0 % / 7.9 % | 6.0 % | 1.02 - 1.04 |
| a = 0.5 over 1 m, b = 1 | 12.3 % / 5.2 % | 4.0 % / 7.9 % | 5.9 % | 1.05 - 1.06 |
| a = 1 over 2 m, b = 1 (first try, 6 ft only on the 9 places) | 9.1 % / 4.2 % | - | - | 1.09 |

A strong depth term leaves the Intracoastal Waterway track: in Biscayne Bay the track runs through 6-12 ft water and
the term prefers the 12-18 ft water beside it (Haulover - Turkey Point: channel share 34 % to 5 %, 3 % longer).
Most legs on the 9 places and in the Bahamas never come near a charted channel (the Bahamas raster has one fairway
and no tracks; 27 of its 45 legs have no charted-water route at all), so there the measures are edge share, length
and time. The minimum clearance (skipping 300 m at each end) is half a cell on nearly every leg in both searches:
narrow channels and marina entrances force it, so it is reported but does not discriminate.

Corridor: the 0027 full-window search was needed on 4 channel legs (Miami River and Dinner Key to Haulover, 4 and
6 ft); without it they lose the deep route and draw red. Corridor repair (close the coarse cells a failed fine search
proved unreachable, search the coarse level again) finds all 4 in the narrow corridor, 2-3 times faster than the
window. A fourth widening step (81 coarse cells) never found a route and cost up to 5 s on legs with no deep
passage, where the start reaches the open ocean; repairs in the least-shallow search only cost time. A failed search
that never met an open corridor edge now stops at once ("no passage").

Pass criteria were set after this pilot, before the deciding run (decision 0039, with the results table): all pass on
all three sets in the deciding run (SF channels p95 2.38 s vs 3.67 s for 0027; 9 places 0.99 s vs 1.10 s; Bahamas
2.50 s vs 2.05 s); no leg lost its deep route (checked leg by leg). Red legs: less red in total on every set, but 30
of 123 carry more than 50 m more red than 0027 (at most 2.1 km), see 0039. The first deciding run, before a tile-lookup speed-up that serves both searches, missed the time
criterion on the Bahamas set twice (p95 3.15 s, one 90 km leg at three depths). Other runner jobs shared the CPU
during all runs. 2 s per leg is met by neither search on the longest legs (35-90 km).

## Found on the way (Phase 1, not changed)
marine.symbols.ft snaps metres to whole feet only within 0.17 ft (it assumes NOAA rounds), so truncated values lose a
foot: 3.6 m reads 11 ft (charted 12), 5.4 m reads 17 (18), 4.5 m reads 14 (15). Every SF sounding and depth label of
those values is 1 ft shoal on the chart. Fix: the rule in waterroute.charted_ft (smallest whole foot that truncates to
the stored value). This changes the SF marine tiles, so it waits for the owner (Phase 1 packs are frozen).
