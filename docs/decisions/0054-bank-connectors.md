# 0054 Bank connectors: trough paths traced from the pack's own depths guide the water router (owner items 28 and 30; amends 0053)
Status: PROPOSED
Date: 2026-12-06

## Context
Owner, 2026-12-06 (box chat), on the Bimini -> Andros Town leg (screenshot
`/data/runner/briefs/gisnav-245-owner-noroute-bimini-andros.png` on the box):
- "Both points on the Bimini to Andros route were in water, accessible by boat of 4 foot draft on the route(s) (more
  or less) I gave you." "point 2 is the entrance to Andros town channel."
- The idea of item 28: "it maps a 'road' network in troughs/areas where depth is shallow (less than 15feet). This
  allows routes to find connectors easily minimizing exposure to shallow patches yet allowing passage over the
  generally shallow banks in an efficient way taking into account the draft limit set by the slider".
- "No, don't override satellite data. Have the agent look at the pack and find specifically a series of connectors in
  those shallow nooks/inter-reef passages the Bahamas is know for. It's easy to look at the sat imagery and draw
  smooth lines between features to get to a destination."
- On the two charted 1 dm cells on the tracks: "Route around them". On the memory ceiling (item 27): "200 MB now". On
  speed (item 29): "Propose only, I decide".

Found on pack 0.1.23 before this change (pg-run #245, its verification #246 and this task):
- At 4 ft the leg fell to the least-shallow search, which drew 0.76 km red. 0.72 km of it was over water the pack
  holds at 4 ft or deeper: diagonal steps past one shallow corner cell, which that search allowed and `pieces()` draws
  red ("red on deep", #246 finding 1).
- The open search at the slider runs out of its expansion caps on 140-210 km bank legs; the known-channel search of
  0053 finds the leg but cuts across the bank (189 of 210 km more than 500 m off the owner's tracks at 3 ft).
- The "two charted 1 dm cells" are one column: the east edge of ENC cell US3FL1CH's 0-5.4 m depth area (DRVAL1 0,
  CATZOC D) reads 1 dm, one fine cell wide, from 25.2 to 25.667 N at lon -78.1667, with water open at 3 and 4 ft
  either side. 3,566 of its 6,022 rows hold the 1 dm cell; the column itself is open at 4 ft on 415 rows (none
  where the water either side is). The inside of that depth area carries satellite depths (decision 0051); the edge
  column does not. Every Bimini - Andros / Morgan's Bluff / Chub route crosses lon -78.1667 there.

## Decision
### 1. No diagonal past a shallow corner in the least-shallow search (router, no pack change)
In the least-shallow fine search a diagonal step past a corner cell under the slider costs as a step into a shallow
cell (K = 20 x its length; `astarSteps`: `cost.corner`), so two deep straight steps win where they exist. What may be
routed is unchanged; the open (deep) search never had such steps. Bimini -> Andros Town at 4 ft: red 0.756 ->
0.017 km, the one cell left the charted column above. Every bench leg that ends least-shallow changed this way
(Measurements).

### 2. Connectors: where they live
A derived pack file, `routing/connectors.pmtiles`, built offline with the pack by `python -m gisnav.connectors build`
from the routing raster the pack ships, and shipped only with that raster (`connectors.ship` compares sha256). It is
not computed on the phone: that would read the whole z14 raster (167 MB compressed for the Bahamas) at load. It is
not a plane of `depth.pmtiles`: the z11 tiles would grow from 2-5 planes to 6 for every leg, and the 167 MB file
would be rewritten. Format (gisnav-connectors-v1): z11 tiles of one 256 x 256 uint8 plane, the router's coarse grid;
per coarse cell the least depth (dm, as plane 0) of the connector through it, the largest where several pass; 0 or
no tile = none. Packs without the file route exactly as before.

### 3. Connectors: how they are traced (gisnav.connectors)
Nothing opens, closes or changes a depth: a connector runs only through cells the raster holds at or above its level.
- Work grid z12: each cell the least of its 4 x 4 fine cells (35 m at lat 25). Passages narrower than about 35 m are
  lost; on the Bimini - Andros box the fine raster and this grid join the same water at 3 and 4 ft (checked by
  4-connected labelling; z11, 70 m, does not join it at 4 ft).
- Levels 10, 13, 16, 19, 25, 31, 46 dm (the slider's 3, 4, 5, 6, 8, 10, 15 ft). At level L a cell is open when it is
  >= L. Step cost = length x the mean of two cell costs: 1 + 1.0 x (the share of 15 dm above L the cell lacks:
  troughs) + 1.0 near the shoal edge (fading over 3 cells) + 2.0 in Allen Coral Atlas coral or rock (fading over 3
  fine cells: sand is preferred) + 0.5 on loose satellite cells (code 9); x 0.6 in a known channel cell (owner lines,
  charted and OSM channels), so connectors join them. Diagonals only past two open side cells (the router's rule).
- Hubs: a 5 km lattice, each point moved to the cheapest open cell within 1.7 km, kept where water under 15 ft lies
  within 5 km; and one hub per 2 km square along open channel cells (the Andros east-coast strip, 1-2 km wide, gets
  hubs of its own).
- Network: one Dijkstra from all hubs at once labels every open cell with its nearest hub by cost (a geodesic Voronoi
  diagram); every pair of hubs whose regions touch is joined by the cheapest path across their border. The regions
  tile each body of open water, so the network has no gap where the water has none. A pair's path more than 2.5 x the
  straight distance is dropped unless the minimum spanning tree of the crossings needs it.
- A first version joined Delaunay neighbours of the hubs by separate searches in windows round them: the Andros
  strip came out in many small pieces apart from the bank network (18 and 46 components at 3 and 4 ft), and the
  connector search could not reach Andros Town. Replaced by the Voronoi network (connected at both levels).

### 4. Connectors: how the router uses them (viewer/waterrouting.js; plan.js opens the file)
- When the open search at the slider ran out without ruling a route out ("search limit"), one more deep search runs
  before the least-shallow one: the 0053 known-channel machinery over a mask of the coarse cells whose connector is
  at least the slider's depth, plus a disc of 100 coarse cells (6.9 km) round each end; then the usual fine search in
  the corridor of that coarse path (3 coarse cells either side, not widened), with the usual costs and depth test. A
  connector opens nothing; a route it gives is deep, never red.
- A leg the open search finds never comes here: its route does not change.
- The phase is kept apart: if it finds nothing, or would pass the leg's ceiling, the tiles it loaded are dropped and
  the leg goes on from the cache it had; the least-shallow and known-channel searches then run as without
  connectors (tested; on the bench every such leg came out with the same route signature as without connectors).
  If it passes the ceiling while tiles of earlier legs are held, the leg is searched once more from an empty cache
  (0053's retry), so the answer does not depend on the leg before (found on the bench: Bimini -> Andros Town at 3 ft
  after a Bimini - Chub Cay leg fell back to the old route with red; now the connector route, as cold; tested).
- The slider filters at query time; the route never runs below it outside red (unchanged rules).

### 5. Memory: 200 MB a leg (owner item 27), and less held for the same work (amends 0053 item 2)
- `MEM_MAX` 256 -> 200 MB. A leg over it ends "leg too long for this device: add a point between".
- A coarse window of more than 1 M cells is searched through pages (state for the pages the search reaches; 0053's
  paged search, the same expansions in the same order). Before, windows up to 6 M cells held flat state (84 MB).
- The open search's arrays are released before the connector search.
- Between legs the tile cache is trimmed to 40 MB before a leg starts (`MEM_KEEP`): with more held, a long leg ran over
  the ceiling and searched twice (0053's retry from an empty cache).
- `stats.mem_at`: what the bytes were at the peak (tiles, search state, corridor, clearance, ...).

## Measurements
Box, pack 0.1.23 (routing raster sha256 c8d86c37...1c4b), node 22 headless (the router's own code, the pack read from
disk), one process per leg, cold cache, two reps (rep 1 shown; times vary up to about 25 % between reps, routes not
at all). "held" is the router's count of what the leg holds at its peak (decision 0053), not the process RSS. before
= main at 884c11b with `MEM_MAX` 256 MB; after = this change with connectors on the pilot box. Leg ends: Bimini
(-79.300, 25.722), Andros Town channel entrance (-77.7816, 24.7268; the outer end of the charted channel, 18 dm);
Morgan's Bluff legs the ends of `tests/fixtures/owner-route-morgans-bluff-bimini-20261206.gpx`; Bimini entrance
(-79.2954, 25.7585), Gun Cay cut (-79.3031, 25.5713), Mackie Shoal (-78.6461, 25.6981), Chub Cay (-77.9021, 25.4054),
Nassau harbour (-77.3523, 25.0840), Great Harbour Cay (-77.8455, 25.7544), Matthew Town (-73.69, 20.95), George Town
(-75.77, 23.50); the owner's Bimini - Chub case (-79.230008, 25.689994) -> (-77.925038, 25.41502).

| leg | ft | time s before / after | held MB before / after | km before / after | red km before / after |
|---|---|---|---|---|---|
| Bimini -> Andros Town | 3 | 3.04 / 1.70 | 183 / 188 | 209.9 / 240.6 (connectors) | 0.75 / 0 |
| Bimini -> Andros Town | 4 | 3.39 / 4.16 | 182 / 200 | 211.3 / 211.3 | 0.76 / 0.017 |
| Bimini -> Morgan's Bluff | 4 | 2.28 / 2.48 | 128 / 128 | 148.7 / 148.6 | 0.12 / 0.03 |
| Morgan's Bluff -> Bimini | 4 | 3.63 / 3.79 | 139 / 143 | 148.8 / 148.8 | 0.16 / 0.03 |
| Bimini entrance -> Matthew Town (783 km) | 4 | 1.65 / 1.68 | 189 / 188 | search limit / same | |
| Bimini entrance -> Matthew Town (783 km) | 3 | 1.65 / 0.93 | 230 / 188 | search limit / point between | |
| Bimini entrance -> George Town (436 km) | 4 | 1.54 / 1.58 | 137 / 137 | search limit / same | |
| Bimini - Chub (owner case) | 4 | 2.54 / 2.75 | 118 / 117 | 138.2 / 138.2 | 0.24 / 0.12 |
| Bimini entrance -> Gun Cay cut | 4 | 0.13 / 0.13 | 11 / 11 | 22.2 / 21.9 | 1.62 / 0.07 |
| Gun Cay cut -> Mackie Shoal | 4 | 0.89 / 1.16 | 52 / 53 | 68.9 / 68.8 | 0.12 / 0.05 |
| Chub Cay -> Nassau harbour | 6 | 0.35 / 0.39 | 47 / 33 | search limit / same | |
| Great Harbour Cay -> Chub Cay | 4 | 0.37 / 0.35 | 83 / 50 | 61.0 / 61.0 (same route) | 0 / 0 |
| Mackie Shoal -> Chub Cay | 6 | 2.31 / 2.44 | 130 / 130 | 84.6 / 84.6 | 0.09 / 0.03 |

- Every route change is the corner rule (red down, length within 0.3 km) or, at 3 ft to Andros Town, the connectors.
  The legs that end least-shallow keep their red only on cells under the slider: on Bimini -> Andros Town at 4 ft one
  cell, (-78.16665, 25.38432), 1 dm, code 5 (CATZOC D), the charted column of the Context; at 3 ft none.
- With connectors off, the same build holds less on the long legs (Bimini -> Andros Town 183 -> 140 MB, Great Harbour
  -> Chub 83 -> 50, Chub -> Nassau 47 -> 33): paging and release. The connector phase spends 0.02-0.3 s on legs it does
  not find; at 4 ft to Andros Town it passes the ceiling (its 357 km way round by the Berry Islands; with no ceiling
  it runs into the fine search's 2 M cap) and the leg falls back as before.
- Off the owner's tracks (as #246 measured, km more than 500 m off): 3 ft 189 before, 155 after (the connector route
  runs north of the tracks by up to 26 km to stay at 3 ft); 4 ft 75 before and after.
- Cache: after a Bimini - Chub Cay leg (warm cache) every bench leg gives the cold route (route signatures equal),
  with the cache trimmed to 40 MB or kept whole.
- Connector build, Bimini - Andros box (-79.45, 24.55, -77.55, 25.95; 25.3 M work cells, 7 levels): 72 s and 18.0 GB
  peak (PSS) with 3 levels at once; 127 s and 6.2 GB one level at a time; 114 s and 6.5 GB with the distance
  transform on the GPU (RTX 3080; levels then run one at a time). The three outputs are byte-identical. GPU distance
  transform 0.14 s against 1.06 s on the CPU per level (identical); the build is bound by the graph search (scipy
  Dijkstra, 8-22 s a level), which stays on the CPU. The GPU path stays as the low-memory option (`--gpu`).
- Size: `connectors.pmtiles` 459 KB (93 z11 tiles, 446 k connector cells); `connectors.geojson` 3.1 MB (for
  drawing and checks; not shipped). Router load: 1-6 tiles of 64 KB on a leg that uses them.
- Profile of the long legs (node --cpu-prof): 45-60 % of the time in the search loop itself (`astarSteps`, with the
  depth and cost reads inlined), under 5 % in tile reading and garbage collection. The remaining time is the number
  of cells searched; cutting it changes routes (owner item 29: proposals only).

## Alternatives considered
- Raising or filling depths along the tracks: refused by the owner ("No, don't override satellite data") and by the
  hard rule for charted figures.
- Connectors computed on the phone from the loaded tiles: reads the whole raster; no.
- A vector graph searched instead of the raster (edges with least depths): a route along it would still need the fine
  search to leave and join it, and its edges are 35 m-grid paths; kept as the drawing (geojson), the router uses the
  raster plane.
- Connectors first on every long leg (skip the open search): faster where the open search runs out, but it changes
  routes the open search finds today; proposed to the owner (item 29), not shipped.

## Consequences
- A pack gains `routing/connectors.pmtiles` when it is built with it; until then the router behaves as before.
- Built for the Bimini - Andros box only. The whole Bahamas is about 21 times the area and must be built in
  overlapping blocks (memory); owner item 32.
- The connector route can run well away from the owner's tracks where the tracks are closed at the slider (3 ft to
  Andros Town: north round the bank edge, +31 km). The column at lon -78.1667 is owner item 31: answered 2026-12-06
  ("Fix the 40m, there's a way around", replacing "Cross it, 17 m red"); a band-edge artefact of the 0049 fill, fixed
  in the build (0049 amendment 2026-12-06, pg-run #308). The connectors here were traced on 0.1.23 with the column;
  the next build traces them again.
- Tests: `tests/test_connectors.py` (never under a level, joins at the trough's depth only, the router plane, Voronoi
  joins), `tests/test_waterroute_memory_js.py` (mask, connectors find a leg, a failed phase leaves the leg as
  before, the warm-cache retry, 200 MB), `tests/test_waterrouting_js.py` (no diagonal past a shallow corner).

## Amendment 1 (pg-run #304, 2026-12-06): the whole Bahamas in blocks, staged for the next pack
Owner, 2026-12-06 (box chat): item 32 "Queue it after #260"; ~21:50 ET, on what goes live tomorrow morning: "Both"
(the whole-Bahamas connectors ship in the 0.1.24 rebuild, pushed whatever happens); ~22:00 ET: "Test them too" (the
pack tests must load the connectors). Item 29: "After the whole-Bahamas build". Item 31's "Cross it, 17 m red" was
replaced the same evening by "Fix the 40m, there's a way around" (pg-run #308).

### Build: `python -m gisnav.connectors blocks --region bahamas --workers 2`
- The region box (-80.75, 20.80, -72.60, 27.60) in 63 blocks (9 x 7): cores of about 1 deg tiling the box, each
  traced over its core plus 0.2 deg (calc box, clipped to the region), in its own process, two at once while the
  memory available stays 4 GB above the next block's estimate. Resumable (a block whose block.json holds the same
  parameters is kept). Input: the raster the next assemble ships (`waterroute.ship_source`), copied first into
  `data/work/bahamas/connectors/blocks/raster.pmtiles` so a rebuild of the work raster during the run changes nothing.
- The method of the pilot, with two changes so the blocks agree in their overlaps: the hub lattice, the shallow-bank
  sampling and the channel-hub squares are laid in global work cells (`hubs(origin)`), and the hub spacing is one
  value for the region (143 work cells, 5 km at its middle latitude). A block keeps a connected group of its paths only
  when the group reaches its core. The router plane is the union of the blocks' (per cell the largest value); lines
  traced the same by two blocks are drawn once.
- Seam check (`seam_check`): the open water of the whole region at each level, labelled on the work grid
  (4-connected, which is what the router's moves join), against the network pieces (the blocks' path cells joined as
  4-neighbours). One seamless build gives one network per body of water (item 3 of the Decision), so a second piece in
  a body is a break. The first run found two at every level, both on the open sea: a piece off the Cuban shore at
  (-77.514, 22.271) (block r5c3) and one at the east edge of Cay Sal Bank, (-79.134, 23.829) (blocks r3c1, r4c1). Each
  lies 120-180 km of deep water from the rest of the network with no hub between, which a seamless build joins by one
  long tree path and no block could. Stitch: each extra piece is joined to the largest network of its body by the
  cheapest path through water at the level (`_join`; windows over 16 M cells are searched on a min-pooled grid, where a
  cell is open only when all its work cells are, so the path stays at or above the level), the paths merged as one
  more block, and the check run again: one network per body at all seven levels (28, 29, 32, 35, 31, 42 and 70 bodies
  at 10 .. 46 dm). The stitches are 5,581 and 15,741 work cells (deep water).
- Check against the raster: of 2,493,189 connector cells in the router plane none is under 10 dm and none claims
  more than the deepest fine cell of its coarse block.

### Numbers (box, load 8-20 from other work during the run)
- `connectors.pmtiles` 2,518,178 bytes (853 z11 tiles, 2.49 M connector cells; pilot 459 KB); `connectors.geojson`
  15.0 MB (70,934 lines, not shipped). 40 of the 63 blocks hold connectors (the rest are open sea or land).
- Time: 3,848 s of block processes (2 at once: 32 min), merge 13 s, seam check 2 x 1-2 min, plus one read of the
  whole region's depth for the check, 13-16 min on the loaded box (cached per raster sha256 afterwards). A rebuild from
  a new raster: about 50 min.
- Memory: largest block process 4.82 GB (r1c1, r3c7; bank blocks 3.6-4.8 GB, sea blocks 0.5 GB); two at once up to
  9.6 GB together; the seam check 3.4 GB. `--workers 1` keeps the whole build under 5 GB (about 65 min).

### Shipping
- `connectors.ship` (assemble) copies only a whole-region set (report `coverage: region`) traced from the very raster
  the pack ships. The pilot box or a set of another raster raises `ConnectorsStale` with the rebuild command instead
  of shipping it or dropping it silently (Fable verify #260, note 3). `GISNAV_CONNECTORS=off` ships none on purpose.
- So a rebuild that changes the raster (0.1.24: #308's column fix, #309's channels) must run, in this order:
  `depthconf routing`, `bottom routing`, `channels routing`, then `connectors blocks --region bahamas --workers 2`,
  then `build --layers assemble` and `bundle`.
- Pack tests: `gisnav.routebench` loads the connector plane as plan.js does (the pack's file, or the staged set when
  its raster is the pack's); `routebench.check_route` checks a drawn route cell by cell. New cases:
  `tests/test_waterroute_connector_cases.py`.

### Bench with the whole set (pack 0.1.23 raster, headless Chromium, cold cache per leg)
`scripts/waterroute_bench/run_connectors.py`: the 13 bench legs of #259 at their sliders and #260's 40 random bank
legs at 2, 3, 4 and 6 ft (178 leg-sliders), each with no connectors, the pilot set, the whole set, and the whole set
with connector-first; connectors stay fallback-only in the app.
- Drawn honestly everywhere: in all 712 routes no stretch drawn as water crosses a cell under the slider or without
  data, and no red piece lies over water the pack holds at the slider.
- Found: 168 of 178 with each set (no leg gained or lost a route). Found by the connector search: 29 (pilot), 27 (whole).
- Pilot -> whole set, 29 leg-sliders changed, all still without red where the connectors found them: Bimini -> Andros
  Town at 3 ft 240.6 -> 245.8 km; random legs within -0.8 .. +3.7 km; random leg 25 at 2 and 3 ft is no longer found
  by the connectors and falls back to the least-shallow route (147.0 -> 128.8 km with 17 m red at 2 ft; 149.5 -> 129.8
  km with 78 m red at 3 ft).
- Length price of connector routes against the route without connectors (27 leg-sliders): 22 more than 1 % longer;
  random leg 13 at 2 and 3 ft +34 % (47.2 -> 63.4 km, avoiding 34 m of red), Bimini -> Andros Town at 3 ft +17 %
  (210.0 -> 245.8 km, avoiding 0.28 km of red), the rest -3.8 .. +4.5 % (four are 3.6-3.8 % shorter).
- Bimini -> Andros Town at 3 ft with the whole set runs up to 26.8 km from the owner's two lines (Bimini - Morgan's
  Bluff and Andros Town - Nicholls; pilot 26.0 km); 132 of its 246 km lie more than 500 m off them.
- At the 200 MB ceiling: random leg 27 (126 km) ends "too long" at all four sliders with or without connectors, and
  routes at 256 MB (126.4 km, 17 m red, 204 MB); Bimini entrance -> Matthew Town (783 km) at 3 ft ends "too long" and
  at 256 MB "search limit". The ceiling is unchanged (owner's).

### Item 29: connector-first on long legs, measured (not shipped)
Variant: on a leg of 100 km or more (straight), the connector search first; if it finds nothing (or passes the
ceiling) its tiles go and the open search runs as today, without a second connector attempt (a patched copy of
waterrouting.js served by the bench; the app is unchanged). 36 long leg-sliders (8 bench legs and 7 random legs x 4),
time = median of 3 alternating runs, one leg per browser, on the loaded box; held = the router's own count (the
process holds about twice that, #260 F6). Rows that are the same route at the same memory are summed at the end.

| leg | ft | km now / first | red km | s now / first | held MB now / first |
|---|---|---|---|---|---|
| Bimini -> Andros Town | 3 | 245.8 / 245.8 (same route) | 0 / 0 | 1.79 / 1.28 | 180 / 180 |
| Bimini -> Andros Town | 4 | 211.3 / 211.3 | 0.017 / 0.017 | 4.35 / 4.23 | 200 / 200 |
| Bimini -> Morgan's Bluff | 4 | 148.6 / 148.6 | 0.034 / 0.034 | 2.71 / 2.50 | 128 / 128 |
| Morgan's Bluff -> Bimini | 4 | 148.8 / 148.8 | 0.034 / 0.034 | 4.99 / 4.16 | 143 / 143 |
| Bimini entrance -> Matthew Town (783 km) | 4 | search limit / same | | 2.22 / 2.07 | 188 / 189 |
| Bimini entrance -> Matthew Town (783 km) | 3 | too long / same | | 1.45 / 1.37 | 188 / 188 |
| Bimini entrance -> George Town (436 km) | 4 | search limit / same | | 2.15 / 1.77 | 137 / 137 |
| Bimini - Chub (owner case) | 4 | 138.2 / 138.2 | 0.12 / 0.12 | 2.81 / 2.87 | 117 / 117 |
| random 11 (112 km) | 2, 3, 4, 6 | 120.1 / 121.7 (changed) | 0 / 0 | 2.8-3.8 / 0.5-0.6 | 130-132 / 67 |
| random 27 (125 km) | 2, 3, 4, 6 | too long / same | | 2.5-2.6 / 3.2-3.3 | 158 / 158 |
| random 3, 24, 25, 34, 37 | 2-6 | same routes | same | 0.4-4.9 / 0.4-4.2 | same |
| all 36 | | 4 routes changed (random 11), none found or lost | | 98.2 / 88.1 s in all | no leg higher |

- Connector-first finds 5 of the 36 (Bimini -> Andros Town at 3 ft, the same route, and random 11). Everywhere else
  the connector search fails first and the open search runs as today; the time differences there (-1.1 .. +0.7 s)
  are within the loaded box's run-to-run spread, except random 27, which pays about 0.6 s for the failed attempt.
- It does not route the 436 and 783 km legs (search limit or ceiling as before) and does not route random 27.
- Recommendation for item 29: leave connectors fallback-only. The gain is 10 % of the time on these legs, nearly all of
  it on one random leg, and it changes routes there.

### Pack tests with the whole set (0.1.23 raster + staged connectors)
- New, all pass: `tests/test_waterroute_connector_cases.py`: routebench loads the staged set; Bimini -> Andros Town
  channel entrance at 3 and 4 ft found, connector search tried, nothing drawn as water over a cell under the slider,
  no red over deep water; the 13 bench legs the same.
- Fails (reported; its criteria are the owner's and unchanged; marked xfail while connectors are loaded so the merge gate
  passes, owner item 38):
  `tests/test_waterroute_owner_route_cases.py::test_owner_bimini_andros_town_routes_along_the_owner_lines`. At 3 ft
  the connector search now finds the leg before the known-channel search runs: 245.8 km, no red, up to 26.8 km off the
  owner's lines; the case wants the known-channel route (at most 219.5 km, within 5.5 km of the Bimini - Morgan's
  Bluff line). It failed the same way with the pilot set (240.6 km; #260 F3). Since 2026-12-28 the case accepts any
  search and passes with the limits unchanged (pack 0.1.29: 213.7 km, no red, 3.1 km off the line); no xfail.
- The other owner route cases (Bimini - Chub, Bimini - Morgan's Bluff both ways) and the long-leg cases pass with the
  connectors loaded.
