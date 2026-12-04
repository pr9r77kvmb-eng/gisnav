# 0051 The router uses inferred depth where the chart is no help (amends 0032, 0049, 0050)
Status: PROPOSED
Date: 2026-12-04

## Context
Owner, 2026-12-04, chat: "make sure the router knows to use inferred data when no other data is available close by or
if the other data looks prohibitively bad". The same day the owner sent a screen recording of east Andros: "the route
did not populate when I selected point 1 and two, I expect a squigly line to connect the two points using the water
depth that allows for navigation, I expect it's a similar problem to the bimini area."

Measured 2026-12-04 on the 0.1.19 filled raster, sampled every 200 m:
- Along the Bimini - Chub Cay line (161 km):
  - 95 km is open on satellite depth.
  - 48 km sits at routing value 1. That is a wide ENC band (DEPARE 0-5.4 m) charted from 0 ft, with no satellite
    routing value.
  - 24 km has no data at all.
  - Only 2 km is held back by the 0049 rule (a published reading within 250 m).
- Along the Cat Cay, Gun Cay and AIS lines east of Bimini, 75-80 % sits at value 1.

Causes:
- (a) MGRS tile 17RPJ (Bimini, everything west of 79.03 W) has no depth raster. Its 0032 display verdict is fail
  ("2.1 % shoal shown > 5 m"), but its routing gate passed: false-open at most 0.09 % at 1-3 ft, under_share 0.839
  (sdb/fit-report.json).
- (b) In 17RQJ and 17RRJ, about 41 km of the Chub line has the displayed estimate (band 1) but no band 3. Band 3 is
  the routable mask: the pixel's features are outside the model's training range, or the pixel was seen by one scene.

East Andros was a different fault, now fixed in b9ff50e. The router found the route (13.5 nm, shoalest 3 ft), but
the viewer drew it under the imagery: plan.raise() and tracks.raise() looked for the first layer of order 900 or more,
and with Imagery on that is marine-overscale (1100), which the viewer keeps under the photo.

## Decision (proposed; the owner answered the questions in chat, 2026-12-04)
1. Routing-only rasters. A tile that failed the display check but passed its routing gate gives the router depths
   that the map never draws:
   - written to sdb/depth-route/<code>.tif (20 m, same bands, band 2 = 5);
   - routed as any routable satellite pixel: estimate less 1 ft, code 7, flagged under 1.5 ft below the keel;
   - only for the tiles in sdb.grid.ROUTE_ONLY = 17RPJ, 17RQL.
   Owner: "Yes, routing only". 17RQL joined after the owner's validation (item 6).
2. The estimate outside the routable mask. In a tile through its routing gate, where band 3 is off over water that the
   estimate shows, the router takes the estimate less 2.0 ft (SAT_LOOSE_MARGIN_FT):
   - plane-1 code 9 (CONF_SDB_LOOSE);
   - the viewer flags every open code-9 cell, whatever the slider, draws it with the inferred casing, and explains it
     on tap.
   Tiles whose routing gate failed give nothing. Owner: "Yes, less 2 ft, flagged".
3. "Prohibitively bad": a wide band charted from 0 ft (routing value 1, which closes every slider) is no figure. There
   the 0049 rule (no published reading within 250 m) does not hold the satellite candidate back. Everything else
   stays:
   - the 3 x 3 sounding cap and the hazard cap still apply;
   - DRVAL2 still applies;
   - no cell is ever lowered, and published figures win (CLAUDE.md).
   A band charted from 3 ft or more keeps 0049.
5. Deep water between the banks (owner: "Yes, GEBCO deep water"). The Bahamas raster held no value over Tongue of the
   Ocean, the Providence Channels or Exuma Sound, so no route could cross between banks. A cell with no value becomes
   deeper than 25 m (code 10, CONF_GEBCO) when two conditions hold:
   - the GEBCO 2026 grid reads 30 m or deeper there, with no shallower GEBCO pixel within 500 m (plus half a pixel
     diagonal);
   - no routing cell with a value (charted, satellite or owner) lies within 500 m.
   The viewer marks those stretches amber (unsurveyed) and names GEBCO on tap (gisnav.deepwater). 65 % of the GEBCO
   grid qualifies; the Chub bank, the water 1 km off the Andros reef and Nassau harbour do not.
6. Little Bahama Bank, validated by the owner on annotated screenshots (docs/screenshots/owner-validate: 24 lettered
   points along the West End - Great Sale AIS line in 17RQK and around Grand Cays and Strangers Cay in 17RQL). Owner,
   2026-12-04: "all validated except for B on Grand Cays. move that point sw 5 meters and call it good enough" (5 m is a
   quarter of a 20 m pixel). So:
   - 17RQL (fails display, routing gate passed: 1.1 % false-open at 3 ft) joins ROUTE_ONLY, like 17RPJ;
   - 17RQK (drawn; routing gate missed: 2.3 % false-open at 3 ft against 2 %) routes as a tile through its gate at 20 m
     and 10 m (sdb.grid.OWNER_GATE): band 3 is written and its loose pixels (item 2) count.
4. The map's inferred layers do not change: the switch still shows satellite depths only where 0049 allows. The
   router now uses inferred depth in places the map does not draw, and the route says so with its inferred casing,
   its flags and the tap text.

## Alternatives considered
- The Allen Coral Atlas depths for Bimini: ruled out by the owner (0034, no routing from the atlas).
- Opening every tile that failed display: 17RPH fails its routing gate too (false-open 1.2 % at 3 ft, under_share
  0.08), so that would remove the check, not use it.
- A larger margin than 2 ft outside the mask: the owner chose 2 ft.

## Consequences
- A Bahamas rebuild is needed: sdb routing, depthconf, bottom, channels, pack, bundle.
- tests/test_depthconf.py, test_inferred.py and test_waterrouting_js.py cover rules 2 and 3 and the flag.
- The route cases are re-run on the rebuilt rasters.
