# Bimini - Chub Cay dog leg (owner, 2026-12-04)

Reader: the owner, and whoever next edits router-born owner lines or the channel_review legs.

## What the owner saw
On the Bahamas pack the computed Bimini - Chub Cay route ran east along the north of the Great Bahama Bank, turned
south, ran due east, then turned north-east into the Northwest Channel. Its straight legs lay on the dotted rectangle
of the chart. Screenshot with the owner's red line: `docs/screenshots/owner/2026-12-04-bimini-chub-route-redline.png`.

## Cause
- The dotted rectangle is the coverage edge (M_COVR) of NOAA ENC cell US3FL1CH: lon -79.2 to -78.1667, lat 25.2 to
  25.6667.
- The route followed the owner channel `rt-bimini-chub-bank` (curated/bahamas-channels-owner.geojson). The channel
  plane (decision 0047, item 3) is a band, not a pull: cells 1-32 cells (about 280 m) from a channel cost twice as
  much, fading to the normal cost at 64 cells; cells in the channel and cells beyond 64 cost the normal amount. A
  route that reaches the channel keeps to it because leaving it means crossing the dearer band (and channel cells
  carry no coral cost, 0050 item 3). Nothing draws a route towards a channel from farther away.
  (Corrected 2026-12-05, router review: this line said cells beyond 2 x 32 cells cost twice as much.)
- That line was the 2026-12-03 router candidate of `channel_review`. The owner kept it as the router line on
  2026-12-04 (39823c4). It was built in two flawed ways:
  - Via a fixed point in open water. `LEGS` routed it through (-78.55, 25.5). The line ran due south along -78.55 to
    that point, then due east along 25.5 N to the cell's east edge.
  - On the raster from before decision 0051. There, US3FL1CH's wide 0-5.4 m band read 0.1 m and its 5.4-9.1 m band
    read the 5.4 m floor. The line ran 26 km along the cell's top edge (25.6667 N) and along that band's edge.
- On the current raster (0.1.21, with 0051 satellite fills) there is no seam at 4 ft. Evidence plots are in
  `out/bimini-chub/` (git-ignored): the depth, the depth-source code, the cells and the routes.
- The router run without the channel plane already lands within 2.6 km of the red line.

## Fix
- `rt-bimini-chub-bank` was rebuilt, as the owner's red-connector edit of 3c7e28c was
  (`scripts/oneoff/bimini_chub_redline_2026_12_04.py`). It has three parts:
  - The router's leg from Bimini to the red line's west end, on the pack raster with the channel plane off.
  - The red line (45.0 km).
  - The earlier line from the Northwest Channel to Chub Cay.
- Before: 151.5 km, median 15.1 ft, 1.5 km under 4 ft, 1.8 km without a depth. After: 138.5 km, median 15.7 ft,
  0.3 km under 4 ft, none without a depth.
- `channel_review.LEGS` no longer has the open-water via point.
- Rebuilt locally only: `gisnav.channels build` and `routing`, then assemble. The local pack is Bahamas 0.1.22.
  Nothing was bundled, uploaded or tagged. A release is the owner's (docs/release-packs.md).
- The state before the fix is kept in `data/work/bahamas/x/before-bimini-chub-fix/`.

## Red line georeferencing
- Method: 44 white sounding figures were found in the screenshot and matched to the pack's ENC soundings (US3FL1CH).
  An affine transform was fitted from pixels to EPSG:3857.
- Residual on 43 points (1 rejected, a label the route line overlaps): RMS 39 m, median 24 m, max 123 m. Leave-one-out:
  RMS 42 m, max 134 m.
- Independent check: the fit puts the corners of the purple owner line within about 1 px (50 m) of where the screenshot
  draws them.
- Reference line: `tests/fixtures/bimini-chub-owner-redline.geojson`.

## Test
`tests/test_waterroute_owner_route_cases.py`, on the pack raster at 4 ft with the app's defaults. The route passes if:
- it stays within 500 m of the red line and back;
- its length over the red line's span is 0.95-1.05 times the red line's length;
- it has no straight leg longer than 5 km within 1.5 deg of due N-S or E-W inside the red line's longitudes;
- at most 2 km of it lies within 250 m of an ENC cell edge;
- it is 141 km or shorter, with under 0.5 km drawn red.

Results:

| Line | Max offset from red line | Length ratio | Axis-parallel legs | Near cell edges |
| --- | --- | --- | --- | --- |
| Old line | 9.2 km | 1.27 | 38.5 km | 30 km |
| App route before | 12.0 km | 1.11 | 38.2 km | 1.8 km |
| App route after (138.2 km) | 68 m | 1.003 | none | 1.7 km (crossings) |

## Other routes
- The channel plane changed in 180 of 124,127 tiles, all inside lon -79.28 to -77.87, lat 25.32 to 25.80.
- Only routes across the Great Bahama Bank between Bimini / Cat Cay and the Northwest Channel / Chub Cay can change.
  Cat Cay - Bimini east and the other stored Bahamas cases still pass their baselines.

## Long-leg search limit (2026-12-05)
- Problem: without an owner line the router found no Bimini - Chub Cay route at its defaults. Legs over 120 km had a
  coarse cap of 500 k, and each coarse search needs about 615 k there.
- Change (viewer/waterrouting.js `coarseCap`):
  - Up to 120 km straight line: 700 k, as before.
  - Beyond: 700 k x km / 120, at most 2 M. Bimini - Chub Cay is 134.4 km and gets 784 k.
  - Once a long leg's coarse search hits its cap, its later coarse searches get 500 k. A hopeless long crossing
    therefore costs one scaled search more than before, not four.
  - A heuristic weight of 1.2 on the coarse search was tried and dropped. It cut the coarse expansions to 43 k, but its
    corridor gave a 145 km route and hit the fine caps.
- Test: `tests/test_waterroute_long_leg_cases.py`. It runs on the pack raster with `rt-bimini-chub-bank` taken out of
  the channel plane, in a temporary copy (`channels.routing_without`).
  - Result: found, 139.4 km, 0.30 km red, length ratio 1.03 over the red line's span. A flat 2 M cap gives the same
    route.
  - It does not keep to the red line: up to 7.1 km north of it in mid-bank, against the 500 m tolerance. This is the
    cost model's choice, not the search limit's. With the channel plane off the route is 138.4 km, 2.6 km off.
    Recorded as a strict xfail.
- Bench at 4 ft on the Bahamas pack: the 15 legs of the 6 bench places plus the owner leg, on the pack and on the
  fixture. HEAD and this change ran in the same session, on a box loaded by CFD (load 13-15), so times are inflated
  and noisy.
  - No route found by HEAD changed.
  - Newly found:
    - Bimini - Chub Cay without the owner line: 139.4 km.
    - Bimini entrance - Great Harbour Cay: 156.75 km, 0.31 km red.
    - Bimini entrance - Chub Cay without the owner line: 157.3 km.
  - Hopeless legs (to Nassau, Gun Cay - Great Harbour Cay): coarse expansions go from 2.0 M to 2.4-2.7 M, and time
    from 2.0-3.3 s to 3.0-4.5 s on the loaded box.
  - Legs under 120 km run exactly as before. Miami - Florida Bay: same expansions and route; HEAD took 5.1 s and 3.9 s,
    the change 4.0 s and 3.8 s, all over the 3 s limit on this box.
  - Owner leg with the line: unchanged at 138.18 km, about 10-11 s here (laptop about 4.6 s). Most of that time goes
    to the 4 ft search failing at the fine level (widen 27: 1.75 M expansions) before the least-shallow search finds
    the route.

## Cap state per search mode (2026-12-06, router review fix batch B)
- Problem (both reviews, proven on synthetic legs of 124.5 and 128 km): the "later searches get 500 k" rule counted
  caps for the whole leg. A deep search that hit its cap left the least-shallow search 500 k from its first window,
  so a leg whose least-shallow coarse search needs 672 k (under its 726 k cap) was "no passage through charted water".
- Change: `findPath` counts the caps of its own mode. Each mode gets the scaled cap once, then 500 k.
- Test: `tests/test_waterroute_search_js.py` (the two review legs).
- Bench (Bahamas, 15 place legs and 6 case legs, at 4, 6 and 12 ft, Chromium on the box, HEAD and the change in one
  session): no route changed. The hopeless long legs (to Nassau, Gun Cay - Great Harbour Cay) spend 0.36-0.72 M more
  coarse expansions and go from 1.5-1.7 s to 1.8-2.1 s; legs over 2 s go from 4 to 6 at 4 and 6 ft and from 5 to 7 at
  12 ft, which is the most decision 0039 allows (base + 2).
- Since the same date a coarse search that hits its cap is not repeated in a wider window (decision 0039, amendment
  2026-12-06, item 3), so the 500 k rule now applies only to the coarse searches of corridor repairs. A hopeless long
  crossing costs two scaled searches in all (1.57 M expansions at 134 km, against 2.28 M before the review fixes).
  Bench after items 1-4: the long legs to Nassau take 0.9-1.6 s, Bimini entrance - Chub Cay with the owner line 1.2 s at
  4 ft; legs over 2 s on the 15 Bahamas place legs: 2 at 4 and 6 ft, 3 at 12 ft.

## Left open
- Owner question: should the router hold the red line without the owner line? That needs a cost change (a pull
  term, cost rising with distance from a channel, is a different design from today's band); the search
  limit is not the cause. Recommended default: no change, since the owner line covers this leg.
- With the line, the route takes about 4.6 s on the laptop, over the 3 s bench limit. The cause is the failing 4 ft
  fine search, not the coarse cap.
- The review page's candidate file (`viewer/review/bahamas-channels.json`, build 5d1180a91fd2) still holds the old
  candidate until the candidates are rebuilt.
