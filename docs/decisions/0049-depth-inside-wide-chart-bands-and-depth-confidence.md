# 0049 Depth you can read: owner and satellite depths inside wide chart bands, depth confidence on the map and on tap (amends 0027, 0032, 0044, 0047)
Status: PROPOSED
Date: 2026-12-03

## Owner direction (2026-12-03, chat): simpler, supersedes the display part below
"I was thinking something simpler... upon closer inspection the pack coverage is quite good. Maybe we just find a way
of increasing visibility of depth contours and readings... only in places where depth readings are missing, not just
sparse, we should give our best inference contours and measures and that text should be in orange and they should
only appear when toggled so it is clear that those are inferred... we can call it include inferred features, this may
apply to inferences we make on land packs too."

Revised plan (replaces the confidence wash, colour schemes a/b/c and questions 1, 4 and 5 below):
1. Published depths read better, always on, every marine pack (and lake depths): darker, thicker depth contours,
   contour labels from a lower zoom and closer together, larger soundings. Nothing published is hidden or changed.
2. One switch, "Include inferred features", off by default (remembered like the other layer settings). It shows
   every layer marked inferred (style metadata gisnav:inferred), marine or land. Inferred contours, contour labels
   and spot depths draw in orange (light mode a dark orange with a white halo for sun; night mode a lighter orange),
   so a figure in orange is always an inference and a figure in the usual colour is always published.
3. Inferred depth figures appear only where published readings are missing, not merely sparse (definition: owner
   question A). Inside a charted depth band they stay within its limits (CLAUDE.md, published depths win).
4. The tap readout (depthinfo.js) stays and names the source; an inferred value reads in orange there too.
5. Land: no land layer is an inference today (searched the style fragments and pipeline); the switch is generic, so
   a future inferred land layer joins it by its metadata.

6. Owner, same day: "we should also get rid of individual layer filtering. Just the presets and enhanced/inferred
   features." The layer menu keeps the presets (Default, Boating, Hiking, Ownership, Imagery; src/gisnav/config/presets.yaml)
   and the one inferred-features switch; the per-group checkboxes and up/down order buttons go, and the legends show
   for the active preset. Four groups sit in no preset today and would become unreachable: Bottom type (on by default),
   inland-zones (on by default), Slope angle (off), Data quality (CATZOC) (off). Owner question D.

### Owner questions on the revised plan (default taken if unanswered)
A. "Missing": (default) no published sounding or depth contour within 1 km; or the current satellite-depth extent,
   wherever no harbour, approach or coastal chart (band 3+) exists. The build reports the area under both.
B. Router: (default) uses inferred depths exactly where the switch would show them, whether or not the switch is on,
   with the route's orange casing over those legs; or never routes on inferred depths (charts and your own lines only).
C. Your own observations (Bimini channel 20 ft, approach, coral heads 8-16 ft, the South Bimini caution cut): (default)
   stay always visible in Channels, as they are your measurements; or move under the switch.
D. Groups in no preset: (default) Bottom type and inland-zones join Boating; Slope angle joins Hiking; Data quality
   (CATZOC) leaves the menu (the orange inferred figures replace it). Or name another home for any of them.
Owner answer to B (2026-12-03, chat): "what we learned is we can let the router use satelite estimates": the
   router uses inferred depths (decision 0050: the displayed satellite estimate, not the 10th-percentile model).
Questions 2, 3, 6 and 7 below keep their defaults unless the owner answers them.

### Built and measured (2026-12-03, task inferred-features-switch; defaults A-D taken, owner unanswered)
Code only; no pack rebuilt (jobs at the end of this section).
1. Published depths (marine.style, terrain.json): depth contours day #2f5680 (was #6f8fae), night #6f93bd (was
   #3e5878), width 0.7 / 1.1 / 1.5 / 2.0 at z8 / 12 / 14 / 17 (was 0.4-0.9); contour labels from z10 (was z12),
   every 220 px (was 350), Semibold 11-14 px with a 1.6 halo; soundings 10.5-15 px (was 9-11) with a 1.2 halo. Lake
   depth contours and labels the same way. Contrast of the day contour on the 3-6 ft fill 3.3 (was 1.5). Filters,
   zooms and visibility of every published layer unchanged (tests/test_presets.py).
2. Switch: viewer "Include inferred features" under View, off by default, remembered per pack like the view; it shows
   every layer with metadata gisnav:inferred true inside the active view's groups (generic: no land layer has it
   yet). compose() ships inferred layers hidden. All sdb.json layers are inferred; their contours, labels and spots
   are day #9a3d00 with a white halo (and a white casing under the contours), night #ffad5c. #b34700 was tried first:
   1.6:1 on the 0-3 ft fill, too weak for lines. WCAG ratios of #9a3d00: 6.5 on white, 5.1 on pale sand, 2.1 / 3.0 /
   4.2 on the 0-3 / 3-6 / 6-12 ft day fills (the casing carries the line there); #ffad5c 5.2-10 on every night fill.
   Phone screenshots (docs/screenshots/inferred-features/, `python -m gisnav.depthconf screenshots`, Boating view,
   switch off / on, tap readout open; the packs' own data with this branch's styles): at Calabash Cay the orange
   figures and contours read on the turquoise and sand imagery and vanish with the switch off. Bimini entrance and
   the coral heads show no inferred figure: 17RPJ has no accepted SDB (question 2) and today's SDB layers stop at the
   chart edge until job 1 runs. Black Point (South Florida) has no inferred layer; its published contours and
   soundings show the new weight.
3. Missing (question A default; gisnav.inferred, `python -m gisnav.inferred report`, out/inferred/<region>-extent.json,
   100 m grid): a place is missing readings when no SOUNDG, DEPCNT or DRGARE of any chart in the pack (bands 3-5) lies
   within 1 km. Inside ENC coverage an inferred depth appears only in a charted depth area, held within its DRVAL1-
   DRVAL2 (a band deeper than the depth grid holds, DRVAL1 over 327 m, gets none).

   | Region | Satellite depths (SDB) | Current extent (no band 3+ chart) | Rule A | of which inside charted bands (wide) |
   |---|---|---|---|---|
   | Bahamas | 85,832 km2 | 66,406 km2 | 82,968 km2 | 16,590 km2 (12,312) |
   | South Florida | none | 0 | 0 | 0 |

   Rule A keeps all but 27.9 km2 of the current extent (cells within 1 km of a reading just outside a chart's edge) and
   adds 16,590 km2 inside charted bands, 12,312 of it in the wide bands. Charted water with no reading within 1 km:
   Bahamas 35,719 of 54,135 km2 (20,411 of 29,667 km2 shallower than 18 m; wide bands 14,752 of 17,136 km2); South
   Florida 21,131 of 55,321 km2 (3,139 of 22,422 km2 shallower than 18 m; wide bands 1.3 of 138 km2): where South
   Florida could take inferred depths if it ever gets a satellite model.
4. Router (question B default): the same mask. sdb.layers merges satellite depths into uncovered cells only where
   readings are missing and codes them 7 ("satellite-derived") in plane 1 (was the tile's 4 or 5); depthconf's
   wide-band fill takes satellite candidates only there too (the owner's own depths are not masked, question C). The
   route draws an orange dashed casing over code-7 legs and notes "x nm over inferred satellite depths"; C, D, U keep
   the amber casing. Inside a narrow charted band the display may show a clamped satellite figure while the router
   keeps the band's DRVAL1: the router is never deeper than the display. The confidence wash, colour schemes a/b/c,
   their screenshots and the wide-band outline layers are retired (gisnav.depthconf.screenshots now shoots the switch).
5. Tap readout (depthinfo.js): the source starts "inferred: satellite-derived ..." and the depth and source read in
   orange for codes 7 (and 4 / 5 where no chart band lies under the tap: rasters merged before this change); charted
   and owner values in the usual ink; the coloured confidence dot is gone, the confidence word stays.
6. Owner observations stay in Channels, always visible (question C default): Channels is not inferred.
7. Layer menu (question D default): View lists Pack default and the presets; the per-group checkboxes and order
   buttons are gone; the legend list shows the active view's groups (and the inferred legend while the switch is on).
   presets.yaml: inland-zones joins Boating, Slope angle joins Hiking. Data quality (CATZOC) is retired (its layers
   left the marine fragment; the viewer drops them from older packs). Bottom type stays retired as the owner decided
   earlier the same day (0043: never drawn), so the D default "joins Boating" does not apply to it.
   tests/test_presets.py fails if a style group is in no preset and neither inferred nor retired.

Red-team review (fresh agent) and what changed: (1) clamping into an int16 grid wrapped DRVAL1 over 327 m into a
wrong depth: such bands now get no inferred depth (test). (2) the routing merge masked before its 3 x 3 minimum, so a
shoal just outside the mask no longer held its neighbours down: now minimum first, as depthconf does. (3) readings
just outside the region bbox were ignored: loaded 0.02 deg beyond it. (4) the display and router coverage differ in
catcov filtering: measured 0 rows with catcov 2 in both regions, so no effect today. Not changed, known limits:
traced contours and band polygons can sit up to 2 px (about 35 m) shoalward of a charted band edge, since the SDB
tracing takes a 3 x 3 minimum and smooths (spots are exact, and the error is to the shoal side); a satellite reading
shoaler than its band's DRVAL1 is shown at DRVAL1 in orange rather than dropped (question E). Cells along a coverage
edge (one cell) may show SDB where the router holds the chart (the router is the conservative side).

E. (new) A satellite reading shoaler than the chart band's DRVAL1 (or "not water" inside a band): (default) shown
   clamped at DRVAL1 in orange; or dropped there, so no inferred figure contradicts the satellite model.

Jobs (not run; packs not rebuilt), in order, then the owner's release (0014):
1. `python -m gisnav.sdb layers` (rule-A satellite layers, about 1 h with 6 workers; depth-merged routing with code 7)
2. `python -m gisnav.depthconf routing --region bahamas` (wide-band fill, satellite candidates masked)
3. assemble every pack (styles: readable published depths, inferred metadata, retired groups, presets), Bahamas and
   South Florida first
4. bundle and release, the owner's steps.

### Amendment (2026-12-03, task owner-depth-over-satellite): owner depths lift satellite-only water
Owner, 2026-12-03 (docs/screenshots/owner/2026-12-03-east-andros-route-outside-reef.jpg), Staniard Creek to Fresh
Creek, east Andros: "There is a channel and navigable water for a motor boat draught 3-4 feet clears this not sweat,
inside the reef line. yet routing still goes outside when depth is 3 or 4 feet limit". No ENC covers that lagoon, so
the fill rule above (wide chart bands only) never reached it; recorded as observation east-andros-inside-reef (4 ft).
Rule (gisnav.depthconf lift / owner_tile, run by `depthconf routing` after the band fill, pack-wide): along every
owner line with a depth (observation channels with depth_ft_min; owner-channel lines whose review depth_ft is set),
inside its corridor (OWNER_BUF_M = 15 m either side, by cell centre; where corridors overlap the shoaler owner value),
a cell whose depth is inferred only takes the owner's value where that is deeper. Inferred only: the ENC-only raster
(depth.pmtiles) has no coverage there (255), and no published figure touches the cell: band 3+ depth area or dredged
area, land or unsurveyed area, depth contour (all touched), a sounding in the cell or its 8 neighbours, a hazard cap,
or one of the owner's own warnings (observations of kind shoal, drying-flats, caution-channel, coral-heads;
depthconf.WARN_KINDS, lines and points buffered 15 m): an owner channel depth never raises what the owner flagged.
Cells filled inside wide bands keep the band rule above (owner candidates already win there, held to DRVAL2).
Never lowers a value, never touches land (0). A no-data cell (255) inside the corridor takes the owner value only if
the run of no-data cells along the line through it is at most SPECK_RUN = 24 cells (about 210 m) with water at both
ends, and it is not OSM land (the pack's land mask, which the satellite rasters leave as no data). Plane 1: 8 (owner).
SPECK_RUN was measured, not chosen first: with 3 cells the east Andros line stayed closed by runs of 1-17 cells
(up to about 150 m) near Long Cay, water the estimate reads 4-7 m deep that the satellite routing mask drops as outside
the model's training range.
Measured (evaluation build, `python -m gisnav.depthconf evaluate`, data/work/bahamas/depthconf/; decision 0050 item
4 for the table): the lift raises 550 cells (0.041 km2) in 5 z14 tiles, 129 of them no-data cells. What it overrode: 421 cells the satellite read at 3.3-4.9 ft (route value 7-12 dm,
estimate less 1 ft) and 129 no-data specks whose 10 m and 20 m estimates read 9.4 ft or more (median about 15 ft), so
no speck hid a shoal the estimate saw. (The 1696 + 949 code-8 cells near Bimini with value 1 before are the band rule
above, inside ENC coverage, not the lift.) Along the owner's
18.35 km line the length closed at 4 ft goes from 1.44 km (0050 merge) to 0; at 5 ft it stays 2.99 km (the owner
vouches 4 ft). Only east-andros-inside-reef qualifies today: the owner-channel lines carry no review depth yet, and the
Bimini observations lie inside ENC coverage (the band rule). Tests (tests/test_depthconf.py): a property test of the
rule on random tiles, and a synthetic chart with an uncovered satellite area along an owner line holding a speck, a
30-cell no-data run, ENC land, a sounding, an obstruction, a contour, deeper water and drying ground: every cell the
ENC covers and every published figure keeps its value, only uncovered cells in the corridor move, to the owner value.
On its own the lift did not bring the east Andros route inside the reef: the 0044 coral cost along the line sent it
over the outer reef flat. Decision 0050 item 3 (known channels carry no coral cost) completes it. Jobs: decision 0050.

## Context
Owner, 2026-12-03 (docs/screenshots/owner/2026-12-03-bimini-entrance-channel.jpg; curated/bahamas-owner-observations.geojson):
"feed back to be applied pack wide so you can better read and infer depth", and "you need to display more depth
information, when it is inferred or low confidence it could be red and green when high confidence? or whatever color
scheme allows for easy readings." Hard rule, same day (CLAUDE.md): published depths win; an inferred depth (SDB,
owner estimate) only fills where there is no figure or the existing one is itself inferred or low confidence, and
inside a charted band stays within that band's limits.

Why the pack reads 0 ft along the owner's 20 ft channel (measured, `python -m gisnav.depthconf owner-check`):
1. The routing raster (0027) codes a depth area by its shoal limit DRVAL1. The only chart there is US4FL2AL (band 4),
   DEPARE 0-5.4 m (0-18 ft), so every cell reads 0 ft (value 1). Its M_QUAL is CATZOC D, survey 1910-1919.
2. The SDB merge (0032, sdb.layers) fills only cells the charts leave uncovered (255), and the SDB layers stop at the
   edge of band 3+ chart coverage. So no satellite depth ever lands inside a chart band.
3. Bimini's own Sentinel-2 tile, 17RPJ, has no SDB raster at all: its local model fails the 0032 gate on the danger
   criterion alone (2.13 % of check points shallower than 3 m read deeper than 5 m, limit 2 %; MAE 0.33 m, P90
   1.50 m, bias 0.01 m all pass). The imagery is there; the model was refused.

### How much water this is (`python -m gisnav.depthconf measure`, out/depth-confidence/<region>-wide-bands.json)
A band is WIDE when DRVAL2 - DRVAL1 >= 3 m and 0 <= DRVAL1 < 3 m: the router cannot tell 1 ft from 17 ft inside it.

| Region | Depth areas (band 3+) | Wide bands | Where |
|---|---|---|---|
| Bahamas | 53,894 km2 | 17,058 km2 (0-5.4 m: 17,038) | western Great Bahama Bank, Cat Cay / Bimini to the Berry Islands and Andros (-79.3 to -78.2, 23.6-26.1 N): US3FL1BH 8,916, US3FL1CH 4,185, US3CU1EH 2,461, US4FL2AM 931, US4FL2AL 303, US4FL2BM 182 km2 |
| South Florida | 55,075 km2 | 138 km2 (1.8-5.4 m: 129) | Ten Thousand Islands (US4FL1JU / JT, 64 km2), west of Key West (US5FL4*, 43 km2), small pieces off Miami |

Accepted SDB (verdict pass / near) already exists under 14,335 km2 of the Bahamas wide bands (sampled at 100 m), its
routing depth 5.9 / 10.2 / 12.8 / 14.6 / 17.9 ft at the 5 / 25 / 50 / 75 / 95 %: it is thrown away today.

Bench routes at the owner's 4 ft (channel_cases.CASES, the 0039 / 0044 / 0047 cases; out/depth-confidence/cases.json):
bh-cat-cay-bimini-east runs 31.5 of its 38.6 km inside wide bands, 32.9 km of it red; bh-sweetings-moores,
bh-andros-nicholls and five of six South Florida cases run 0 km in them; sf-owner-miami-florida-bay runs 8.0 of 132 km.

### The owner's observations against the pack and the satellite model (out/depth-confidence/owner-check.json)
SDB columns: Bimini tile 17RPJ's own colour-to-depth models applied at the owner's features, below MLLW, P10 / P50 / P90
(the model the 0032 gate refused; 20 m and 10 m agree within 0.5 ft).

| Owner feature | Owner | Chart | Pack now | SDB median model | SDB routing model |
|---|---|---|---|---|---|
| bimini-entrance-channel | 20 ft | 0-18 ft band | 0 ft (96 %), else land | 8 / 13 / 16 ft | 4 / 9 / 12 ft |
| bimini-entrance-approach | 25-30 ft | 0-18 ft band | 0 ft | 9 / 26 / 34 ft | 8 / 24 / 32 ft |
| north-bimini-coral-heads | 8-16 ft | 0-18 ft band, one 9 ft sounding | 0 ft, no hard bottom | 10 / 15 / 19 ft | 8 / 12 / 17 ft |
| bimini-entrance-sand (shifting) | about 3 ft | 0-18 ft band | 0 ft | 5 / 6 / 6 ft (5 points) | 4 / 6 / 6 ft |
| south-bimini-north-cut (caution, sketch) | 5-6 ft max at low tide | 0-18 ft and drying | 0 ft or land | 1 / 2 / 5 ft | 0 / 2 / 4 ft |

What one site can tell: the model reads open water inside the owner's ranges (coral heads, approach median); it
reads the narrow channel about 7 ft shoal (safe side: 20 m pixels mix channel and bank); it reads the shifting sand
about 3 ft too deep (unsafe side, 5 points). What it cannot tell: an error rate (one site, a few hundred correlated
pixels, depths given as ranges with no stated datum or tide), nor anything about other tiles. Calibrating the model
on these depths would fit noise, so it is not done; the observations validate only, and the sand reading supports
the gate's refusal of 17RPJ. The owner's channel (20 ft) and approach (25-30 ft) are deeper than the chart band's
18 ft limit; the chart is a 1910-1919 survey, so the owner is probably right, but the hard rule keeps 18 ft.

## Decision (proposed)
1. Fill rule (gisnav.depthconf, `routing`): in a cell whose centre lies in a wide band, whose routing value is still
   the band's DRVAL1 value (no sounding, hazard, land or dredged area made it anything else) and which touches no
   DRGARE and no other depth area, the value becomes max(old, min(candidate, smallest DRVAL2 of the wide bands
   touching it in whole charted feet, shoalest sounding in the cell and its 8 neighbours, hazard cap of the cell)). Candidates, best first: the owner's depth (observation channels buffered 15 m and the
   owner-channel lines with a depth: their minimum depth; coral-head areas: their minimum depth; never a caution
   channel, a shifting shoal or drying flats), then an accepted SDB routing depth (pass / near tiles only; the
   shoal-biased routing band with the same 3 x 3 minimum as the 0032 merge). Plane 1 of a filled cell carries its
   source: 7 satellite inside a band, 8 owner. A fill never lowers a value, never leaves the band, never passes a
   charted sounding or hazard, and never touches a narrow band, a dredged area or uncovered water
   (tests/test_depthconf.py: property test on random tiles and a chart with every published object kind).
   The filled raster, data/work/<region>/waterroute/depth-filled.pmtiles, sits between the SDB merge and the 0044 /
   0047 planes (waterroute.depth_source prefers it while it is newer than the raster it was built from).
   Evaluation build (data/work/bahamas/depthconf/depth-filled-eval.pmtiles, 188 s): 13,627 km2 take satellite depths,
   4.19 km2 the owner's, in 3,152 z14 tiles. Checked against the merged raster on every tile: 0 cells shoaler, 0 cells
   changed that were not at their band's DRVAL1 value, 0 cells above 18 ft, plane 1 changed only to 7 or 8, other
   planes untouched. These checks follow from the rule's construction; the red-team review below is what tested it.
   Effect on the benches (first evaluation build), same raster without the 0044 / 0047 planes on both sides: bh-cat-cay-bimini-east red
   32.9 -> 31.2 km (the owner's lines; 17RPJ gives no satellite depth there); the others unchanged (they cross no
   wide band in the Bahamas). South Florida has no SDB and no owner depth: nothing is filled there.
2. Owner observations become data: the three owner lines enter curated/bahamas-channels-owner.geojson through
   `python -m gisnav.channel_review adopt-observations` (the 0048 merge; ids obs-<id>, so the review page shows them
   accepted): bimini-entrance-channel (20 ft) and bimini-entrance-approach (25 ft) as owner-channel, which the router
   prefers (0047 channel plane); south-bimini-north-cut as owner-caution, drawn dashed with its note on tap, never
   routed and never a depth candidate, its note asking the owner to redraw the 30 m sketch on the review page. The
   coral-head area enters the hard-bottom layer and plane (0044) as Coral/Algae with source owner, less what the
   Allen Coral Atlas already draws there (bottom.owner_hard).
3. Display: the Data quality (CATZOC) group draws depth confidence in Okabe-Ito colours, readable with every common
   colour-vision deficiency and never red (red marks the shallow stretches of a route): high (A1, A2, owner) blue
   #0072B2, medium (B, satellite) sky blue #56B4E9, low (C, D, U, a wide band alone) orange #E69F00; labels read
   "Survey B medium". Wide bands get a dashed orange outline and the label "Chart band 0-18 ft: depth inside not
   known". The route's amber casing (0027 item 3) covers plane-1 codes 4-7; 8 (owner) is not amber.
   A tap on water shows "Depth here": depth, source and confidence with a coloured dot, from the routing raster and
   the chart band at the point (viewer/depthinfo.js), e.g. "18 ft, owner's observation, held inside the chart band
   0-18 ft, high"; "0 to 18 ft (the router uses 0 ft), chart depth band only, survey zone D: the depth inside is not
   known, low"; "12 ft, satellite-derived (Sentinel-2; typical error 0.3-0.5 m, 1 point in 10 off by 1.5 m or more), held inside the chart band 0-18 ft,
   medium".
   Phone screenshots for the owner to choose from (docs/screenshots/depth-confidence/, `python -m gisnav.depthconf
   screenshots`): Bimini entrance, the Bimini coral heads, Calabash Cay and the Black Point channel (South Florida),
   each in scheme a (blue / sky / orange, recommended), b (grey density, no hue) and c (red / green, the owner's first
   idea, shown beside the route's red), with the tap readout open. The owner lines in them are a preview overlay
   until the Channels layer is rebuilt (jobs below).

### Red-team review (fresh agent, before this was called done) and what changed
1. Overlapping depth areas: a narrow band under a wide one would let a cell fill past the narrow band's limit.
   Measured: 0 km2 of overlap in the Bahamas (the chart merge keeps the finest band per place; 254 shared edges).
   Guard added anyway: a cell touching any other depth area or a DRGARE is excluded, and the cap is the smallest
   DRVAL2 of every wide band touching it.
2. A sounding capped only its own cell (hazards cap 3 x 3). Changed: a sounding caps its cell and its 8 neighbours.
3. SDB accuracy inside the wide bands had not been measured. Measured on the 0032 held-out check points of the
   accepted routing tiles (out/depth-confidence/sdb-inside-wide-bands.json; 239,804 points, 10 tracks inside the
   bands): MAE 0.28 m, bias -0.04 m, danger (under 3 m read over 5 m) 0.04 % median model and 0.03 % routing model,
   better than outside the bands (0.36 m, 0.24 %). But on the shallowest flats the routing depth reads at least
   0.5 m too deep at 22 % of the points truly under 1.2 m (3.3 % outside the bands), almost all in tile 17RQH
   (23,149 shoal points); 4.2 % under 1.8 m, 0.6 % under 2.4 m. So at a 3-4 ft slider a route over code-7 flats can
   be open where the water is about 1 ft shallower; question 7. Routes over code 7 carry the amber casing.
4. The owner's 15 m buffer overrides a shallower satellite reading and is not clipped to the line's own water body.
   Kept (the owner's knowledge is the ground truth the task names); land and charted objects still stop it. The
   owner checks the lines on the review page (question 6).
5. Staleness: the filled raster now also yields to a newer marine-full.gpkg, owner file or SDB grid report
   (waterroute.fill_inputs), so a rejected owner line or a re-gated tile cannot keep feeding the pack.
6. The tap readout said "fit error about 0.5 m" (the MAE); it now also says 1 point in 10 is off by 1.5 m or more.
Not changed: DEPCNT contours are not read (assumed, not measured: S-57 contours bound DEPARE, so the edge guard
excludes their cells);
the SDB 3 x 3 minimum stops at z9 block edges, as in the 0032 merge.

## Alternatives considered
- Keep DRVAL1 inside wide bands (status quo): 17,058 km2 of the Bahamas reads 0 ft; the owner's complaint stands.
- Use the band's middle or DRVAL2: invents depth with no evidence and breaks "published depths win" in spirit
  (a 0-18 ft band can hold a drying bar).
- Let SDB replace the band (no clamp): breaks the hard rule where SDB reads deeper than DRVAL2 (the approach, 26 ft).
- Accept 17RPJ for Bimini inside bands only: the clamp does not touch the failure mode (shallow water read deep);
  the owner's sand reads 3 ft too deep. Not done; question 2.
- Calibrate the SDB model with the owner's depths: one site, ranges, no datum: would fit noise (Context).
- Red / green as the owner suggested: about 1 in 12 men cannot tell them apart, and red already means "shallower than
  your boat" on a route. Shown as scheme c for comparison.
- Show confidence with fill patterns only: needs new sprite images per palette and reads poorly at phone scale; the
  dashed outline plus label carries the wide band instead.

## Consequences
- Routing on the western Great Bahama Bank changes from "0 ft everywhere" to satellite depths held under 18 ft; route
  shapes there will change once the jobs run. The amber casing marks those stretches (code 7).
- The pack keeps every published figure; the vector chart is unchanged; plane 1 means "how this cell's depth is
  known" (1-6 CATZOC, 7, 8) rather than CATZOC alone.
- A newer SDB merge or ENC raster makes depth-filled stale, and it is skipped until `depthconf routing` reruns.
- Jobs (not run here; packs not rebuilt), in order, then the owner's release (0014):
  1. `python -m gisnav.depthconf routing --region bahamas` (about 3 min) -> depth-filled.pmtiles
  2. `python -m gisnav.bottom build` then `python -m gisnav.bottom routing` (owner coral heads in the layer and plane 2)
  3. `python -m gisnav.channels build --region bahamas` then `python -m gisnav.channels routing --region bahamas`
  4. assemble bahamas and south-florida (style: the Data quality group's colours and wide-band layers; routing entry
     note "filled")
  5. `python -m gisnav.channel_review candidates` (the review page shows the owner lines accepted)
  6. bundle and release, the owner's steps.

## Questions for the owner (each with the default taken if unanswered)
1. Colour scheme: a, b or c? Default a (blue / sky blue / orange).
2. Bimini's satellite tile 17RPJ fails the 2 % danger limit at 2.13 %. Keep it out (default), or use it inside wide
   bands only? Recommended: keep it out; the owner's lines carry Bimini.
3. Your 20 ft channel and 25-30 ft approach exceed the chart band's 18 ft (a 1910-1919 survey). Default: held at
   18 ft (published depths win). Allow an exception for your own observations under CATZOC D charts? Default no.
4. Turn the Data quality group on by default? Default: off, as now.
5. Draw satellite contours and spots inside wide bands too (only those shallower than the band's DRVAL2)? Default:
   not now; the tap readout and the router carry it.
6. Redraw south-bimini-north-cut (a 30 m sketch), and draw the docks (12 ft) and the drying flats east of the
   channel, on the review page; check that the 30 m corridor of your two lines is all channel. Default: they stay
   as they are.
7. Satellite depths on the shallowest flats (red-team item 3): fill as proposed with the amber casing (default), or
   fill only where the satellite routing depth is 6 ft or more (the flats under 6 ft keep 0 ft)? Recommended: the
   default if you route at 5 ft or more; the 6 ft floor if you often run 3-4 ft over the bank.

## Owner answers (2026-12-04, chat): "Accept all defaults"
Questions A-E (and 2, 3, 6, 7 above) take their stated defaults. Status stays PROPOSED until the owner sets it.

## Owner direction (2026-12-04, chat): one view
"Remove the channel review button. Get rid of pack defaults. Just mesh perfectly the boating and hiking view so I have
only 1 view. ... The only two toggles should be for imagery and inferred features." Built: no View menu and no "Pack
default"; the viewer draws the Boating and Hiking groups together, Hiking now with land ownership (owner, same day:
"Land ownership matters, especially out west in public lands"); an Imagery switch puts the photo above fills and relief and below every line, figure, mark and label, so where
the photo has no tiles the map under it still shows; the channel review button is gone (`?review=channels` still opens
the review). Both switches are off by default and remembered per pack.

## Owner answer (2026-12-04, chat): question A is 250 m
"I thought we did the sat sounding to no data within 250M." and "We discussed 0049 last night before I went to bed, I
noted 250m." The note did not reach any session transcript on this machine, so the 1 km default had been built.
`gisnav.inferred.MISSING_M` is now 250 m: an inferred depth shows, and the router may use it, where no published
sounding, contour or dredged area lies within 250 m. Bahamas rebuilt from the satellite layers (0.1.19).

## Amendment (2026-12-06, pg-run #308; owner: "Fix the 40m, there's a way around"): band edge cells
The routing raster burns depth areas all-touched (the shoalest wins), but the fill burnt a wide band by cell centre
and skipped every cell another depth area touches (red-team guard 1). So a wide band's edge cells kept its DRVAL1: at
a band charted from 0 ft, a 1-cell wall at 0 ft wherever the band's edge falls inside a cell. Owner item 31 was one:
US3FL1CH's 0-18 ft area (LNAM 022645980BCF1923, CATZOC D) ends at lon -78.166662, 3 m into a z14 cell whose centre is
outside it; east of it the charts give nothing and the satellite merge fills, west of it the fill does, the cell
between kept 1 dm for 30 km (25.37-25.63 N). Its north edge against the 18 ft area did the same for a row at
25.6347 N. Pack 0.1.23: 75,198 such wall cells in the Bahamas (cells under 4 ft with a chart code and 4 ft or more
on both sides), 641 runs of 10 cells or more, the longest 76 km and 68 km.
Changed (gisnav.depthconf.tile_inputs): a cell is eligible when a wide band touches it (all-touched, as the raster);
a cell another depth area touches is no longer excluded but capped at the smallest DRVAL1 of those areas (their
published shoal limit; guard 1's concern, a fill past a narrow band's limit, still cannot happen). DRGARE cells stay
excluded. Every other limit is unchanged. Whole-Bahamas run of the fill with the change (scratch, not shipped):
157,483 cells change (11.9 km2), every one from 1 dm, none lower, at most 55 dm (18 ft, the band's DRVAL2); 173 wall
cells remain, no run of 10. Tests: tests/test_depthconf.py (edge against uncovered water, seam of two wide bands,
seam with a narrow band); tests/test_band_edge_walls.py on the next pack.
