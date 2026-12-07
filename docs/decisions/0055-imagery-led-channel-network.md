# 0055 Imagery-led channel network for the banks: design and pilot (owner item 28; builds 0051, 0053, 0054)
Status: PROPOSED
Pilot: PILOT LIVE 2026-12-07 (owner test): overlay, review candidates, pieces in the connector file; routing unchanged
(pg-run #310; see "Pilot live" at the end). Not accepted: the owner decides after the test.
Date: 2026-12-06

SCREENING: one bank, one pack version, times from single runs on a busy box. No pack format change, no rebuild, no
release. Not reviewed by an independent agent.

## Context
Owner, 2026-12-06 (box chat, about 21:30 ET): "A GISnav router note for whichever agent it should go to: the best way
to find channels using out chart is with satellite imagery and inferred depth readings, look at the pictures and infer
from the underwater features the bathymetry corroborate with nearby estimates and then pitch your way through
obstructions. This is how poorly charted waters are navigated by locals using Google Maps satellite imagery. Our
principles should be the same, we just have different sat imagery sources."

Earlier the same day (owner item 28): "it maps a 'road' network in troughs/areas where depth is shallow (less than
15feet). This allows routes to find connectors easily minimizing exposure to shallow patches yet allowing passage over
the generally shallow banks in an efficient way taking into account the draft limit set by the slider".

Read together, the principle for poorly charted water is the owner's and is decided: read the picture (continuous
dark troughs through sand; grass, heads and bars as obstructions), check the reading against nearby depths, pick a
way through. Published depths still win where they are real (CLAUDE.md); this is for where the chart is no help
(0051). What is open is how far the pipeline already works that way, what to add, and whether to ship it.

### Where the pipeline follows the principle today
- The depths come from the picture: per pixel, the median of the clear Sentinel-2 scenes, fitted to laser depths
  (0032, 0052). The router takes the estimate the map shows less 1 ft (0050), uses it where the chart is no help
  (0051) and takes it less 2 ft, flagged, where the model's routable mask (grid band 3) is off.
- Obstructions: coral and rock from the Allen Coral Atlas cost extra (0044, plane 2); charted hazards cap 3 x 3 cells.
- Corroboration exists per tile, not per stretch: each tile passes a gate against held-out laser tracks; the owner
  validated points on Little Bahama Bank (0051 item 6); owner lines hold their depth (code 8); AIS and charted
  channels are preferred (0047).
- Picking a way: the cell search already does it. Measured here on pack 0.1.23:
  - Andros Town -> Nicholls Town inside the reef at 4 ft: 56.6 km, no red, at most 0.3 km from the owner's line.
  - The owner's two tracks are closed at 4 ft on 249 fine cells in 48 runs as drawn. Looked at one by one in the
    picture, they are shoal patches the drawn line clips with deeper water beside them, flats that read 12 dm
    (estimate 5.0 ft less 1 ft, rounded down, against the 13 dm that 4 ft needs) and one dark head; 3 cells are the
    charted column of owner item 31. Single noisy pixels are not what closes them.
  - On the traced pieces (below) the centre-line as drawn is under the level on 6-9 % of the length where a way
    inside 100 m of it joins.

### Where it does not
- No shape. Every pixel is read alone. A channel narrower than about two pixels (20-35 m) mixes with the sand
  beside it and reads shoal: the tidal channels of the Joulter Cays and Fresh Creek at Andros Town show in the picture
  and in the estimate as threads, and the pack's cells do not join along them (168 km of such pieces in the pilot box).
- Bottom type. A dark head reads deep and a white sand hole in grass reads shoal; only the atlas classes correct that.
- The band 3 mask is off on 13.6 % of the water the estimate shows in the box. Since 0051 those cells route at the
  estimate less 2 ft, so the mask no longer cuts a channel outright; 8-10 % of the traced length lies on them.
- A route does not know which stretch is backed by anything but the estimate. Of 2,930 km of traced pieces whose
  cells join at 3 ft, 872 km have a laser track, an owner line, AIS traffic, a known channel or a charted depth on them.
- Seams. The routing-only tile 17RPJ meets 17RQJ with a step, and chart cell edges leave columns (item 31, #308).
- Rounding: a flat that reads 4.0 to 4.26 ft after the margin is closed at 4 ft (12 dm against 13 dm). By design.

## Decision (proposed)
### 1. One network, two tracers
The network of 0054 (bank connectors: paths between hubs through cells at or above each slider level) and the one
asked for here are the same thing and should be one file from one builder. 0054's lattice paths are its open-bank
tier: over a flat bank there is no feature to read and a straight line is what a local steers. This decision adds:
- a feature tracer for the places where there is a feature (`gisnav.channelnet`, pilot);
- a check and a class on every edge, the lattice paths included.

### 2. Feature reading
- Surface: the estimate (grid band 1, also where band 3 is off), 17 m work grid, read to 7 m, 3 x 3 median for the
  shape only.
- Trough: where the surface dips across one direction at widths of about 35 to 280 m (the Hessian's most negative
  eigenvalue at 4 scales, times the scale squared: about the cm the trough lies below its flanks). Centre-line: the
  ridge of that response, kept from 12 cm where it hangs together with 30 cm, thinned, cut into pieces of at most
  1.5 km; lines under 0.3 km dropped.
- The same filter on the picture's darkness (green band) says whether the trough shows in the photo itself.
- Obstruction classes come from what the pack has: hard bottom (atlas coral and rock, plane 2), loose estimates
  (code 9), charted cells. No new classifier for grass, heads or bars in the pilot (open, see Weak points).

### 3. Corroboration: what each edge carries
Checked on the fine cells of the routing raster the pack ships; nothing opens, closes or changes a depth.
- `strict_dm`: the highest slider level (3, 4, 5, 6, 8, 10, 15 ft) at which fine cells join the edge's two ends
  inside 100 m of it, moving through cell edges as the router does. This is "pick your way", not the line as drawn.
- `feat_dm`: the feature reading. The deepest estimate within 50 m across the trough, the median of 5 samples
  along it (one odd pixel does not break a trough; a bar 3 samples long does), less the pack's margin (1 ft, 2 ft on
  loose cells). Never above what the charted cells in the corridor allow.
- Evidence: laser bins within 60 m and their difference to the estimate, charted soundings within 250 m, an owner
  line within 150 m, share on known channel cells, AIS transits, shares on hard bottom and on loose estimates.
- Class:
  - A: cells join at 3 ft or more and a source other than the satellite estimate backs it (owner line, known
    channel, 5 or more AIS transits, 3 or more laser bins not more than 0.6 m shoaler than the estimate, or mostly
    charted cells);
  - B: cells join, estimate only;
  - C: the feature reads 3 ft or more but the cells do not join: a visible channel the per-pixel depths close;
  - closed either way: dropped.

### 4. The router
- Preferred edges: the connector search of 0054 unchanged. The slider filters cells by `strict_dm`; the fine search
  and its depth test still decide every step, so a route never runs under the slider unmarked. Fallback to the cell
  search as today.
- Class A and B feed the same plane. Class C never routes by itself (see owner questions 2 and 5).
- Whether the network is tried before the open search on long legs stays owner item 29 (numbers below).

### 5. What would ship (not shipped by this decision)
- `routing/connectors.pmtiles` of 0054, built from both tracers. Today's one plane is enough for the router; the
  proposed second version adds two planes (feature level, class) for the route's tap text and casing.
- Pilot box (1.6 x 1.3 degrees): feature pieces alone 49 KB (48,549 coarse cells); merged with 0054's connectors
  489 KB (0054 alone: 459 KB); three planes 1.26 MB. The drawing (GeoJSON of the pieces with their tags, not
  shipped) is 2.4 MB, 293 KB gzipped.
- The phone loads the z11 tiles a leg crosses (1-6 tiles of 64 KB a plane, as 0054): nothing against the 200 /
  256 MB ceiling of a leg (0053, 0054).

## Pilot (Bimini - Andros bank, -79.30, 24.60, -77.70, 25.90; pack 0.1.23)
Inputs: routing raster sha256 c8d86c37...1c4b; satellite estimate from sdb/depth10 (17RQJ, 17RRJ, 17RQH, 17RRH) and
sdb/depth-route (17RPJ); 20 m reflectance sdb/refl; laser bins data/raw/icesat2-atl24; ENC soundings; AIS 2023;
curated owner lines. Outputs in data/work/bahamas/channelnet (not in a pack).

| | |
|---|---|
| Work grid | 81.2 M cells of 17 m |
| Build, GPU filter / CPU filter | 85 s / 123 s; peak 2.5 / 2.0 GB; the two planes byte-identical |
| Trough filter on one 4096 x 4096 block | CPU 7.7 s; GPU 2.9 s through `gisnav.gpu` (0.13 s with the arithmetic on the GPU too) |
| Centre-lines | 359,153 pixels, 5,011 pieces, 3,637 km |
| Class A | 1,209 pieces, 871 km (laser 555 km, owner line 169 km, AIS 157 km, charted 69 km, known channel 44 km; a piece can have several) |
| Class B | 2,969 pieces, 2,053 km |
| Class C | 198 pieces, 168 km; by feature level: 3 ft 97 km, 4 ft 28 km, 5 ft 19 km, 6 ft 11 km, deeper 14 km |
| Dropped | 635 pieces |

Routes, the router's own code in node, cold cache, one run each. "today" = main 674b368; the others are the router of
0054 (branch runner/259, not on main) with its connectors, and with the merged file of this pilot. "first": the
network tried before the open search (a scratch change for this measurement, owner item 29). "off" = km of the route
more than 500 m from the owner's line(s) for that leg (largest distance in brackets).

| leg | ft | today | 0054 connectors | imagery-led + 0054 | 0054 first | imagery-led + 0054 first |
|---|---|---|---|---|---|---|
| Bimini -> Andros Town | 3 | 209.9 km, red 0.748, 4.4 s, 183 MB, off 192 (4.7) | 240.6 km, red 0, 2.1 s, 188 MB, off 157 (26.0) | same route length and red, 1.9 s, 187 MB | 1.4 s, 188 MB | 1.2 s, 187 MB |
| Bimini -> Andros Town | 4 | 211.3 km, red 0.756, 4.0 s, 182 MB, off 77 (4.2) | 211.3 km, red 0.017, 5.2 s, 200 MB, off 78 (4.2) | same, 4.3 s | same, 3.9 s | same, 3.7 s |
| Bimini -> Morgan's Bluff | 4 | 148.7 km, red 0.123, 3.2 s, 128 MB, off 0 (0.4) | 148.6 km, red 0.034, 3.0 s, 128 MB | same, 2.6 s | same, 1.8 s, 94 MB | same, 1.4 s, 94 MB |
| Morgan's Bluff -> Bimini | 4 | 148.8 km, red 0.156, 5.2 s, 139 MB | 148.8 km, red 0.034, 5.2 s, 143 MB | same, 4.2 s | same, 1.3 s, 87 MB | same, 1.1 s, 87 MB |
| Owner crossing, end to end | 3 and 4 | 33.5 km, red 0.017, 2.3 s, 78-80 MB, off 29 (3.2) | same, 3.0 s | same, 2.5-2.6 s | same, 0.7 s, 24-25 MB | same, 0.6 s, 24-26 MB |
| Andros Town -> Nicholls Town | 4 | 56.6 km, red 0, 0.6 s, 30 MB, off 0 (0.3) | same, 0.4 s | same, 0.4 s | 56.3 km, red 0, off 34 (2.1) | 56.6 km, red 0, off 14 (2.0) |
| Bimini -> Joulter Cays | 4 | 135.8 km, red 0.094, 6.4 s, 156 MB | 135.8 km, red 0.017, 7.2 s, 158 MB | same, 5.4 s | same, 1.6 s, 75 MB | same, 1.3 s, 75 MB |
| Bimini - Chub Cay (owner case) | 4 | 138.2 km, red 0.244, 3.8 s, 118 MB | 138.2 km, red 0.120, 4.0 s | same, 4.1 s | same, 0.8 s, 70 MB | same, 0.8 s, 70 MB |
| Great Harbour Cay -> Chub Cay | 4 | 61.0 km, red 0, 0.5 s, 83 MB | same, 50 MB | same | 62.3 km, red 0.534 | 62.3 km, red 0.534 |
| Mackie Shoal -> Chub Cay | 6 | 84.6 km, red 0.087, 3.2 s, 130 MB | 84.6 km, red 0.034, 3.3 s | same, 2.7 s | 85.5 km, red 0.034, 0.6 s, 43 MB | same, 0.5 s |

All 17 legs: `/data/runner/tasks/309/out/bench-table.md` on the box. What the table says:
- Used as 0054 uses its connectors (only when the open search runs out), the feature pieces change no route: 16 of 17
  legs have the identical route; the 17th (Bimini -> Andros Town at 3 ft) differs by 0.05 km.
- Tried first, they change one leg: inside the Andros reef the route stays nearer the owner's line (14 km of it more
  than 500 m off, against 34 km with 0054's connectors alone). No red either way.
- The differences from today are 0054's: the corner rule (less red) and its 3 ft way round. The red left at 4 ft on
  the bank crossings is the charted column at 78.1667 W (owner item 31, #308), which no network may open.
- The owner's crossing GPX is not followed (29 of 33.5 km more than 500 m off it): it is not in pack 0.1.23 (#307).
- Network first is faster and lighter on long legs (1.1-1.8 s and 87-94 MB against 3-5 s and 128-143 MB on Bimini - Morgan's Bluff) but worsens
  Great Harbour Cay -> Chub Cay (0.53 km red where the open search finds none): it cannot replace the open search as
  it stands (item 29, #304).

Class C, the visible channels: Fresh Creek at Andros Town is one piece of 1.44 km that reads 5 ft by the feature and
has cells without a value on its line; the Joulter Cays have 7.6 km; most of the rest is in the creeks and cuts of the
Berry Islands (largest cluster 14 km near 25.45 N 77.90 W). Laser against the estimate on the pieces that have 3 or
more bins: 741 pieces, 12 where the laser reads more than 0.6 m shoaler (they are class B for it); on the 29 class C
pieces with bins the laser reads 0.3 to 1.5 m deeper than the estimate (median 0.7 m; the laser depth is below the
sea surface at the pass, not reduced to the datum, and the same laser set trained the estimate).

Pictures (imagery, pieces by class, routes, owner lines, lat/lon grid), in `/data/runner/tasks/309/out/`:
`1-bank-overview-4ft.png`, `2-joulter-4ft.png`, `3-andros-town-4ft.png`, `4-owner-crossing-4ft.png`.

## Weak points
- The feature reading (`feat_dm`) can read too deep: it takes the deepest estimate within 50 m at each sample and
  does not ask that those cells join, and its median hides a bar shorter than about 50 m. That is why class C is not
  routed. What would change it: the owner confirming or rejecting a sample of class C pieces.
- Tile seams and the edge of the estimate trace as troughs (the straight line at 79.03 W and the frame of 17RPJ in
  picture 1). They carry real strict levels, so they mislead nobody's depth, but they are not features. A builder
  must mask a few pixels each side of a seam.
- "Shows in the photo" is true for 90 % of pieces at the threshold used, so it tells nothing apart yet.
- Heads, grass and bars are not classified from the picture; the atlas classes stand in. 20 m imagery cannot show a
  head under about 20 m across.
- The tracer finds little on the open bank and much on textured bottom (sand waves south of Bimini): the piece count
  says where the bottom has shape, not where a boat needs a road.
- One bank. Times are single runs beside other jobs.

## Alternatives considered
- A second, separate network file and a graph search on the phone: more code on the phone, and the fine search is
  still needed to leave and join it and to check every cell. The plane of 0054 already steers the router.
- Smoothing the routing raster (a median over satellite cells) so specks do not close a trough: the closed runs on
  the owner's tracks are not specks, and a median also removes a real small shoal. Not done.
- Routing class C by itself, flagged: it would open water on a reading that can be too deep (first weak point).
- Lowering the 1 ft margin where an edge is backed by another source: it changes a safety margin the owner set
  (0050); put as owner question 5, default no.
- Using the existing tools first (CLAUDE.md): scikit-image's ridge filters and skeletonize would replace `valley`
  and `thin`, but it is not in the environment and the two functions are 40 lines; `gisnav.gpu` runs the filter.

## Consequences
- Nothing ships and no pack changes. `gisnav.channelnet` is a pilot module wired into nothing; its outputs are in
  data/work/bahamas/channelnet.
- If the owner takes the defaults: the tracer and the edge classes go into 0054's builder after #304's whole-Bahamas
  numbers, class C pieces go to the owner's channel review (0048) as candidates, and item 29 is decided on #304's
  table.
- Tests: `tests/test_channelnet.py` (the centre-line follows the trough; the strict level is what the cells join,
  through edges, inside the corridor; one odd sample against a bar; a charted cell is never read open; the plane is
  a 4-connected chain in the connectors format; GPU and CPU give the same lines).

## Pilot live, 2026-12-07 (owner test; pg-run #310)
Owner, 2026-12-06 (box chat, about 21:50 ET), on the pilot above: "It should get pushed regardless, I want to test it
live tomorrow morning", then "Both" (this network and the whole-Bahamas connectors of 0054 / #304 live in the app).
Owner questions 1-3 above are overtaken; 4 (network first) and 5 (margin) stand. What ships with the next Bahamas pack
(the conductor's 0.1.24 rebuild; nothing was rebuilt or released here):
- `routing/channelnet.json`: the overlay "Channels traced from imagery (pilot)", the A / B / C pieces of the pilot box
  with class, strict level, feature level, least depth on the line, backing sources (`channelnet.overlay`, format
  gisnav-channelnet-overlay-v1). 1.31 MB, 224 KB gzipped (estimate above: 293 KB).
- `routing/connectors.pmtiles` (format gisnav-connectors-v2): the connectors of 0054 as staged, plus plane 1 in the
  tiles the traced A / B pieces cross (their strict level). Plane 0 is byte for byte the staged file, so every reader
  of plane 0 sees 0054 unchanged. Pilot box with #259's connectors: 517 KB (0054 alone 459 KB), 65 of 93 tiles get
  plane 1. Class C is in no plane.
- `channelnet.ship` at assemble, after `connectors.ship`. The trace must be of the raster the pack ships (sha256);
  when it is not (#308 changes the raster), assemble traces the pilot box again on the pack's raster (measured: 247 s,
  2.7 GB peak, with the input cache rebuilt; 85-123 s with it warm). A failed trace stops the assemble with the
  command to run; `GISNAV_CHANNELNET=off` ships neither file change.
- Manifest schema: `routing.connectors` (0054 had none, so a pack with connectors failed validation) and
  `routing.channelnet`.
- Viewer: one switch in the Menu, "Channels traced from imagery (pilot)", default on, kept per pack. On: the overlay
  (green A, blue B, orange dashes C; a tap gives class, least depth and source) and the router's connector search
  reads plane 1 as well (`Depth.pilot`, waterrouting.js). Off: no overlay, plane 0 only (exactly 0054), and the water
  legs re-route.
- Channel review (0048): the 198 class C pieces (167.8 km) are candidates (source imagery-trace, confidence low) in
  their own area "Channels traced from imagery, closed by the pack (pilot)"; none routes until the owner accepts it.

Router behaviour is 0054's: the pieces are more connectors for the fallback search, the fine search still tests every
cell against the slider. Bench, pack 0.1.23 raster with #259's pilot connectors, one cold node run each, box busy
(times 1.1-1.7 x #309's): the route is identical with the pilot on and off on 14 of 15 legs; Bimini -> Andros Town at
3 ft is 0.05 km shorter with it on (240.57 against 240.62 km, no red either way), as in the pilot. Slider check
(owner, 2026-12-06): no piece drawn un-red crosses a cell the router's own surface puts under the slider, on any leg,
on or off; against the raw satellite estimate, 3 isolated cells (single 17 m pixels, 106-120 cm against 130 cm, 1.5-4.2
m on the router's fine cells there), no runs, 24 cells on owner lines. Full table and pictures:
/data/runner/reports/gisnav-wire-channel-network-live-opus.md (box).
Weak points added: the overlay covers the pilot box only (the whole-Bahamas connectors do not get plane 1 elsewhere);
the tile seam at 79.03 W still traces as a false trough (it carries a real strict level); 198 candidates is a long
review list.
