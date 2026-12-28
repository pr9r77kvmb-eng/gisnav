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

## Amendment (owner, 2026-12-05, box conductor session): the GEBCO gap opens along the owner's lines
The text above is unchanged.
- Asked: item 5 filled GEBCO deep water so that routes could cross between banks, but its second condition keeps
  every deep cell more than 500 m from any cell with a value, so no route can reach the deep water from a bank
  (router verification 2026-12-05, finding 3: on the shipped raster the Great Bahama Bank and the Tongue of the Ocean
  are separate components). Options put: open the gap along the owner's lines; open it where GEBCO deepens steadily
  from a routed cell of 5 m or more; or keep it and say that a crossing needs a tap on each side.
- The owner answered: "Open along owner lines".
- Rule (gisnav.deepwater.bridge, run after the item 5 fill):
  - Lines: the owner-channel lines of curated/bahamas-channels-owner.geojson (0048; caution lines and waypoints are
    not routed) and the passages of curated/passages.geojson, each with the corridor the owner lift already uses
    (15 m either side, cell centres).
  - A run of no-data cells along a line is bridged when routed water lies at one end and GEBCO deep water at the
    other. Runs between two banks, between two deep basins, ending at land or at the end of the line stay closed.
  - The cells that open are the no-data cells of that stretch's corridor that no published figure touches: depth area,
    dredged area, charted land or unsurveyed area, depth contour, a sounding or a hazard in the cell or its 8
    neighbours, the pack's OSM land mask, and the owner's own shoal, drying, coral and caution warnings. A cell with
    a value never changes (published depths win; the 3 x 3 hazard rule holds).
  - Value: the shoaler of the two ends, and never deeper than the line's own depth where it states one. Plane-1 code
    8 (owner), as for every cell that holds a depth on the owner's word. The map does not change.
  - All or nothing: where a hazard, land or a warning cuts the corridor's full width, the run opens no cell and the
    build report lists it (bridge_blocked).
  - Away from the owner's lines the 500 m gap stays closed.
- Measured 2026-12-05 on the box's depth-filled.pmtiles (0.1.22 chain; bridge only, nothing written, 7 s, 0.3 GB):
  46 lines, 6 runs bridged, 1,567 cells in 7 tiles, none blocked. All 6 are on the two passages: Haulover Inlet -
  Bimini (503, 520 and 525 m) and Haulover Inlet - West End (762, 792 and 777 m). So the Florida Straits join the
  Bimini bank and the bank at West End.
- Not yet met: none of the 44 owner-channel lines reaches GEBCO deep water.
  - 14 cut lines end in routed water 2.0 to 4.2 km short of it (Adderley 2.4 km, Conch 2.2 km, Highborne 2.6 km,
    Nassau east entrance 2.5 km); a straight extension would cross 0.8 to 2.4 km of no data.
  - Nassau harbour west entrance ends inside the gap, 338 m short.
  - Tongue of the Ocean, Exuma Sound and the Providence Channels therefore stay cut off from the Great Bahama Bank,
    Nassau, the Exumas, Eleuthera and Abaco until those lines reach deep water. Extending a line past where the owner
    drew it is the owner's call (owner queue item 18).
- Tap text: a bridged cell reads as the owner's (code 8) with the bank end's depth. The owner vouched for the line,
  not for that depth.
- Needs the Bahamas routing rebuild (depthconf, bottom, channels routing; then pack and bundle): long job
  routing0123:bahamas, held.
- Tests: tests/test_deepwater_bridge.py (synthetic bank, gap and basin: the JS router crosses only with the line and
  inside its corridor; hazards and land stay closed; no other cell changes).

## Amendment (owner item 42, 2026-12-07, laptop chat): code 9 flagged only under the need + 1.5 ft
- Owner: "Flag under need + 1.5 ft". Item 2's "flags every open code-9 cell, whatever the slider" becomes: an open
  code-9 cell is flagged (yellow, "Outside checked range", and the flag cost) only where its routed depth (the estimate
  less 2 ft) is under the slider + 1.5 ft (waterrouting.js looseFlagMax). Deeper code-9 water keeps the orange inferred
  casing and the tap text. Why: verify #331 finding 3, 93-100 % of the yellow on the Andros legs was code 9 at least
  twice the slider.
- Viewer only; no pack rebuild. Tests: test_waterrouting_js.py, test_viewer_nav.py, test_waterroute_reef_js.py.

## Amendment (owner item 30, 2026-12-28): a bridged gap is labelled "bridged, inferred"
- Owner, 2026-12-28, "Yes to all" to "extend and relabel the channel lines". The bridged cells (2026-12-05 amendment) said
  "owner's observation, high confidence", although their depth is copied from the bank end: the owner vouched for the line, not for a depth.
- `deepwater.bridge` writes plane-1 code 11 (`CONF_BRIDGE`) in them, not 8. Which cells open and their values do not change.
- They carry the marks of inferred water. Tap card: "bridged, inferred ... Not measured", low confidence, in orange. Route: amber edge;
  yellow under the slider + 1.5 ft, with the flag cost of loose satellite water; a line of their own in the route details; "bridged" in the headline. Symbols page and route legend name them.
- Code 8 stays for depths the owner gave (0049, 0050).
- Takes effect with the next Bahamas build. A viewer older than this reads code 11 as "source unknown to this app version", inferred, low confidence.
- Proven on a scratch copy of pack 0.1.29: 6 runs, 1,566 cells, all now 11, no depth value changed.
- Tests: test_deepwater_bridge.py, test_viewer_nav.py (test_bridged_water_is_inferred_never_the_owners).

## Amendment (owner item 90, 2026-12-28): 14 cut lines run out to the deep water
- Owner, 2026-12-28, "Agreed on recs", to: extend the 14 lines that passed, leave out Nassau east, Egg Island and Harbour Island. The proposal and its checks: docs/research/2026-12-28-channel-line-extensions-proposal.geojson.
- The lines got the proposed end points and no depth; the rule of 2026-12-05 opens the gaps, code 11 marks them. No rule changed.
- New optional field `caution` of an owner line: a few words the tap card adds ("outer end bridged, inferred"; at Highborne and Warderick Wells also "coral heads, go by eye").
- Takes effect with the next Bahamas build. What it opens and what stays closed: docs/research/2026-12-28-next-bahamas-build-routing.md.
- Tests: test_channel_line_extensions.py (no pack needed), test_channel_line_extensions_pack.py.

## Amendment (owner, 2026-12-28): one short line north of Great Isaac
- Owner, 2026-12-28, "Yes to all", to: "Bahamas: add a line of about 500 m north of Great Isaac, marked 'inferred', so Nassau to Bimini works in the next map".
- New owner line `own-great-isaac-north` at 26.0947 N, 78.9005 to 78.8943 W, no depth stated, `caution` "bridged, inferred". It joins the charted
  deep water west of the gap with the GEBCO deep water east of it by the rule of 2026-12-05; code 11 marks the 509 m it opens. No rule changed.
- Takes effect with the next Bahamas build. Routes and checks: docs/research/2026-12-28-next-bahamas-build-routing.md.
- Tests: the Great Isaac cases in test_channel_line_extensions.py and test_channel_line_extensions_pack.py.

## Amendment (owner item 92, 2026-12-28): two short lines, off Andros Town and off Chub Cay
- Owner, 2026-12-28, "Yes", to: "May I add the two lines, marked "bridged, inferred", off Andros Town and Chub Cay to the next Bahamas build if they pass those checks" (the checks of the 14 lines, and a scratch-pack trial).
- New owner lines `own-andros-town-east` (24.7393 N, 77.7436 to 77.7370 W) and `own-chub-cay-southwest` (25.4068 N 77.9388 W to 25.4040 N 77.9464 W), no depth
  stated, `caution` "bridged, inferred". They open 563 and 709 m between our satellite depths outside the reef and the GEBCO deep water. No rule changed.
- Why there, the checks and the routes: docs/research/2026-12-28-next-bahamas-build-routing.md. Takes effect with the next Bahamas build.
- Tests: the "short line" cases in test_channel_line_extensions.py and the last two in test_channel_line_extensions_pack.py.
