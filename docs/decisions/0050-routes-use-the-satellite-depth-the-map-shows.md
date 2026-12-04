# 0050 Routes use the satellite depth the map shows (amends 0032; builds 0049)
Status: PROPOSED
Date: 2026-12-03

## Context
Owner, 2026-12-03, screen recording, east Andros (docs/screenshots/owner/2026-12-03-east-andros-route-outside-reef.jpg):
"There is a channel and navigable water for a motor boat draught 3-4 feet clears this not sweat, inside the reef line.
yet routing still goes outside when depth is 3 or 4 feet limit...", then, after the cause was found: "what we learned
is we can let the router use satelite estimates".

Measured (conductor, 2026-12-03), along the owner's line inside the reef from Staniard Creek to Fresh Creek (owner
observation east-andros-inside-reef, 18.35 km, sampled every 10 m; tile 17RRH, 10 m and 20 m rasters agree):

| length shallower than | 3 ft | 4 ft | 5 ft |
|---|---|---|---|
| displayed estimate (median model, grid band 1) | 0 km | 0.03-0.04 km | 0.62 km |
| routing model (10th percentile, band 3) | 0.30 km | 1.29-1.47 km | 2.35-2.45 km |
| routing raster (band 3, 3 x 3 minimum, whole feet down, shoalest of both resolutions) | 1.64 km | 3.38 km | 5.67 km |

No ENC covers this lagoon. The estimate agrees with the owner (a 4 ft boat passes); the 0032 stack of shoal biases
(median gap estimate - routing model 1.6-1.7 ft, then the 3 x 3 minimum and the rounding) closes the passage, and the
router runs outside the reef at 3 ft (19.4 km) and 4 ft (25.4 km) even with the owner's reviewed line in the channel plane.

## Decision (proposed)
1. Satellite cells, two thresholds (owner, 2026-12-03, chat: "It should use the estimate less a 1.5 Ft margin", then
   "The router should flag starting at 1.5ft from sat estimates and route up to 1ft tolerance"), read as: at slider
   draft D, a satellite cell is open when estimate - 1.0 ft >= D (route up to 1 ft tolerance); an open cell with
   estimate - 1.5 ft < D (under 1.5 ft of water below the keel by the estimate) is flagged: the route may use it and
   draws that stretch with a distinct thin-margin warning, and its cost carries a penalty so a clearer path wins when
   one is close. Below 1.0 ft margin the cell is shallow (red, K-cost) as today. Values in dm (no whole-feet
   rounding needed; plane 0 holds ceil-safe dm of estimate - 1.0 ft, and the flag follows from it at +0.5 ft).
   Conductor's reading, taken as the default while the owner is away; the owner may correct it. The 10th-percentile model and the 3 x 3 minimum leave the routing path. Shoalest of the
   two resolutions stays (both estimates). Pixels outside the model's training range or seen by one scene stay
   unrouted, as in 0032.
2. Routes over satellite depth keep their marking (0049 owner direction: orange casing for inferred depths), so a
   leg that relies on an estimate is visible.
3. The tile gate stays, re-measured on the estimate: per tile, the held-out false-open rate of the estimate at
   1.0-3.0 m (samples predicted that deep that are more than 0.3 m shoaler). Reported to the owner per tile; a tile
   is not dropped by this decision (the owner chose estimates over the gate's caution), but the report names any
   tile far worse than the rest.
4. Owner depths (observations, review depths) still lift inferred cells along the owner's own lines (task
   owner-depth-over-satellite), never a published figure.

## Consequences
- Many Bahamas routes over satellite water shorten and come inside reefs and banks; the bench (0039, 0044, 0047
  cases) is rerun and the changes listed.
- Measured risk is reported, not hidden: the false-open table per tile goes into this decision.
- Jobs after the code: sdb layers (routing raster), depthconf routing, channels routing, assemble, bundle; release
  is the owner's (0014).

## Questions for the owner (default taken if unanswered)
1. Margin: answered (owner, 2026-12-03, chat): "It should use the estimate less a 1.5 Ft margin." Measured on the
   east Andros line (18.35 km): floor(estimate - 1.5 ft) is shallower than 3 ft for 0.25 km and than 4 ft for
   0.93 km (routing raster today: 1.64 and 3.38 km); the owner's 4 ft observation along that line covers the rest.
