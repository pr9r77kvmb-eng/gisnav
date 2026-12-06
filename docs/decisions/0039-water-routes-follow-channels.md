# 0039 Water routes that follow channels and keep off the shoal edge; no full-window search (amends 0027)
Status: PROPOSED
Date: 2026-12-03

## Context
The owner wants water routes that follow channels and troughs and stay faithful between two distant points. The 0027
search (src/gisnav/viewer/waterrouting.js) treats every passable cell alike (cost = length), so a route runs along the
shoal edge whenever that is shortest, string-pulling pulls it onto corners, and when the coarse corridor is closed at
the fine level it widens 3, 9, 27 coarse cells and then searches the whole window around the endpoints. Pilot and
figures: docs/water-routing-pilot.md, section "Channels and troughs (0039)"; per-leg records in out/waterroute/.

## Decision
In the viewer search (routeLeg; plan.js unchanged):
1. Cost per cell = step length x (1 + depth term + clearance term), on the fine level; the coarse level uses the
   depth term only (its value is the deepest of 8 x 8 cells). Depth term: 0.25 x (need + 10 - v) / 10, clamped to
   0..1, so water within 1 m of the slider minimum costs up to 25 % more. Clearance term: (5 - c) / 4, clamped to
   0..1, where c is the distance in cells to the nearest closed cell (chamfer 2-3 per 8 x 8 block, capped at 5), so a
   cell next to the shoal edge costs up to 1 more and the term fades out 4 cells (about 35 m) from it. All costs are
   >= 1, so the A* heuristic stays a lower bound. The least-shallow fallback (0027 amendment 1) keeps K = 20 for cells
   below the slider; its clearance term is to land and uncharted cells.
2. Smoothing: a shortcut is kept only if every cell it touches is open (as before) and it costs no more than the path
   it replaces, so smoothing never moves the route back onto the shoal edge or into shallower water.
3. Corridor: no full-window search. A failed fine search that never met an open corridor-edge cell proves there is no
   route and stops. Otherwise the corridor is repaired: the coarse cells the failed search proved unreachable around
   the first unreached coarse path cell are closed and the coarse search runs again (up to 4 times, deep search only,
   while the failed searches total under 0.5 M expansions); then the first corridor widens 3, 9, 27 coarse cells.
4. opt.legacy = true keeps the 0027 search for benches; scripts/waterroute_bench/run_channels.py compares the two.

## Pass criteria (set after the pilot, before the deciding run) and results
Deciding run: defaults against the 0027 search, 4, 6 and 12 ft, Playwright WebKit 27.2 on the laptop, cold tile
cache per leg; three leg sets: SF channel places (6 places on charted channels, 45 legs), SF 9 Biscayne places (108
legs), Bahamas (6 places, 45 legs). Run 4 (after the tile-lookup speed-up, which serves both searches, and the
review fixes; routes identical to runs 1 and 2):

| Criterion | SF channels | SF 9 places | Bahamas |
|---|---|---|---|
| 1. 0 bad segments; no leg lost; no deep route turned red (checked leg by leg) | 0; 45 = 45; 0 | 0; 108 = 108; 0 | 0; 18 = 18; 0 |
| 2. Channel share: SF channels >= 0027 + 1 point, others >= 0027 - 0.2 | 15.8 % vs 13.7 % | 4.0 % vs 3.8 % | 0.07 % vs 0.07 % |
| 3. Length within one cell of a closed cell <= 0.85 x 0027 | 6.2 % vs 12.3 % (0.50) | 8.0 % vs 10.7 % (0.75) | 6.0 % vs 7.3 % (0.83) |
| 4. Length vs 0027: median <= 1.01, max <= 1.05 | 1.0006, 1.022 | 1.0002, 1.027 | 0.9998, 1.005 |
| 5. p95 <= max(3 s, 0027 p95); legs over 2 s <= 0027 + 2 | 2.38 s vs 3.67; 5 vs 6 | 0.99 s vs 1.10; 0 vs 0 | 2.50 s vs 2.05; 3 vs 3 |

All pass in runs 2 and 4. Run 1 (before the speed-up) missed criterion 5 on the Bahamas set twice (p95 3.15 s; the
three legs over 3 s were one 90 km leg, Mackie Shoal - Great Harbour Cay, at 4, 6 and 12 ft); the other criteria
passed. The task's 2 s per leg is not met by either search: legs over 2 s are 5 (0027: 6) SF channel legs and 3
(0027: 3) Bahamas legs, all 35-90 km.

Red (least-shallow) legs, leg by leg: total red length is lower than 0027 on every set (SF channels 361.7 vs 387.5
km, 9 places 747.7 vs 762.2, Bahamas 190.1 vs 197.0), but 30 of the 123 red legs carry more than 50 m more red
(at most +2.1 km, Dinner Key Channel - Card Sound ICW at 6 ft) while others carry up to 5.4 km less. The fallback still
minimises 20 x red length, now plus the 0039 terms on the rest, so it is the least-shallow route under the new cost,
not under 0027's. Tried and rejected: pricing a red cell at 20 x the dearest deep cell (45) gave more legs with more
red (42) and legs up to 29 % longer. Channel share is the share of route length inside FAIRWY or DRGARE or within 50 m of
RECTRC / NAVLNE (marine-full.gpkg). The Bahamas raster has one fairway (Bimini) and no tracks, so its channel share
says nothing; 27 of its 45 legs have no charted-water route in either search (the bank is charted 0 ft).

## Alternatives considered
- Length only (0027): hugs the shoal edge (12 % of the length within one cell of it on the channel legs).
- Clearance term only (a = 0): channel share 14.3 %, edge share 9.5 % on the channel legs; the small depth term adds
  1.5 points of channel share and halves the edge share again at no length cost.
- Stronger depth term (a = 0.5 or 1, band 1-2 m): pulls routes off the Intracoastal Waterway track in Biscayne Bay
  (charted 6-12 ft) into deeper water beside it: channel share 12.3 % (a = 0.5) and 9.1 % (a = 1), legs up to 9 %
  longer. Not chosen; the owner can raise it if troughs matter more than charted tracks.
- 0027 corridor without the full window: loses the deep route on 4 channel legs (Miami River and Dinner Key to
  Haulover, 4 and 6 ft), which then draw red; corridor repair finds all 4 in the narrow corridor.
- A fourth widening step (81 coarse cells): never produced a route in the pilot and cost up to 5 s on legs with no
  deep passage. Not chosen. Repairs in the least-shallow fallback: p95 1.6 s instead of 1.2 s on the 9-place set,
  for 11 of 108 slightly different red routes (none on the channel set). Not chosen.
- Charted tracks and fairways as a cost discount (a third raster plane): would make routes follow the ICW track,
  which has no depth signal in Biscayne Bay, but changes the pack format and the meaning of a route. Not piloted;
  a separate decision if the owner wants it.

## Consequences
- Routes keep about 35 m off the shoal edge where the water allows and prefer the deeper of two passages, at a length
  cost under 3 % on every measured leg; nothing changes in what water a route may use.
- Long legs no longer search the full window; time on long legs is about the same as 0027 (faster on the SF channel
  legs, slower on long Bahamas legs, both within the 0027 amendment 1 budget in run 2).
- Weakest points: (a) the depth and clearance weights were tuned on Biscayne legs only; (b) timing was measured with
  other runner jobs on the same CPU (both searches equally); the iPhone is not measured; (c) a corridor repair is a
  heuristic: it can close a passage reachable from outside the narrow corridor, then the first corridor is widened as
  before, so the result is no worse than 0027 without the window, but the window itself is gone; (d) the minimum
  clearance measure (half a cell on nearly every leg in both searches) does not discriminate: narrow channels and
  marina entrances force the route next to a closed cell.
- Independent review (fresh subagent, code only): no unsafe geometry found (the no-route proof, the smoothing and
  the tile memo hold). Its main risk is (c): a passage 2-3 km off the line that the 0027 window would have found and
  4 repairs plus widening to 27 coarse cells miss would now draw red. No measured leg does (0 of 198); if one shows
  up, the fix is a capped window as the last step of the deep search (opt.window keeps the code). Fixed from the
  review: a repair that closes nothing on the coarse path no longer reruns the search; r is clamped to 1-7.
- What would change it: owner preference for charted tracks over troughs (cost discount from FAIRWY / RECTRC), legs
  over 3 s on the iPhone, or a leg where the 0027 window found a deep route that repair misses.

## Amendment (2026-12-06, router review fix batch B; PROPOSED, amends item 3; the text above is unchanged)
Sources: the two code reviews of 2026-12-05 (Opus and Fable, same commit d41a481) and their synthetic worlds, now
tests/test_waterroute_search_js.py. Timing: docs/bimini-chub-dog-leg.md and this section's bench lines (Chromium on
the box, HEAD and the change in one session; times vary by about 20 % between runs, expansions do not).
1. "No passage" needs a proof. The router says "no passage at d ft" or "no passage through charted water" only when
   a search proved it: the fine search (item 3), or now the coarse search, when it ended inside its window with no cap
   and no open or unloaded cell beyond the edge (the coarse level is the deepest of each block, so it has a route
   wherever the fine level has one). A proved coarse failure also skips the wider window. Every other failure reads
   "search limit reached" (`limit: true`), and the plan panel says "No route found on leg N ... Add a point between".
   - On the benches every leg without a route was unproved: all 19 (4, 6 and 12 ft) now read "search limit
     reached" (six Bahamas legs per depth, to Nassau and Gun Cay - Great Harbour Cay; Miami - Florida Bay at 12 ft). No route and no
     expansion count changed.
   - Not shown yet: a red (least-shallow) route whose deep search was not a proof (`stats.deep_proof` empty). Owner
     question in the task report.
2. End points snap inside their own water (also amends 0027's 500 m snap). A tap on charted water starts the leg at
   the nearest cell at the slider depth that a boat can reach from the tap through charted water within the snap
   radius (a flood fill with the search's own moves). If there is none, the 4 ft search has no start and the leg is
   the least-shallow route from the tap itself. Before, the nearest such cell was taken even across land: the route
   began in another water body, joined to the tap by a dashed connector over the land, with nothing red. A tap on
   land or outside coverage still takes the plain nearest cell. "Nearest" is now the nearest cell within a disc; the
   square-ring search could return a cell up to 41 % farther (gisnav.waterroute._snap, pilot only, likewise).
   - Bench (234 legs): the routes from one place change, Crandon Marina, whose point is on land (15 legs over the
     three depths, by at most 0.31 km in length and 0.15 km in red): the start moves from 36.1 to 32.2 cells from the
     point. No other route changed.
3. Where the coarse level misleads (both reviews: a wall or shoal bar thinner than a coarse block, a flat of
   scattered deep cells, a spit longer than the second window). Three changes to item 3's search:
   - A third coarse window, 16 x the first's margin (about 53 km at lat 25), or 8 x where 16 x would hold more than
     4 M coarse cells, searched with at most 300 k expansions, when the second window ended without a cap.
   - A coarse search that hit its cap is not repeated in a wider window. On the benches no leg was ever found that
     way; the hopeless long legs get item 1's cost back (docs/bimini-chub-dog-leg.md).
   - A flood fill on the fine level from both end cells at once, with the search's moves, at most 2 M cells and
     128 tiles, loading tiles as the water reaches them. It ends in one of three ways: one side's water body is
     complete and does not hold the other end (a proof: no route); the sides touch (a route exists: the shortest way
     through the flooded cells gives a corridor and the usual fine search runs in it); or the cap (nothing known).
     The deep search runs it after its first failed narrow search, before the repairs, and skips the 9 and 27 cell
     steps when a route is known to exist. The least-shallow search runs it last, after its corridor steps: run
     first it replaced routes of those steps by shorter ones with up to 9.6 km more red (9 bench legs at 12 ft).
   - 0039 named a capped window search (opt.window) as the fix. Tried on the same worlds: at its 3.3 km margin it
     rounds the 5.5 km wall, misses the 11.1 km one and proves nothing. The flood fill costs about a tenth of an A*
     expansion per cell and needs no window.
   - Synthetic worlds (tests/test_waterroute_search_js.py), before -> after:
     | World | Before | After |
     |---|---|---|
     | Land wall one cell wide, 5.5 and 11.1 km, in 12 m water | no route | 5.60 and 11.09 km, deep |
     | The same as a bar charted 1.6 ft | 0.69 km straight across, red | 5.60 and 11.09 km, deep |
     | The 5.5 km land wall in 3 ft water | no route | 5.60 km, red (least-shallow search) |
     | Speckled flat, deep channel 2.6 km south | 8.61 km, 5.18 km red | 11.4 km, deep |
     | Speckled flat, the channel barred by 2 cells | 8.61 km, 5.18 km red, after 4 repairs and 3 steps | the same route; "no route at 4 ft" proved by the flood fill first |
     | Spit ending 17.3 km away, points 2.07 km apart | no route | 34.7 km, deep (third window) |
     | Land wall 2 coarse cells thick, 14.6 km either side | no route | 29.3 km, deep (third window) |
   - Not fixed: the least-shallow route is least-shallow inside its coarse corridor only. On the barred speckled
     flat it still crosses the flat (5.18 km red) where the channel has 2 red cells (strict xfail
     test_least_shallow_route_takes_the_barred_channel). The coarse value is the deepest of 64 cells, so a flat
     with one deep cell per block reads deep. The fix is a second coarse value (share of cells open, or the median)
     that prices or closes mostly-shallow blocks: a pack format change, for its own decision.
   - Bench, 234 legs (South Florida channels 15, places 36, cases 6; Bahamas places 15, cases 6; 4, 6 and 12 ft),
     items 1-2 against items 1-3 run one after the other: p50 159 -> 198 ms, p95 2,343 -> 1,717 ms, legs over 2 s
     21 -> 8, over 3 s 5 -> 3, all legs together 136.9 -> 115.0 s. 34 legs gain more than 100 ms and 34 lose more
     than 100 ms.
     - Gains: a proved "no route at d ft" ends the deep search early. The four legs to Turkey Point Channel at 4 ft:
       1.6-2.4 s -> 0.45-0.73 s; Bimini entrance - Chub Cay with the owner line: 2.2 -> 1.2 s (4 ft), 3.2 -> 1.4 s
       (12 ft); the long hopeless legs to Nassau: 1.4-1.8 -> 0.9-1.6 s.
     - Losses: the third window, 180-300 ms on about 20 short legs whose deep or least-shallow coarse search leaves
       the second window (Card Sound, Nassau harbour: 0.1-0.8 s -> 0.3-0.95 s; without the third window the bench
       total is 111.7 s). A flood fill that hits its cap costs 120-170 ms (Miami - Florida Bay is not affected:
       its deep search has no coarse path).
     - Routes found before that changed: Chub Cay - Great Harbour Cay loses its red (0.87, 1.41 and 4.96 km at 4, 6
       and 12 ft -> none; 62.5 -> 61.2 km; the deep route leaves the second window). Stiltsville - Elliott Key at 4
       and 6 ft and Cat Cay - Bimini east leg 3 at 12 ft, found before at the 9 or 27 cell step, now come from the
       flood fill's corridor (26.44 -> 26.13 km, 26.57 -> 26.16 km, 16.29 -> 16.23 km; deep before and after).
     - Five legs are 0.04-0.77 km longer with the same search path (Miami River - Turkey Point at 4 ft, 0.04 km;
       Bimini entrance - Great Harbour Cay at 4, 6 and 12 ft, 0.73, 0.25 and 0.77 km of 157-162; Bimini entrance -
       Mackie Shoal at 12 ft, 0.16 km). Cause, not new: the smoothing treats cells of tiles not loaded as closed, and the shorter deep search loads fewer tiles
       off the corridor. So a route's smoothing depends on what the tile cache holds. Not fixed here.
4. Distances on the ground (Fable finding 9; also amends 0047 item 3). The end point snap, the clearance radius of
   item 1 and the channel band of 0047 were cell counts, and a fine cell is 8.66 m at lat 25 but 6.33 m at lat 48.5
   (salish-cascades), where the snap was 380 m, the clearance 25 m and the band 203 m. They now keep the ground
   distance they have at lat 25, scaled to the leg's latitude and rounded to whole cells (`latCells`):
   | | lat 25 | lat 48.5 |
   |---|---|---|
   | End point snap, 520 m (the texts say 500 m) | 60 cells | 82 cells |
   | Clearance, 34.6 m | 4 cells | 5 cells (31.7 m) |
   | Channel band, 277 m | 32 cells | 44 cells (279 m) |
   - The snap is set to 520 m, not 500 m: it has always been 60 cells at lat 25. At a true 500 m (58 cells) ten
     bench legs from Crandon Marina, a point on land 59-60 cells from 4 ft water, turned from deep to red.
   - Bench: no route and no expansion count changes on the 234 legs (all between lat 24.7 and 26.6; the band grows to
     33 cells north of lat 26.9).
   - Limits kept, with the reason:
     - Clearance is at most 7 cells (the 24 x 24 cell window of its distance transform), so 35 m holds up to lat 58.
     - The channel plane counts at most 64 cells. At lat 48.5 the band is full to 280 m but fades out at 64 cells
       (405 m), not at twice the band (560 m). A full fade needs a wider range or ground units in the plane: a pack
       format change.
   - Not changed (reported only): the hard-bottom margin of 0044 (3 cells; no pack north of lat 28 has the plane);
     the coarse windows (48 and 192 coarse cells: 3.3 and 13 km at lat 25, 2.4 and 9.7 km at lat 48.5; the third
     window of item 3 covers the difference); the coarse cap, which counts expansions per straight-line km (a leg
     at lat 48.5 has 1.87 times the cells of the same leg at lat 25); the hazard ring of the raster (3 x 3 cells, set
     by the pipeline).
5. Whole batch against the commit before it (ed2ad97), 234 legs, two runs each, alternating, on the quiet box
   (Chromium; the 0039 criteria are for WebKit on the laptop, not re-run):
   | Set (legs) | Found | p50 ms | p95 ms | Over 2 s | Over 3 s |
   |---|---|---|---|---|---|
   | South Florida channels (45) | 45 -> 45 | 250-253 -> 298-299 | 2,271-2,320 -> 957-1,047 | 4-5 -> 0 | 0 -> 0 |
   | South Florida places (108) | 108 -> 108 | 137-146 -> 124-128 | 838-958 -> 729-731 | 0 -> 0 | 0 -> 0 |
   | Bahamas places (45) | 27 -> 27 | 1,497-1,670 -> 1,202-1,211 | 3,549-3,986 -> 2,996-3,000 | 13-15 -> 7 | 8 -> 2 |
   | Owner cases (36) | 35 -> 35 | 134-166 -> 241-252 | 3,665-4,202 -> 1,882-1,899 | 6 -> 1 | 2 -> 1 |
   - Miami - Florida Bay at 4 ft: 2.1-2.4 s -> 1.9 s (its timing test is active again). Bimini entrance - Chub Cay
     with the owner line at 4 ft: 2.5-2.9 s -> 1.2 s.
   - No leg lost, no deep route turned red. 26 of 215 routes differ: the 15 from Crandon Marina (item 2), the 3 Chub
     Cay - Great Harbour Cay legs that lose their red, 3 deep legs from the flood fill's corridor, and the 5 that
     differ only in smoothing (item 3).
   - Checks beyond the review worlds: 800 random worlds against a flood fill of the whole world (nothing wrong; the
     same check with the new steps off misses 7 deep and 2 red routes in 200). An independent review of the code
     found no way to a false "no passage"; its one defect (a flood meeting across a block corner left out the two
     side blocks) is fixed.
   - Known and left: "no wider window after a cap" rests on the benches, not on a proof (a wider window can hold a
     much cheaper route); the flood fill does not run when no coarse path was found at all.
