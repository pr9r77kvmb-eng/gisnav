# 0044 Water routes keep off coral and rock and prefer sand (amends 0039 and 0035 item 4)
Status: PROPOSED
Date: 2026-12-03

## Context
Owner, 2026-12-03 (docs/screenshots/owner/2026-12-03-calabash-cay-route*.{png,jpg}): a 2-point water route north-east
of Calabash Cay, Andros, at 4 ft (1.67 nm, "shoalest 1 ft", 0.67 nm red) runs through the dark coral-head field
instead of across the light open sand flat; the thin red line in the second image is the route the owner wants.
"GISnav needs to default to routing over soft sand and clear areas, not over the coral heads."

End points, from the pack's name search (Calabash Cay, -77.9108 24.8988) and the imagery matched to the screenshots:
1 = -77.9122 24.9181, 2 = -77.90174 24.89973. The router on the shipped raster (pack 0.1.14) gives the owner's route
exactly: 3.10 km, 1.23 km red, shoalest 1 ft, least-shallow fallback (no passage at 4 ft).

Cause, with numbers (routing raster cells along each line, classes from the Allen Coral Atlas benthic map, 0034):
- There is no chart here: every cell is a satellite depth (CATZOC plane 4, 0032); no ENC cell covers Calabash Cay.
- The light flat is shallower, not misread: along the owner's line the cells read 2 ft (median; 76 % under 4 ft), in
  the dark field the gaps between the heads read 3-4 ft (33 % under 4 ft along the shipped route). ICESat-2
  held-out samples within 0.1 degree (3 tracks, 3,107 samples under 3 m) show no local bias by bottom type in the
  routing depth: median error Coral/Algae -0.12 m, Rock -0.11, Rubble -0.14, Sand +0.03, Seagrass -0.06 (p90 at
  most +0.17 m). So the brief's first guess (dark bottoms read deeper) is not what moves this route; nationally
  coral and rock do read deeper (p90 +1.4 to +1.7 m, 0032), which is a reason to price them, not the cause here.
- The cost has no notion of bottom. With no 4 ft passage the least-shallow fallback (0027 amendment 1) charges every
  red cell 20 x its length whatever is under it, so the cheapest way is the one with the least red: through the gaps
  between the heads. The shipped route crosses 434 m of Coral/Algae polygons, 1.11 km of coral or rock cells.
- The atlas maps most of the owner's "sand flat" as Rubble (63 % of his line), the rest Sand 15 %, Seagrass 17 %,
  Coral/Algae 5 % (his own line crosses 101 m of two Coral/Algae polygons).

## Decision
1. Data: a third plane in the routing raster (routing/depth.pmtiles stays gisnav-depth-v1), only in tiles with
   Coral/Algae or Rock within 7 cells, or Rubble; built by `python -m gisnav.bottom routing` from 0035's
   bottom-hard.gpkg onto the same grid, on the raster that would ship (`waterroute.depth_source`: the SDB merge, or
   the ENC raster when it is newer), into data/work/bahamas/waterroute/depth-bottom.pmtiles. waterroute.ship() ships
   it while it is newer than that raster (a rebuilt depth raster drops the plane until `routing` is rerun) and adds
   `bottom` to the manifest's routing.depth entry.
   - z14: one byte per cell: bits 0-2 = cells to the nearest Coral/Algae or Rock cell (0 in one, 7 = 7 or more;
     Euclidean, rounded down), bit 3 = Rubble, bit 4 = Rock. Coral/Algae and Rock burnt all-touched (a head smaller
     than a cell still marks it), Rubble by cell centre.
   - z11: two planes, the number of Coral/Algae-or-Rock cells and of Rubble cells in each 8 x 8 block.
   - Size: 2,320 of 26,944 z14 tiles and 247 z11 tiles carry it; the raster grows from 55.56 MB to 62.30 MB (+6.7 MB,
     +12 %); build 57 s. A viewer before this change reads planes 0 and 1 only and routes as before.
2. Cost (viewer/waterrouting.js; 0039's terms unchanged): a fine cell costs step x (1 + depth + clearance + hard),
   hard = w(v) x max(margin term, rubble term):
   - in Coral/Algae or Rock h = 20 (= K, the red-cell factor); in the margin, d = 1-3 cells, h x (4 - d) / 4;
     Rubble hr = 4;
   - w(v) = 1 where the cell reads at most 2 m deeper than the slider minimum (and in every red cell), falling to 0
     at 4 m deeper, so a deep cut over rock is not avoided;
   - coarse level: (h x hard cells + hr x rubble cells) / 64 x w(deepest value), so the corridor already leaves a
     coral field the fine search could not leave inside 3 coarse cells.
   h = K means coral or rock near the slider depth costs as much again as water charted shallower than the slider.
3. What may be routed does not change: the slider test, the order "a route at least as deep as the slider first,
   else the least-shallow route" and the red drawing are untouched. The least-shallow route now minimises
   20 x red length plus the hard-bottom term, so it may draw more red to stay off coral (Calabash: 1.65 km instead of
   1.23 km), and the panel still says how much is charted shallower. New panel line: "x nm over coral or rock charted
   N ft or less (Allen Coral Atlas)" (the cells where the term applies: under slider + 4 m; N = 17 at 4 ft), and one
   help sentence. A pack without the plane routes exactly as before: the new router against the router of commit
   9eb1196 (before this decision), three south-florida legs and two legs on the released Bahamas raster (0.1.14), at
   4 and 12 ft, same coordinates and pieces.
4. Pack: a release needs the Bahamas pack re-assembled (0.1.15 or later; 0.1.14 is the release) so that
   routing/depth.pmtiles carries the plane. Not bundled, not uploaded.

## Results (Playwright Chromium on the laptop, defaults against the term switched off, same raster)
Calabash Cay at 4 ft: 2.62 km (owner's line 2.29 km: +14.4 %, inside the 15 % asked), 0 m in Coral/Algae polygons
(was 434 m), 0.01 km over coral or rock cells (was 1.11), red 1.65 km (was 1.23), shoalest 2 ft (was 1 ft). Other
sliders: 2 ft 2.32 -> 2.66 km; 3 ft (a deep route exists) 7.73 -> 11.86 km, coral or rock 4.15 -> 1.25 km;
5 ft 9.52 -> 2.32 km and 6 ft 11.35 -> 2.32 km (the old fallback wound through the heads to save red); 8 ft 2.30 ->
2.32 km. Pilot of h: 8, 10 and 15 left the route in the coral field (3.17-3.19 km); 20 and 30 put it on the flat.

Owner's Bahamas cases at 4 ft (screenshots in docs/screenshots/waterroute-bottom/, *-before.png = pack 0.1.14 as
shipped, *-after.png = the rebuilt raster served to the same viewer):

| Case | End points (lon lat) | Before | After |
|---|---|---|---|
| Calabash Cay | -77.9122 24.9181 -> -77.90174 24.89973 | 3.10 km, red 1.23, coral/rock 1.11 | 2.62 km, red 1.65, coral/rock 0.01 |
| (a) Sweetings Cay -> Moore's Island | -77.8515 26.6334 (channel N of the cay) -> -77.58102 26.31762 (Hard Bargain) | 47.3 km, red 2.65, 0 | same route |
| (b) Cat Cay -> Bimini light, east side | -79.2833 25.5607 -> via -79.23 25.69 -> via -79.235 25.775 -> -79.30061 25.72958 | 38.6 km, red 32.9 | same route |
| (c) Andros Town -> Nicholl's Town | -77.7825 24.7275 (Fresh Creek mouth) -> -78.00274 25.14644 | 56.4 km, red 1.51, coral/rock 21.98 | 60.0 km, red 2.18, coral/rock 6.88 |

- (a) Sweetings Cay lies in Sentinel-2 tile 17RQK, which 0032's routing gate left without routing depths: no water
  within 500 m of the settlement can be routed, so the start is the nearest channel that can (1.6 km). The route
  runs north of the sand bores in the deeper bank water to Hard Bargain, 1.07 x the straight line; no hard bottom
  on it, so it does not change.
- (b) The router takes the ocean side unless told; two via points keep it on the bank side. The lagoon between North
  and South Bimini is charted drying, so "the east side" means round the north end of North Bimini. The ENC charts
  the bank at 0 ft (all red) and the atlas maps no hard bottom there: nothing for this decision to change.
- (c) Outside the reef the depth data stops (GEBCO deeper than 18 m has no routing depth, 0032), so both routes run
  along the outer edge of the data, which is the fore-reef. Near Nicholl's Town the old route crossed the patch-reef
  field; the new one follows the light sand trough inside the reef (andros-town-nicholls-town-north-*.png), 7 %
  longer. Whether the reef crossings are real cuts cannot be checked: no chart covers this coast.

Bench, 10 Bahamas places (0039's six plus the four end points above), all pairs at 4, 6, 8 and 12 ft, 180 legs (32 have
a route, 4 of them at least as deep as the slider all the way; the rest cross water with no routing depth either way):
no leg lost or gained, no deep route turned into a least-shallow one; length median x 1.000, max x 1.070; length over
coral or rock where the term applies 178.8 -> 35.7 km; red 280.3 -> 282.1 km; time per leg p50 420 -> 438 ms,
p95 1,140 -> 1,107 ms, max 1,728 -> 1,963 ms, none over 2 s. Few deep legs: the Bahamas raster has little water
charted at least 4 ft between these places, so the deep search is the least tested part.

## Alternatives considered
- Use an existing tool: no free router that reads a benthic map was found; a least-cost raster like this one is the
  usual method, and the viewer already has it (0027, 0039). Not a new engine.
- Read satellite depths over coral and rock as shallower (subtract the 0032 error) in the slider test: changes what
  "at least as deep as the slider" means; the brief asks to keep it. Not chosen.
- A separate cost file (routing/bottom.pmtiles): the manifest schema's routing object admits no new key, and it is a
  second tile read per cell; a plane in the tiles that need it is smaller. Not chosen.
- h below K (8-15): the red-cell factor still dominates; the Calabash route did not move. Not chosen.
- Penalise seagrass too: the owner asked for sand and clear water; seagrass reads as accurately as sand (0032).

## Consequences
- Weakest points: (1) the route follows the atlas, not the water: where the atlas calls sand Rubble (Calabash) or
  misses heads (85 % of charted rocks have no atlas hard bottom within 100 m, 0035), the route is only as good as
  that map; (2) h was set on one case; between 15 and 20 the Calabash route flips, so it sits at the threshold
  where hard bottom near the slider counts like red; (3) where a deep route exists only through coral (3 ft at
  Calabash) it is kept and made longer to stay off coral, never swapped for red sand; (4) the coarse weight uses
  the deepest cell of a block, which can underrate a coral field with one deep hole; (5) timing is from Chromium
  on the laptop, not the iPhone.
- What would change it: the owner preferring red sand to a deep route through coral (a rule between the deep and
  the least-shallow route), a better benthic map, or legs over 3 s on the phone.
- Independent review (fresh subagent, code and this record only): no defect found in the plane offsets, the tile
  caches, A* admissibility or the no-plane path. Fixed from it: the "unchanged" test now compares with the router
  before this decision, not with the term switched off; `routing` and `ship()` now choose the source raster the same
  way (they could have shipped a stale SDB merge); the panel's foot figure was one foot off ("under 17 ft" counted
  17 ft); partial cost options no longer give NaN. Its open risk: on legs longer or narrower than the bench, the
  heavier cost could exhaust the fine search and draw red where a deep route exists; the bench above shows none
  in 4 deep legs.
- Side change: src/gisnav/paths.py now finds the main checkout from a runner worktree (<main>.worktrees/<task>), as
  the runner brief states; before, data/ and packs/ resolved to the empty worktree and pack tests skipped. Tests that
  write data monkeypatch paths.DATA; the full suite left packs/ and data/ untouched (mtimes checked).
- Tests: tests/test_waterroute_bottom.py (plane encoding and build, ship and manifest; router on synthetic tiles),
  tests/test_waterroute_bottom_cases.py (Calabash Cay and the three owner cases on the built raster; south-florida
  unchanged). Screenshots: python -c "from gisnav import routebench" (routebench.screenshots), since
  scripts/screenshots.py cannot plan routes.
