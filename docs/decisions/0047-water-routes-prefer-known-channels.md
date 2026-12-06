# 0047 Water routes prefer known channels; Channels layer in the Boating preset (builds 0046; amends 0027, 0039)
Status: PROPOSED
Date: 2026-12-03

## Context
Owner, 2026-12-03 (docs/screenshots/owner/2026-12-03-sf-route-*.png), slider 4 ft:
- Key Largo: a water route crosses the 0-2 ft flats beside the marked ICW (Fl R 4s lights) instead of following it.
- Miami to Key Largo: "no passage through charted water" (a straight dashed line), although the ICW connects them.
- "Make sure the router prefers known navigation channels", with a Channels layer toggled in the Boating preset.
Sources and licences: decision 0046 and docs/research/2026-12-03-nav-channels.md.

End points, reconstructed from the screenshots (gisnav/channel_cases.py states how):
- Key Largo leg. The end marker sits between two ENC lights whose labels are unique there: Fl R 4s 16ft 4M
  (-80.43828 25.12785) and Fl R 4s 16ft 5M (-80.44864 25.11812). From their screen spacing the end is -80.4583
  25.1022, in Buttonwood Sound. The start of that leg is off the picture, on the Tarpon Basin side, so the case
  starts in Blackwater Sound at -80.405 25.175.
- Miami to Key Largo. From the screen scale (Hollywood to Homestead) and the 109.7 km the app printed: -80.139 25.869
  (north Biscayne Bay) to -80.652 25.000 (Florida Bay, north-west of Tavernier).

Causes, measured on the built rasters (data/work, main's router e847255):
1. Narrow dredged channels read shallow. The depth raster burns areas all-touched with the shoalest value winning
   (0027). So the 0-3 ft flats that touch a 30-40 m dredged channel overwrite its edge cells.
   - Grouper Creek channel and Tarpon Basin (DRGARE 2.1 m = 7 ft): 4-13 % of their cells read 0 ft and 3-18 % read
     3 ft.
   - Result: with main's router (no least-shallow repairs) the ICW from Blackwater Sound to Buttonwood Sound is
     closed even at 1 ft, and main finds no passage on the Key Largo case at all. With repairs (item 4 below) the old
     raster routes it too (ablation, below), so this rule corrects the chart reading; it is not what restores the
     passage.
   - Dusenbury Creek itself is charted 0-3 ft, so at 4 ft this ICW leg is red whatever the router does.
2. The least-shallow fallback (0027 amendment 1) prices every cell below the slider at K = 20. Flats at 0 ft and the
   3 ft channel cost the same, so the route takes the shortest line over the flats.
3. Miami to Key Largo is connected at both levels: 4-connected at 1 dm (scipy label on the z14 and z11 grids).
   - The coarse search stopped at its 500 k expansion cap.
   - With a larger coarse cap, the fine search in the least-shallow mode then hit its 2 M cap.
   - The cause: the end point lies in Florida Bay, charted shallower than 4 ft for kilometres. With K = 20 per shallow
     cell against a heuristic of 1 per cell, A* expands a very large area.
   - Repairs (0039) were off in the fallback (REPAIRS_SHALLOW = 0), so a coarse path through a gap only the coarse
     level sees (deepest of 8 x 8) was never fixed.

## Decision (proposed)
1. Channels layer: `python -m gisnav.channels build --region <r>` writes data/work/<r>/channels/ and assemble ships it
   as tiles/channels.pmtiles. It has one group, "Channels", in the Boating preset only.
   - Every feature carries kind, name, depth_m / depth_ft, source and confidence.
   - South Florida (1,679 features):
     - USACE NCF channel quarters (897), labelled "(project N ft)";
     - ENC FAIRWY (154) and DRGARE (335);
     - ENC RECTRC (67) and NAVLNE (15);
     - gates (211): a port and a starboard lateral mark that are each other's nearest, under 300 m apart, whose
       segment touches a channel.
   - Bahamas (25 features):
     - ENC FAIRWY and DRGARE at Bimini (1 each);
     - OSM seamark fairway (1) and dredged_area (14), from the 2026-11-29 extract;
     - the 8 NGA Pub. 147 positions from routes.csv, as labelled points only.
   - Attribution is set per region by assemble (channels.ATTRIBUTION; wording from 0046).
2. Depth raster (amends 0027): a water cell whose centre lies in a DRGARE takes the DRGARE's depth after the
   all-touched area burn. Land, soundings and hazards still cap it afterwards. So a narrow dredged channel stays open
   at its charted depth, and its banks stay as charted. It never opens a cell the areas left land, drying or
   uncovered (test); a first version did, and opened 1,169 such South Florida cells.
   - Only DRGARE: FAIRWY has no depth, and NCF project depths are design depths, not surveys.
   - South Florida, cell by cell against the raster before: 164 of 15,127 z14 tiles change, 31,114 cells, all
     deeper, none opened. Most are flats cells touching a dredged channel (0 ft -> 10 ft: 4,431; 3 ft -> 7 ft:
     2,417).
   - DRGARE depths are dredged depths at the survey; shoaling since is charted as soundings or obstructions, which
     still cap the cell.
   - The Bahamas ENC raster has 1 DRGARE (Bimini, 10.6 m). It is not rebuilt here; see Consequences.
3. Router channel term (viewer/waterrouting.js; amends 0039 and 0044).
   - The routing raster carries plane 4 in tiles near a channel (gisnav.channels routing, depth-channels.pmtiles):
     - z14: cells to the nearest channel cell, capped at 64;
     - z11: coarse cells to the nearest block that holds one, capped at 8.
   - Channel cells for routing: the polygons; RECTRC, NAVLNE and OSM tracks buffered 50 m (TRACK_M); the gates.
     Positions are not routed.
   - Cost: an open cell within CR = 32 fine cells (about 280 m) of a channel cell, but not in one, costs (1 + C) times
     its 0039 / 0044 cost, with C = 1. The factor fades to 1 at 2 CR. The coarse level does the same with CR / 8.
   - Every cost stays at 1 or more, so the A* heuristic is unchanged (0046's preferred "penalty" form).
   - The term never opens or closes a cell, and it applies in the least-shallow mode as well. There the flats beside
     a channel cost 2 K, against K in the channel.
   - A pack without the plane, or `channels: false`, has no channel term (test). Its least-shallow routes still
     change with the search limits below; with the 0039 limits passed (`repairsShallow: 0, coarseMaxExp: 5e5`) it
     routes exactly as the router before 0044 (tests/test_waterroute_bottom_cases.py).
4. Search limits (amends 0039):
   - Least-shallow repairs on (REPAIRS_SHALLOW 0 -> 4).
   - Coarse cap 500 k -> 700 k on legs up to 120 km straight-line (COARSE_KM); 500 k beyond, as before. The Miami
     case (109 km) needs about 600 k; 500 k fails it. A flat 700 k let the 146 km Bimini - Great Harbour Cay bench
     legs pass the coarse search and then spend 2.7 M fine expansions failing (3.2-4.8 s, against 0.4 s), so the
     Bahamas bench broke the 0039 time limit.
   - Fine caps unchanged (2 M per corridor). A shared 2.5 M fine budget was tried and dropped: it lost a South
     Florida bench leg (Dinner Key - Black Point Marina, 12 ft) that needs 2.6 M.

## Results (owner's slider 4 ft; out/waterroute/channels-cases.json; tests/test_waterroute_channel_cases.py)
| Case | Before (main, old raster) | After |
|---|---|---|
| SF owner Key Largo, Blackwater Sound - Buttonwood Sound | no passage | 11.57 km, 6.51 red, 7.35 km in channel; through Dusenbury Creek, Tarpon Basin and the Grouper Creek channel (each within 26 m of the ICW track) |
| SF owner Miami - Florida Bay | no passage | 132.3 km, 11.6 red: Biscayne Bay, Government Cut, Hawk Channel side, into Florida Bay by Tavernier; 1.4 s |
| SF Miami (Bayside) - ICW mid Biscayne Bay | 19.82 km, 5.56 in channel | 20.14 km, 12.88 in channel |
| SF Blackwater Sound - Jewfish Creek - Barnes Sound | 7.28 km, 0.72 red, 5.59 chan | 7.43 km, 0.52 red, 5.92 chan |
| SF ICW south Biscayne Bay - Card Sound | 20.05 km, 3.51 red, 13.80 chan | 20.11 km, 3.43 red, 16.84 chan |
| SF Hawk Channel, Rodriguez Key - Islamorada | 21.85 km | 21.85 km (Hawk Channel has beacons only, no channel geometry) |
| Bahamas (a) Sweetings Cay - Moore's Island | 47.27 km, 2.65 red | 47.27 km, 2.65 red |
| Bahamas (b) Cat Cay - Bimini light, east side (2 via points, as in 0044) | 38.64 km, 32.90 red | 38.62 km, 32.72 red |
| Bahamas (c) Andros Town - Nicholls Town | 60.02 km, 2.18 red, hard 6.88 | 60.12 km, 2.12 red, hard 6.93 |

Ablation at 4 ft (which change carries each owner case):
| Variant | Key Largo | Miami - Florida Bay |
|---|---|---|
| Main router, old raster | no passage | no passage |
| This router, old raster | 12.66 km, 6.29 red | no passage (fine search capped) |
| This router, 0039 limits (no fallback repairs, coarse 500 k) | no passage | no passage |
| This router, channel term off | 12.76 km, 6.28 red, across the flats | no passage |
| This router (all of 0047) | 11.57 km, 6.51 red, 7.35 in channel | 132.3 km |
So the fallback repairs restore the Key Largo passage, the channel term puts it in the channel, and Miami needs all
three changes together.

Miami - Florida Bay at other sliders: found at 4, 5 and 6 ft; still "no passage" at 1, 2, 3 and 8 ft. There the
least-shallow fine search hits its 2 M cap in every corridor (Florida Bay is shallow for tens of kilometres). Main
fails at every slider, so this is no regression, but the fix covers the owner's slider, not all sliders. With one
via point in Blackwater Sound (-80.405, 25.175), the route is found at 1, 3, 8 and 12 ft, each leg in under 1.1 s.
A real fix needs a cheaper least-shallow search on long shallow legs (for example a bounded-suboptimal weight in
the fallback only); see Alternatives.

The Miami - Florida Bay route goes outside rather than by the ICW. At 4 ft that is the least-shallow choice the
0027 rule asks for: the ICW leg through Dusenbury Creek alone is 6.5 km red, and the Florida Bay end point is shallow
for kilometres either way. With a via point in Blackwater Sound, the route takes the ICW (sf-jewfish-creek and the Key
Largo case).

The Bahamas cases are unchanged within 0.1 km, because the Bahamas layer has nothing near them. Their routes and the
judgement of 0044 stand: (a) 47 km across the Little Bahama Bank; (b) needs 0044's two via points on the bank side;
(c) by water around the north of Andros. Andros gains 0.05 km of hard bottom from the least-shallow repairs; the
test allows 0.1 km.

Screenshots: docs/screenshots/waterroute-channels-marked/<case>-{before,after}.png. "Before" is main's router on
the old raster; "after" is this router on depth-channels.pmtiles, with the Channels layer added in flight (Boating
preset in South Florida, Imagery in the Bahamas).

Bench (0039 leg sets, WebKit, 4 / 6 / 12 ft, cold cache; "base" = this router with channels off and the 0039 / 0044
limits, on the same raster; out/waterroute/bench-0047-*):
| Set (legs) | Variant | Found | p50 / p95 / max s | Legs over 2 s | Channel share | Red km |
|---|---|---|---|---|---|---|
| South Florida channels (45) | 0047 | 45 | 0.28 / 2.44 / 3.58 | 5 | 23.7 % | 357.6 |
| | base | 45 | 0.27 / 2.31 / 2.77 | 4 | 19.7 % | 362.1 |
| South Florida places (108) | 0047 | 108 | 0.18 / 1.02 / 2.28 | 1 | 5.2 % | 749.1 |
| | base | 108 | 0.17 / 0.81 / 1.55 | 0 | 4.0 % | 746.2 |
| Bahamas (45) | 0047 | 18 | 0.72 / 2.09 / 2.13 | 3 | 0.1 % | 192.2 |
| | base | 18 | 0.68 / 2.00 / 2.07 | 3 | 0.1 % | 191.6 |

0039 criteria: no leg lost (all sets); p95 at most max(3 s, base p95) (2.44, 1.02, 2.09 s); legs over 2 s at most base
+ 2 (5 vs 4, 1 vs 0, 3 vs 3). All met. The 27 Bahamas legs not found are 200 km bank crossings that base does not find
either.

## Alternatives considered
- A discount inside channels (cost below 1) with the heuristic scaled down: more expansions on every leg. 0046
  preferred the penalty form, and it was enough for every case.
- A graded shallow cost (0 ft dearer than 3 ft): it changes 0027's least-shallow rule everywhere. The channel term
  fixes the owner's case without it.
- Burning every channel polygon (NCF, FAIRWY) as open water: these polygons have no charted depth, and NCF project
  depths are not surveys.
- A weighted coarse heuristic in the least-shallow search: w = 2 still hit the 500 k cap on the Miami case. w = 4
  routed it, but with 18.7 km red instead of 11.6.
- Larger caps alone (coarse 2 M, fine 4 M): 12 more Bahamas bench legs found (200 km bank crossings), but the Bahamas
  p95 rose to 5.7 s.
- A weighted heuristic in the fine least-shallow search only (bounded-suboptimal), for the Miami sliders that still
  fail: not tried here; it trades red length for speed, as the coarse w = 4 trial did, and needs its own bench.
- Gates as router lines (0046 kept them drawn only): here they are channel cells only where their segment already
  touches a charted channel, so they cannot open a false passage. They never open a cell.

## Consequences
- Known limits of the channel term (independent review, 2026-12-03):
  - It is a band, not a pull. Water 1-32 cells from a channel costs double and water beyond 64 cells costs single.
    A route that does not enter a channel may therefore keep 300-560 m away from it rather than run alongside. On
    the 108 South Florida place legs, total length rose 0.2 % (2,510 vs 2,504 km).
  - Recommended tracks, OSM fairways and gates count as channel cells, so a track charted over a shoal draws the
    least-shallow route onto it. The cost is bounded: the term never opens a cell.
- Packs: South Florida needs a re-assemble (0.1.23 -> 0.1.24): tiles/channels.pmtiles, a new routing/depth.pmtiles
  with plane 4, and the style group. The Bahamas pack needs the same after the queued 0.1.15 (0045 and the 0044
  plane): 0.1.16, or 0.1.15 if this is merged before that build runs.
- Order for the Bahamas: any rebuild of depth-merged or depth-bottom makes depth-channels stale (waterroute.ship then
  skips it). So `gisnav.channels routing` runs after `gisnav.bottom routing`, then assemble.
- The Bahamas layer is nearly empty until the owner's channel review (task bahamas-channel-review) adds channels.
  Those go into data/work/bahamas/channels through the same build.
- The Salish pack can use the same build once its ENC routing raster exists (NCF quarters are downloaded).

## Note (2026-12-05, router review; the text above is unchanged)
- Item 4's "500 k beyond, as before" no longer holds. Since f9653e8 (viewer/waterrouting.js `coarseCap`) the coarse cap
  on legs over 120 km straight-line scales with the leg: 700 k x km / 120, at most 2 M (Bimini - Chub Cay, 134.4 km:
  784 k). A long leg whose coarse search hits that cap gets 500 k (COARSE_EXP_LONG) for its later coarse searches.
  Record: docs/bimini-chub-dog-leg.md "Long-leg search limit"; test: tests/test_waterrouting_js.py
  test_coarse_cap_scales_with_leg_length.
- 2026-12-06 (router review, fix batch B): COARSE_EXP_LONG now follows a cap in the same search mode only. The deep
  search and the least-shallow search each start at the scaled cap. Record and bench:
  docs/bimini-chub-dog-leg.md "Cap state per search mode"; test: tests/test_waterroute_search_js.py.

## Note 2 (2026-12-06, owner item 26, "Fix first, then push"; PROPOSED; the text above is unchanged)
- Problem: Bimini -> Morgan's Bluff (141.0 km straight-line, owner line own-bimini-morgans-bluff, pack 0.1.23) said
  "search limit reached": both coarse searches hit coarseCap (822 k). They need 1.107 M (deep) and 1.113 M
  (least-shallow) in their first window.
- Rule: each search mode's first coarse search (first window, nothing closed by a repair) may run on to
  `coarseCapFirst(km)` = 700 k + 35 k per km beyond 120 km, up to 1.4 M (reached at 140 km), never under coarseCap,
  at most 2 M. Wider windows and repair searches keep coarseCap. A first search that ran past coarseCap and left
  its window without a path counts as capped: no wider window, as with coarseCap alone. A search that finishes under
  coarseCap runs exactly as before (A* stops only on `exp > maxExp`), so legs up to 120 km (and from 240 km, where the
  two caps meet) are unchanged.
- Limits (independent review 2026-12-06):
  - Per leg, a route can change where a mode's first search used to hit coarseCap: a deep search that now finishes
    gives a deep route where the least-shallow fallback drew red. None of the bench legs or route cases changed.
  - The extra coarse work is bounded (first-search cap less coarseCap, up to 583 k per mode at 140 km), but a first
    search that finds a coarse path past coarseCap opens the fine steps a capped mode skipped (corridors up to 2 M
    each, the flood fill, repairs). No-route bench legs did not reach them; a long no-route leg whose optimistic coarse
    path exists would.
  - Repair coarse searches keep coarseCap, so on a rescued leg they hit it (Morgan's Bluff, deep mode: 821 k spent,
    no repair) and the mode goes on to widen.
- Rejected: the same scaling for every coarse search (35 k/km to 2 M). Each corridor repair re-ran a 1.1 M search, and
  wider windows ran to 2 M. Legs with no route went to 4.0-8.6 M expansions (Gun Cay - Great Harbour Cay 3.35 -> 8.62 M,
  9-13 s on the box). Keeping only the repairs on the old cap still left two legs at 4.8-5.1 M and the p95 over
  0039 criterion 5.
  A leg-level retry with a larger budget repeats the first pass's work. The extension is the same retry without the
  repeat.
- Bench (Chromium, routebench, defaults, cold cache per leg; the box loaded by niced batch jobs, load 10-15, so
  absolute times run about 1.5-2 x a quiet box): the 15 Bahamas place legs (bench places of 0039) and Morgan's Bluff
  both ways, at 4, 6 and 12 ft, HEAD (60b2c68) and the change alternating in one session.
  - Expansions (exact): every found route identical (km, red, expansions). Changed only: legs over 120 km with no
    route: Bimini entrance / Gun Cay - Nassau 2.37-2.44 -> 2.80 M (4, 6 ft), Mackie Shoal - Nassau 1.71 -> 2.28 / 2.19 M
    (4 / 6 ft), and at 12 ft +0.18-0.36 M. Gun Cay - Great Harbour Cay unchanged (3.30-5.14 M).
  - Time, median of 3 paired runs: no-route legs +0.0-0.9 s (largest Mackie Shoal - Nassau 4 ft, 1.03 -> 1.90 s).
    Over 2 s: +1 leg at 4 ft (Gun Cay - Nassau 1.67 -> 2.08 s) and at 6 ft (Bimini entrance - Nassau 1.92 -> 2.12 s),
    none at 12 ft. Over 3 s: unchanged, so the place set's p95 is unchanged. 0039 criterion 5 (p95 <= max(3 s, base);
    over 2 s <= base + 2) holds.
  - Bimini -> Morgan's Bluff: 4 ft found, 148.68 km, 0.12 km red, 3.5-5.0 s (before: "search limit reached" after
    0.85-1.5 s); 6 ft 150.99 km, 0.67 km red; 12 ft 214.68 km, 11.79 km red (before: not found). Like Morgan's Bluff ->
    Bimini (unchanged: 148.84 km, 6.6-8.5 s on the loaded box, 4.7 s at load 2.5), it is over 3 s.
- What would change it: a long leg that needs more than 1.4 M in its first window, or a wider window after a first
  search that passed coarseCap; a route lost to the "counts as capped" rule; legs over 3 s on the iPhone, or a long
  no-route leg that spends seconds in the fine steps (then the extension needs its own fine budget).
- Tests: tests/test_waterrouting_js.py test_first_coarse_search_cap_for_long_legs; tests/test_waterroute_search_js.py
  test_first_search_runs_on_to_the_first_search_cap, ..._counts_as_capped; the Morgan's Bluff case in
  tests/test_waterroute_owner_route_cases.py (no longer xfail).

## Note 3 (2026-12-06, pg-run #245; PROPOSED; the text above is unchanged)
- Decision 0053 adds a search along the channel cells for legs whose search ran out under the caps of note 2 (the
  caps themselves are unchanged), and a memory ceiling per leg.
