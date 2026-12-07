# 0053 Water router: Stop while a leg routes, a memory ceiling per leg, the search along known channels (amends 0027, 0039, 0047)
Status: PROPOSED
Date: 2026-12-06

## Context
The pre-push review of the viewer (pg-run #224, `/data/runner/reports/gisnav-prepush-review-fable.md` on the box)
found two things the owner asked to have solved (owner, 2026-12-06: "Have a fable agent solve these two problems"):

1. While a leg routes, Undo and Clear were disabled and a tap answered "Still routing ...". A long leg takes 3-6 s.
2. A leg's search memory had no limit. Measured before this change (router e40a65e, headless browsers on the box,
   pack 0.1.23, peak of the browser's processes above their level before the leg): Bimini - Morgan's Bluff at 4 ft
   423-439 MB in Chromium; a 783 km leg that finds nothing 1.2 GB in Chromium and 2.1 GB in WebKit. In the whole app
   (WebKit, phone-size window) the page's process went from 392 MB to 1177 MB on Bimini -> Morgan's Bluff.

During the task the owner added a third (2026-12-06, pack 0.1.23, Water mode at 3 ft, Bimini to the east coast of
north Andros: "No route found on leg 1 (search limit reached)"): "This needs to be fixed in 245 ... There are multiple
owner drawn tracks that together allow for easy computation of this route." And an idea to weigh: "it maps a 'road'
network in troughs/areas where depth is shallow (less than 15feet). This allows routes to find connectors easily
minimizing exposure to shallow patches yet allowing passage over the generally shallow banks in an efficient way
taking into account the draft limit set by the slider".

Constraints: every route that fits today comes out identical; no pack rebuild; never a route over blocked cells or
one that understates shoal water; red and fallback marking unchanged.

## Decision
App code only (`viewer/waterrouting.js`, `viewer/plan.js`); packs are unchanged.

### 1. Stop, Undo and Clear while a leg routes
- A red **Stop** button shows next to Undo while anything routes. Undo and Clear are enabled then too.
- A tap whose leg is routing: Stop or Undo drops that tap; points, legs and the saved list are as before it. Clear
  empties the route.
- A re-route (slider, mode, restoring a saved route): Stop keeps the taps without legs, in the "Route not
  recalculated" state (the old legs were not checked at the new setting; nothing unchecked is drawn). Undo takes
  the last tap off and routes the rest again.
- How: the planner's generation counter is bumped; the search sees it at its next pause (it gives the screen back every 50 ms) and
  ends with an AbortError; a result that still arrives belongs to an old generation and is dropped. Measured in the
  real app (Chromium and WebKit, Bimini -> Morgan's Bluff): the search ended 1-38 ms after the click, no tile pin
  left, longest gap between timer ticks 62-154 ms.
- Still off while routing: a new tap (it answers "Still routing ... Stop ends it."), Save and GPX (the route is not
  whole). Slider and mode were never locked: a change supersedes the running search. Nothing else was found locked.

### 2. Memory ceiling per leg
- `MEM_MAX = 256 MB`: the bytes one leg may hold at a time, counted by the router: depth tiles in the cache, search
  state (14 bytes a cell), heap, corridor grid, flood-fill labels, clearance blocks, the known-channel mask.
- `SEARCH_CELLS = 6 M`: the most cells one search keeps state for (84 MB). A window or corridor with more cells is
  searched through pages (16 x 16 cells; corridor blocks of 8 x 8) given out as the search reaches them.
- A step that would pass either limit stops the leg. If tiles of earlier legs were in the cache, the leg runs once
  more from an empty cache. Otherwise it ends with "leg too long for this device: add a point between"; the planner
  heads the route "Too long: leg N" and says to add a point between. Never a part route, never a route the search
  did not finish. The leg is drawn as any leg without a route (a straight line, left out of every figure).
- Same routes: the search opens the same cells in the same order as before (heap ties by push order, Float32
  costs as before), flat or paged. Checked against the old search kept as a reference in
  `tests/test_waterroute_memory_js.py` (random worlds: path, expansion count and closed cells equal) and on the
  real packs (tables below).
- Basis of 256 MB. Unverified on the phone:
  - The browser grows by about twice the counted bytes (tile decoding, the heap's own overhead, garbage not yet
    collected): Bimini -> Morgan's Bluff holds 128-138 MB and the browser grows 270-300 MB. At the ceiling that is
    about 0.5 GB on top of the app (about 0.4 GB in WebKit with the Bahamas pack open).
  - iOS reloads a tab when its web process passes a limit that WebKit bug reports put near 1.5 GB on most iPhones
    (WebKit bugs 256703 and 282379, read as search summaries only, not opened; not measured here).
  - 0.9 GB leaves a margin of about 0.6 GB for what is not counted and for older phones.
  - The longest route found on the Bahamas bench holds 138 MB; the owner's 210 km leg of item 4 holds 182 MB.
    A 200 MB ceiling would refuse that leg.
- Not counted: the tile source's own buffers (pmtiles directory cache, the decompressor), JavaScript object
  overhead of the tile map, the map itself. The tile estimate before a load takes the largest tile size seen, so it
  can refuse a leg slightly early, never late.
- Two legs searching at once (a superseded search still ending) each count the shared tile cache; then no retry from
  an empty cache is made and the leg may be refused where alone it would fit.

### 3. Speed
- Same expansions, less work for each: a typed-array heap, one byte of state per cell, arrays reused from search
  to search within a leg, neighbour tables, a corridor grid in place of a hash map, costs computed once per cell.
- Result: legs with a route take about three quarters of the time (x 0.77 over the bench), every route
  identical (tables below). Bimini - Morgan's Bluff still takes 2.5-7 s.
- No further safe speed-up found. Profile of the long legs after the change (node, same code): Bimini -> Morgan's
  Bluff at 4 ft spends 47 % in the coarse searches (3.0 M expansions) and 43 % in the fine searches (1.6 M), 6 % in
  the flood fill, 2 % loading tiles, 2 % smoothing. Morgan's Bluff -> Bimini: 27 % coarse (2.7 M), 67 % fine
  (4.1 M). About 1 microsecond a cell. The time is the number of cells opened, and that number is fixed by "same
  route": fewer cells (a weighted heuristic, a two-ended search, smaller caps) changes which route comes out on
  some legs. Left to the owner (owner item 29).

### 4. Search along known channels
- When the open search of a leg runs out in both modes ("search limit reached"), the leg is searched once more on
  the coarse level inside a thin space: open cells within 48 coarse cells (3.3 km at lat 25, steps counted through
  open water) of a block holding a channel cell of the pack (plane 4 of decision 0047: owner lines, charted
  channels, the other channel sources), and a disc of 200 cells (13.8 km) round each end. Lines whose ends lie up to
  about 6.6 km apart join.
- The coarse path found there gets the usual fine search in its corridor (narrow step only), with the usual depth
  test at the slider, deep first, then least-shallow with red pieces. The channel cells open or close nothing: they
  only say where to look. The result is marked as every route is.
- It runs only after a search limit, so a leg found before is never searched this way and does not change. A leg
  it does not find keeps "search limit reached".
- Owner tracks are not followed as drawn. The route is the least-cost one inside the searched water, which cuts the
  bends of a line (Bimini -> Andros Town: up to 4.5 km from the Bimini - Morgan's Bluff line).
- The owner's leg (Bimini as on the screenshot to the Andros Town end of `rt-andros-town-nicholls`, 3 ft, pack
  0.1.23), headless Chromium / WebKit on the box:

  | | Found | Time (s) | Coarse expansions | Fine expansions | Held by the leg (MB) |
  |---|---|---|---|---|---|
  | Before (e40a65e) | no, "search limit reached" | 2.5 / 2.8 | 2.80 M | 0 | not counted |
  | After | yes, 210.3 km, 0.75 km red | 6.4 / 6.5 | 3.81 M (1.01 M along channels) | 2.67 M | 182 |

  The route chains `own-bimini-morgans-bluff` (148.6 km) and `rt-andros-town-nicholls` (55.9 km); their ends lie
  4.5 km apart round the north of Andros.
- The end point: the screenshot's point 2 looks drawn on land (the owner says it is in water, see below). The app snaps an end point to charted water within
  500 m, as before; that was not the failure (the message would have been "no charted water within 500 m of end").
  The failure was the coarse cap: both modes used their 1.4 M in the first window. One finding: a tap at
  (-77.78, 24.72) snaps into a pocket of water closed off on the raster and correctly says "no passage through
  charted water"; a tap 0.7 km to the north-east routes. A point 12 km further south (-77.75, 24.62) still ends in a search
  limit: no channel line runs there.
- Owner correction (2026-12-06, after the build): "Both points on the Bimini to Andros route were in water,
  accessible by boat of 4 foot draft on the route(s) (more or less) I gave you." So the tracks are ground truth for
  passage at 4 ft, and the result above is not yet right. Open work, not done here. First findings on pack 0.1.23:
  - The pack does not open the tracks end to end. Cell by cell along the lines as drawn, closed at 4 ft (under
    13 dm): `own-bimini-morgans-bluff` 79 of 21,529 cells in 16 runs, `rt-andros-town-nicholls` 195 of 8,604 cells in
    31 runs (at 3 ft: 20 and 101 cells). The runs are short (at most 22 cells, about 190 m) and nearly all are
    satellite estimates (plane-1 codes 7 and 9, values 1-12 dm), e.g. (-79.2681, 25.6746) to (-79.2692, 25.6748)
    10-12 dm; (-77.9790, 25.1229) to (-77.9799, 25.1238) 5-12 dm; (-77.9358, 25.0399) to (-77.9360, 25.0411)
    10-12 dm; (-77.9949, 25.1411) to (-77.9953, 25.1412) 1-4 dm. One is charted: 2 cells of 1 dm, CATZOC D, on the
    ENC cell edge at (-78.1667, 25.3848).
  - The route's red at 4 ft (0.76 km): 0.07 km east of Bimini near (-79.26, 25.675), satellite cells of 11-12 dm;
    0.02 km on the same ENC cell edge at -78.1667; 0.66 km in the approach to Andros Town between
    (-77.7963, 24.7547) and (-77.7742, 24.7335), satellite cells of 8-12 dm next to owner-depth cells of 13 dm
    (code 8). At 3 ft: 0.43 km of satellite cells of 4-9 dm between (-78.1667, 25.3714) and (-78.1376, 25.3507),
    where the route has left the owner line, and 0.29 km at Andros Town.
  - Not explained: red stretches there run over many cells the pack holds at 13 dm (owner depth), which are open at
    3 and 4 ft. Either the marking takes in neighbouring cells or it is wrong; it errs to the careful side.
  - The pocket at (-77.78, 24.72): if the owner's point 2 is there, the raster closes water the owner has been
    through; a data or snap error to trace, not a true "no passage". The tapped coordinates are not recorded.
  - Still to do: route both taps at 3 and 4 ft along the tracks with no red where they run (owner item 30).
- Cost: a leg with no route takes longer before it says so (bench legs, node: +0.05 to +1.3 s). Two bench legs that ended in a
  search limit are now found, both through shoal water and drawn red where below the slider: Morgan's Bluff ->
  Bimini at 12 ft and Bimini -> Morgan's Bluff at 16 ft.

## Measurements
Headless Chromium and WebKit on the box, Bahamas pack 0.1.23, 19 legs (15 pairs of six places, Bimini - Morgan's
Bluff both ways, two legs of 436 and 783 km) at 4, 6, 12 and 16 ft, before (e40a65e) and after in turn, each leg in a
fresh browser, twice. Every leg: `docs/reports/2026-12-06-router-0053-bench.md`. The box was busy: times vary by
some tens of percent between runs.

| | Chromium | WebKit |
|---|---|---|
| Legs with a route before and after (of 76) | 41 | 41 |
| ... same route, same expansions | 41 | 41 |
| ... total time before -> after | 107.0 -> 82.7 s (x 0.77) | 110.9 -> 85.8 s (x 0.77) |
| Legs with no route before and after | 33 | 33 |
| ... same reason | 33 | 33 |
| ... total time before -> after (the known-channel search now runs on 25 of them) | 84.0 -> 83.0 s (x 0.99) | 91.0 -> 82.9 s (x 0.91) |
| Legs newly found by the known-channel search | 2 | 2 |
| Largest browser growth during a leg, before -> after | 1367 -> 335 MB | 1788 -> 557 MB |
| Most held by a leg (the router's count) | 218 MB | 218 MB |

The long legs (best of two runs, s; browser growth, MB):

| Leg | Chromium time | Chromium memory | WebKit time | WebKit memory | Held (MB) | Same route |
|---|---|---|---|---|---|---|
| Bimini -> Morgan's Bluff, 4 ft | 3.77 -> 2.48 | 462 -> 270 | 5.98 -> 4.17 | 679 -> 268 | 128 | yes |
| Morgan's Bluff -> Bimini, 4 ft | 5.21 -> 5.85 | 441 -> 303 | 10.70 -> 7.40 | 766 -> 319 | 139 | yes |
| Bimini -> Morgan's Bluff, 6 ft | 3.38 -> 2.25 | 421 -> 248 | 3.00 -> 2.17 | 665 -> 306 | 127 | yes |
| Morgan's Bluff -> Bimini, 6 ft | 9.33 -> 7.04 | 415 -> 215 | 4.91 -> 4.09 | 632 -> 318 | 125 | yes |
| Bimini entrance -> Matthew Town (783 km, no route), 6 ft | 4.75 -> 4.43 | 1367 -> 270 | 2.72 -> 2.19 | 1522 -> 346 | 218 | yes |

An earlier round on a quieter box, before the known-channel search was added (same search code for found legs):
Bimini -> Morgan's Bluff at 4 ft 3.66 -> 2.66 s (Chromium), 4.33 -> 2.67 s (WebKit); Morgan's Bluff -> Bimini
5.98 -> 4.53 s and 6.33 -> 5.88 s; all found legs x 0.77 and x 0.79.

South Florida pack (node, 198 legs at the same drafts): every leg identical, time x 0.74, most held 137 MB.

Whole app, phone-size window, Bimini -> Morgan's Bluff at 4 ft: the WebKit page process 392 -> 1177 MB before,
387 -> 632 MB after; the Chromium renderer 138 -> 557 MB before, 137 -> 330 MB after.

Independent reviews (fresh agents, 2026-12-06): the first found tiles dropped in mid-search (removed, see
Alternatives) and two accounting slips (fixed); the second walked 62 routes on the pack cell by cell (15 of them
from the known-channel search) and 831 synthetic legs against a plain flood fill: no land or no-data cell, no cell
under the slider in a piece not drawn red, no false "no passage". It found the first try's arrays still held
during the retry from an empty cache (fixed).

## Alternatives considered
- The owner's road network (troughs traced on the banks, edges tagged with their least depth, filtered by the
  slider). Not built here: it has to be traced from the depth raster when the pack is built and shipped in the pack
  (a format change and a rebuild; this task allowed neither), and built at load time on the phone it would read
  the whole z14 raster (167 MB compressed for the Bahamas). Part of it is here: the channel lines the pack already
  carries act as the roads when the open search fails. Proposed as its own design-and-pilot task (owner item 28).
- Raising the coarse caps again (0047 note 2): finds this leg only with far larger caps, slows every hopeless leg,
  and memory grows with it.
- Dropping tiles of earlier legs in mid-search to make room: built first and rejected in review (the flood fill,
  the clearance term and the edge tests read tiles the leg did not ask for; a dropped tile reads as "no data").
  Replaced by the retry from an empty cache.
- A ceiling on the browser's real memory: no API gives it on iOS; counted bytes are what the router can know.
- No Stop button, Undo only: Undo during a re-route means something else (take a point off), so Stop is its own
  button.
- Following owner tracks exactly: a line drawn on the chart is a few cells off the deepest water in places; the
  depth test and cost keep the say.

## Consequences
- Long legs: the tab should no longer be reloaded for memory; a leg over the ceiling asks for a point between.
- A leg near the ceiling behaves by what the cache held: it may be searched twice (once more from an empty cache).
- "Search limit reached" legs with channel lines between their ends now route; others take up to about 1.5 s longer
  to say so.
- Open for the owner: the ceiling figure and a check on the phone (item 27), the road network (item 28), speed
  beyond "same route" (item 29).
- Tests: `tests/test_waterroute_memory_js.py` (search identity, paging, ceiling, known channels),
  `tests/test_viewer_robust.py` (Stop / Undo / Clear while routing), `tests/test_viewer_nav.py` (the "Too long"
  text), `tests/test_waterroute_owner_route_cases.py` (Bimini - Andros Town at 3 ft). Bench:
  `scripts/waterroute_bench/run_ab.py`.

## Amendment 1 (pg-run #259, 2026-12-06): owner answers; 200 MB; section 4's open points go to 0054
Owner answers, 2026-12-06 (~19:40 ET, box chat; owner queue items 27-30):
- Item 27, the ceiling: "200 MB now". `MEM_MAX` is 200 MB (section 2). The same work holds less (0054 section 5):
  coarse windows over 1 M cells searched through pages, the open search's arrays released before the next search,
  the tile cache trimmed to 40 MB before a leg. On the 13 bench legs only Bimini entrance -> Matthew Town (783 km) at
  3 ft now asks for a point between (at 256 MB it ended "search limit reached").
- Item 28, the road network: built as bank connectors, decision 0054 (PROPOSED). "No, don't override satellite data."
- Item 29, speed: "Propose only, I decide". Route-changing speed-ups are proposed in the owner queue, not shipped.
- Item 30 and the two charted 1 dm cells on the tracks: "Route around them"; the chart stays as is. Point 2 is the
  Andros Town channel entrance; 4 ft is a lower bound.
Section 4's correction (the red at 4 ft, the route off the tracks): the red over water the pack holds at the slider
came from diagonal steps past a shallow corner in the least-shallow search, fixed (0054 section 1); legs the open
search gives up on try the connectors before the least-shallow search (0054 section 4). What stays red on Bimini ->
Andros Town at 4 ft is the charted column at lon -78.1667 (owner item 31; a band-edge artefact, fixed in the build by
pg-run #308, 0049 amendment 2026-12-06).

## Note (pg-run #293, 2026-12-06): Chromium slider re-route "Failed to fetch" fixed
Seen in #246: in Chromium on the pack server, Gun Cay -> Bimini -> Morgan's Bluff at 4 ft, then the slider to 6 ft,
ended "Route not recalculated: Failed to fetch". Not the router (diagnosis #291): Chromium revalidated a depth range it
had cached (If-None-Match, 304) and handed the page an empty 206, which PMTiles could not gunzip. `packArchive`
(app.js) now reads pack-server archives with `cache: 'no-store'`, the vendored PMTiles switch it already turns on for
Chrome on Windows (`FetchSource.chromeWindowsNoCache`). Packs on the device (OPFS) and WebKit are unchanged; routes
are unchanged. Map tiles still go through the default `FetchSource`; a server-side `no-store` would cover them if a
blank tile is ever seen. Test: `tests/test_viewer_reroute_fetch.py` (2 tries per browser per commit;
`GISNAV_REROUTE_TRIES=10` for the long check: 10/10 in Chromium and in WebKit; unfixed app.js fails on the first try).
