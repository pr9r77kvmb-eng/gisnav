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

## Built and measured (2026-12-03, task owner-depth-over-satellite; code only, no pack rebuilt)
Defaults taken while the owner is away; status stays PROPOSED.

1. Routing values (gisnav.sdb.layers): the routing raster reads grid band 1 (the estimate the map shows; shoalest of
   the 20 m and 10 m rasters, 10 m min-resampled) and writes floor of (estimate - SAT_OPEN_MARGIN_FT = 1.0 ft) in dm
   (route_values), at least 1 on water, at most 45 ft. No whole-feet rounding, no 3 x 3 minimum, no 10th-percentile
   value. Band 3 stays only as the routable mask (routable()): pixels outside the model's training range, seen by one
   scene, or in a tile that failed the 0032 routing gate stay unrouted, so the routed pixels are those routed before
   0050 (band 3 with the same 10 m min-resample).
   Safe side: v >= need(D) only if estimate - 1.0 ft >= D (test over every cm 0-15 m and D 1-16 ft); a cell opens
   once the estimate clears D + 1 ft by 1 dm. depthconf.SdbRoute (satellite candidates inside wide bands) uses the
   same values. `python -m gisnav.sdb routing` rebuilds depth-merged.pmtiles alone (the vector layers do not change).
2. Flag (viewer waterrouting.js, SAT_OPEN_FT 1.0, SAT_FLAG_FT 1.5, tested equal to the Python constants): an open
   cell with plane-1 code 7 and v < (D + 0.5) x 3.048 is flagged. Its fine cost carries + COST.f = 0.5 (about
   1.2 -> 1.7 x its length: a route through clearer water wins when it is up to about 40 % longer); the leg returns
   the flagged stretches (thin, thin_km). The route draws them as yellow dashes over the route line (plan.js,
   gisnav-plan-thin, #ffd600), distinct from red (shallower than the slider) and the orange inferred casing, with the
   note "x nm with under 1.5 ft below a D ft keel by the satellite estimate (yellow dashes; routed up to 1 ft)". Rasters merged before 0049 (codes 4 / 5)
   are not flagged. The tap readout of a code-7 cell outside chart bands reads "about N + 1 ft by the satellite
   estimate (routed depth N ft)" (wording: review #147 Q1, owner 2026-12-06).
3. Known channels carry no hard-bottom cost (new, found on the east Andros case): inside a channel cell (0047 plane
   4 = 0; on the coarse level a block holding one) the 0044 coral / rock term is off. Along the owner's line
   Staniard Creek - Fresh Creek the Allen Coral Atlas maps coral or rock under 5.8 km of 18.35, in water near the
   slider depth, while outside the reef the water is deep enough for the term to fade: with every depth open the
   route still ran 1.6 km east of the line, on the outer reef flat (owner line ends, 4 ft: 19.8 km outside; with
   this change 18.0 km, at most 78 m east of the line). Coral and rock beside a channel still cost; nothing opens or
   closes (tests/test_waterrouting_js.py). On today's shipping raster the bench case bh-andros-nicholls (0047) runs
   10.8 km over mapped coral instead of 6.9 km, same length and red; tests/test_waterroute_channel_cases.py no longer
   bounds its coral length. Owner question 2 below.
4. Evaluation (`python -m gisnav.depthconf evaluate`, data/work/bahamas/depthconf/*-0050-eval.pmtiles: the 0050
   merge over every block, 58 z9 blocks, 63,977 km2 of satellite cells; then the 0049 band fill and the owner lift;
   the shipping raster's hard-bottom and channel planes grafted on). Length of the owner's east Andros line (10 m
   samples, 18.35 km) closed at each slider, routing raster as it would ship:

   | closed at | 3 ft | 4 ft | 5 ft |
   |---|---|---|---|
   | shipping today (depth-channels.pmtiles: 0032 routing model, 3 x 3 minimum, whole feet) | 1.62 km | 3.39 km | 5.66 km |
   | 0050 merge alone (estimate - 1.0 ft; 0.38 km of it no-data runs, see 0049) | 0.62 km | 1.44 km | 2.99 km |
   | 0050 merge + owner lift (0049 amendment) | 0 km | 0 km | 2.99 km |

   The last row is a plumbing check, not evidence: the lift sets the corridor to the owner's 4 ft by construction. What it
   shows is that no published figure, land or long no-data run breaks the line. The routes in item 6 are the evidence.

5. Held-out false-open rate of the estimate per tile (item 3; `python -m gisnav.sdb estimate-gate [--res 10]`,
   out/sdb/estimate-false-open-{20,10}m.json). Samples: the 0032 held-out ICESat-2 points (tile models leave one
   track out, the pooled model leaves the tile out) whose estimate is 1.0-3.0 m; rate = share truly more than 1.0 ft
   (the open margin) or 1.5 ft (the flag margin) shoaler than the estimate. "Gate form": the 0032 gate's measure on
   the estimate less 1 ft (for d = 1.0-3.0 m, samples with estimate - 1 ft >= d truly under d - 0.3 m; the largest),
   beside the gate's own value on the routing model. Held-out estimates are the tile's (or pool's) model alone; the
   shipped raster takes the shoaler of tile and national pool and a 3 x 3 median despeckle, so these lean unsafe.
   "Far worse": at least twice the median routed tile and 5 points above it. Tiles marked "no" are not routed (0032
   gate), as before.

   | Tile | Verdict | Routed (0032 gate) | Samples (tracks), estimate 1-3 m | Shoaler than estimate - 1.0 ft | - 1.5 ft | Gate form on estimate - 1 ft (gate model) | 10 m: - 1.0 ft / - 1.5 ft |
   |---|---|---|---|---|---|---|---|
   | 17QNG | pass | no | 0 (0) | - | - | 0.0 % (0.0 %) | - |
   | 17QQF | pass | no | 0 (0) | - | - | 0.0 % (0.0 %) | - |
   | 17QQG | pass | yes | 6,190 (2) | 5.8 % | 5.3 % | 0.2 % (0.2 %) | - |
   | 17QRE | pass | yes | 43 (3) | - | - | 1.1 % (1.1 %) | - |
   | 17QRF **far worse** | pass | yes | 970 (2) | 27.7 % | 19.3 % | 0.1 % (0.0 %) | 30.0 % / 21.5 % |
   | 17QRG | pass | yes | 48,401 (9) | 6.3 % | 1.2 % | 0.1 % (0.1 %) | 5.6 % / 1.0 % |
   | 17RPK **far worse** | near | yes | 2,579 (3) | 20.0 % | 8.0 % | 0.2 % (0.1 %) | 17.3 % / 8.0 % |
   | 17RQH | pass | yes | 29,518 (8) | 8.8 % | 6.2 % | 0.4 % (0.3 %) | 9.2 % / 6.5 % |
   | 17RQJ | pass | yes | 15,434 (7) | 5.0 % | 1.5 % | 0.0 % (0.0 %) | 5.0 % / 1.7 % |
   | 17RQK | pass | no | 24,420 (9) | 21.7 % | 15.2 % | 4.3 % (2.3 %) | 21.3 % / 15.2 % |
   | 17RRH | pass | yes | 9,507 (9) | 9.6 % | 3.4 % | 0.2 % (0.0 %) | 9.5 % / 3.6 % |
   | 17RRJ | pass | yes | 31,466 (8) | 5.5 % | 1.0 % | 0.4 % (0.2 %) | 5.1 % / 0.9 % |
   | 18QTK | pass | no | 0 (0) | - | - | 0.0 % (0.0 %) | - |
   | 18QTL | pass | no | 0 (0) | - | - | 0.0 % (0.0 %) | - |
   | 18QTM | pass | yes | 1,173 (4) | 5.6 % | 4.1 % | 0.0 % (0.0 %) | - |
   | 18QUK | pass | no | 0 (0) | - | - | 0.0 % (0.0 %) | - |
   | 18QUL **far worse** | pass | yes | 3,544 (6) | 21.1 % | 14.1 % | 0.1 % (0.1 %) | - |
   | 18QUM | pass | yes | 24,087 (9) | 4.6 % | 1.4 % | 0.1 % (0.1 %) | - |
   | 18QVK | near | yes | 434 (3) | 3.9 % | 2.1 % | 0.1 % (0.0 %) | - |
   | 18QVL | pass | yes | 21,490 (9) | 2.4 % | 0.9 % | 0.1 % (0.0 %) | - |
   | 18QVM **far worse** | pass | yes | 8,412 (8) | 18.9 % | 6.6 % | 0.1 % (0.1 %) | - |
   | 18QWK | pass | yes | 14,752 (5) | 4.5 % | 1.1 % | 1.0 % (1.7 %) | - |
   | 18QWL | pass | yes | 7,893 (7) | 9.7 % | 6.8 % | 1.0 % (0.7 %) | - |
   | 18QWM | pass | yes | 1,580 (4) | 11.8 % | 6.8 % | 0.4 % (0.2 %) | - |
   | 18QXJ | pass | yes | 1,774 (6) | 13.2 % | 6.0 % | 1.4 % (1.1 %) | - |
   | 18QXK | pass | yes | 6,275 (6) | 10.0 % | 3.0 % | 1.7 % (0.9 %) | - |
   | 18QXL | pass | yes | 502 (3) | 7.2 % | 3.6 % | 1.4 % (1.1 %) | - |
   | 18RTP | pass | yes | 5,983 (6) | 8.9 % | 3.2 % | 0.2 % (0.3 %) | 8.7 % / 3.2 % |
   | 18RTQ | pass | yes | 26,790 (8) | 6.4 % | 2.5 % | 0.5 % (0.5 %) | 6.4 % / 2.4 % |
   | 18RUN | pass | yes | 17,353 (9) | 5.7 % | 3.1 % | 0.7 % (0.4 %) | - |
   | 18RUP | pass | yes | 1,909 (5) | 8.5 % | 4.1 % | 0.5 % (0.2 %) | - |
   | all routed tiles | | | 288,059 | 7.0 % | 2.9 % | | 6.9 % / 2.6 % |
   
   Median routed tile (20 m): 7.9 % at - 1.0 ft.

   Reading: on a routed tile about 1 estimate in 14 that reads 1-3 m is more than 1 ft too deep, 1 in 35 more than
   1.5 ft (the flag margin); the gate's own form, which counts every deeper sample as well, stays at 0.0-1.7 %. Four
   routed tiles are far worse than the rest: 17QRF (27.7 %, 970 samples from 2 tracks), 17RPK (20.0 %, Bimini /
   Cat Cay bank, near miss), 18QUL (21.1 %) and 18QVM (18.9 %). East Andros (17RRH) is 9.6 % / 3.4 %. No tile is
   dropped (item 3); question 3 below.
6. Benches (0039 / 0044 / 0047 cases, channel_cases.CASES at 4 ft; `python -m gisnav.channel_cases bench-0050`,
   out/waterroute/bench-0050.json): before = the router at HEAD on the shipping depth-channels.pmtiles, after = this
   router on the evaluation raster (South Florida: the shipping raster; it has no satellite depth).

   | Case | before km / red km | after km / red km / thin km | What changed |
   |---|---|---|---|
   | sf-owner-key-largo, sf-owner-miami-florida-bay, sf-miami-biscayne, sf-jewfish-creek, sf-card-sound, sf-keys-ocean | 11.57 / 6.51, 132.32 / 11.63, 20.14 / 0, 7.43 / 0.52, 20.11 / 3.43, 21.85 / 0 | identical | nothing (no code 7 in South Florida) |
   | bh-sweetings-moores | 47.28 / 2.67 | 47.28 / 2.46 / 0.11 | 0.21 km less red |
   | bh-cat-cay-bimini-east | 38.90 / 33.09 | 39.12 / 31.48 / 0 | 1.6 km less red (17RPJ still has no satellite depth) |
   | bh-andros-nicholls | 60.15 / 2.13 (6.67 km over coral) | 56.93 / 1.25 / 0.68 (25.44 km over coral) | 3.2 km shorter, 0.9 km less red, follows the owner's reviewed line inside the reef (item 3) |

   East Andros (channel_cases.OWNER_CASES, out/waterroute/owner-depth-cases.json; inside = no vertex more than
   300 m east of the owner line at the same latitude, the reef crest lies 370-610 m east of it):

   | Case | 3 ft | 4 ft | 5 ft |
   |---|---|---|---|
   | shipping today, conductor's end points | 19.38 km, outside (1.2 km east) | 25.37 km, outside (2.3 km) | 19.94 km, 1.41 red, outside |
   | after, conductor's end points | 17.08 km, inside, no red, 0.21 thin | 17.98 km, inside, 0.77 red, 0.43 thin | 18.97 km, 0.82 red, outside |
   | after, the owner line's own ends | 17.92 km, inside, no red | 18.00 km, inside, no red, 0.35 thin | 19.24 km, 0.51 red, outside |

   The red at 4 ft from the conductor's start: that point (-77.880, 24.835, Staniard Creek) lies 1.2 km west of the
   owner line, in water the estimate less 1 ft reads 3.6-4 ft (values 11-12), so no 4 ft way reaches the line and the
   leg is the least-shallow route (red at the approach, and where that route cuts a corner of a shallower cell beside
   the line). The owner's 4 ft covers only his line; question 4.
7. Tests: tests/test_sdb.py (route values, routable mask), tests/test_waterrouting_js.py (flag opens nothing and
   closes nothing, the flagged stretch is returned, the penalty picks a charted channel of the same depth and length,
   constants equal, channel cells carry no coral cost), tests/test_owner_depth_case.py (east Andros on the
   evaluation raster or, after the jobs, the shipping chain; skipped where neither is built).

Jobs (not run; packs not rebuilt), in order, then the owner's release (0014):
1. `python -m gisnav.sdb routing` (depth-merged.pmtiles with 0050 values, about 15 min in the evaluation run; the manifest part's note)
2. `python -m gisnav.depthconf routing --region bahamas` (band fill and owner lift, about 4 min)
3. `python -m gisnav.bottom routing` (hard-bottom plane on the filled raster)
4. `python -m gisnav.channels routing --region bahamas` (channel plane)
5. assemble bahamas (and south-florida: the viewer files), then bundle; release is the owner's.

### Questions for the owner (default taken if unanswered)
2. Known channels carry no coral / rock cost (item 3). Default: yes, every channel cell (charted, OSM, your reviewed
   lines). Or: only your own lines (needs a mark in the raster), or never (east Andros then runs outside the reef).
   The 3.9 km more coral on bh-andros-nicholls was not split by which channel source carries it (OSM and AIS lines
   included); a route over an unreviewed OSM line through coral is the risk of this default.
3. Tiles far worse than the rest (17QRF, 17RPK, 18QUL, 18QVM: about 1 estimate in 5 at 1-3 m is more than 1 ft too
   deep). Default: routed like the others, flagged by the 1.5 ft warning. Or: a larger margin there, or unrouted.
4. East Andros from Staniard Creek: the 1.2 km from (-77.880, 24.835) to your line reads 3.6-4 ft (estimate less
   1 ft). Default: unchanged (red at 4 ft). Or extend your line to the creek on the review page with its depth.

## Owner answers (2026-12-04, chat): "Accept all defaults"
Questions 2 (channels carry no coral cost), 3 (the four worse tiles routed with the 1.5 ft warning), 4 (Staniard
Creek stretch unchanged) and the conductor's reading of the thresholds (open at estimate - 1.0 ft, flagged under
estimate - 1.5 ft) take their defaults. The verify report's defaults too: rt-calabash-cay gets an owner depth
(4 ft, inferred from the owner's 0044 Calabash case routed at 4 ft; owner to correct on the review page), the
0.1.17 chain reruns from depthconf, and the three Bahamas channel cases are re-baselined on the rebuilt numbers
with the same tolerances (out/verify-0117/report.md).

## Owner answers (2026-12-04, chat): Calabash Cay bounds
"it is OK for routing to increase from +15% to +21%"; the route with hard bottom switched off "If the second failure
is inside the reef line and fits the depth rule then it passes." On 0.1.18 at 4 ft: route 2.685 km (+17.1 % on the
owner's 2.293 km line), 0 km shallow, 0 m across Coral/Algae; with hard bottom off 2.413 km, 0 km shallow, east edge
31 m past the owner line's (test: within 100 m). `test_calabash_cay_routes_over_the_sand_flat` carries both.

## Note (2026-12-05, router review; the text above is unchanged)
- Item 3's 10.8 km over mapped coral on bh-andros-nicholls was counted the old way: the route panel's hard-bottom
  length still counted channel cells, where the term does not apply. The readout now skips them as the cost does
  (viewer/waterrouting.js `hardAt`, 0044 item 3: "the cells where the term applies"), so that figure reads lower on
  the same route. Only the readout changed; the route does not.
