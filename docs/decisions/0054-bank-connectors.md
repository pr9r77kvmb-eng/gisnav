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
