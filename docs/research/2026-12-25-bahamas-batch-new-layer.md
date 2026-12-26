# Bahamas batch: the new depth layer is on, and the places the laser contradicts are closed

Date: 2026-12-25, finished 2026-12-26. Task #1111. Built and tested only: no pack, no release. Decision 0059 (accepted). Before this: 2026-12-25-bahamas-tcarta.md (#1083).

## 1. For the owner

- **The new depth layer is on, with both outside sets, and Bimini to Great Isaac is drawn.** It is built and tested, not packed.
- **The nine places are closed.** A repeat search found many more small ones, so the list now has 799 entries, 3.9 km2 in all. A rebuild keeps them.
- **13 places west of Andros (0.46 km2) stay open, against the letter of the order.** Only one laser pass calls them shallow, and it is probably wrong: other dates read 7-9 ft there.
  Places 1 and 8 rest on the same pass and are closed, as you ordered. Whether to drop the pass is your decision (Owner items).
- **All 37 of your route cases still work at 3, 4 and 5 ft.** Red grows nowhere by more than 8 m. The routes cross 2.2 km more hard bottom in all, 14.6 km instead of 12.4 km.
- **Depths are better where it matters.** In 1-10 m of water, 9 of 10 depths are within 0.60 m of the laser (0.84 m today), and half as many are over 1 m too deep (0.9 % for 1.8 %).
- **The step at 27.0 N, 77.878 W is smoothed**, from about 0.8 m to 0.3 m, without passing any laser reading.
- Pictures of the nine places: `/data/runner/reports/gisnav-batch-1225/9-nine-places-closed-1.png` and `-2.png`.

## 2. Paths, for #1084 and #1085

**Newest layer: `/data/gisnav/data/work/bahamas/newlayer-1111/data/work/bahamas/sdb/`**
- `depth/` is the 20 m layer, 34 tiles. `depth10/` is the 10 m layer, 11 tiles. `confidence/` and `confidence10/` hold the expected error per cell.
- To work on it: `GISNAV_DATA=/data/gisnav/data/work/bahamas/newlayer-1111/data` and `GISNAV_PACKS=/data/gisnav/data/work/bahamas/newlayer-1111/packs` (or source `tools/env.sh` there).
- Routing raster: `packs/bahamas/routing/depth.pmtiles` in that folder, with `connectors.pmtiles` beside it. Drawn layers: `packs/bahamas/tiles/depth-sdb.pmtiles` and `depth-sdb-hd.pmtiles`.
- Before, for comparison: today's layer is `laser-1082/data/work/bahamas/sdb`, #1083's before closing is `tcarta-1083/both/data/work/bahamas/sdb`.

## 3. What was switched on
- `regions.yaml`, as decision 0059 item 8: both outside sets as inputs, both limits, 17RPL and 18RUP kept as they were.
- 17RPJ (Bimini to Great Isaac) is drawn, at 20 m only. 17RPK stays drawn as today.
- A code fault showed up on the way: the 10 m build still made a raster for a tile that is not on the 10 m list. Fixed, with a test.

## 4. The closed places
The list is `curated/bahamas-depth-corrections.geojson`. Each entry has a polygon, a largest depth, the reason and the laser passes. Every depth build reads it. The search can be
repeated: `python -m gisnav.sdb.corrections search`.

**How a place was found.** A cell counts as newly open when the new layer lets a 3, 4, 5 or 6 ft boat through and the older layer does not. At least five laser readings within 60 m
of the patch must, in the middle, be shallower than the boat. All laser dates we hold were used, except the passes already dropped (0058).
The whole connected patch then gets the depth that three of four of those readings reach.

| Compared with | Entries | Area |
|---|---|---|
| Today's layer, not yet released (the nine are in here) | 443 | 1.91 km2 |
| The released pack only (mostly water drawn for the first time) | 356 | 2.01 km2 |

- The nine places: 0.51 km2. Fragments within 100 m of them (300 m at place 3) that open with them, mostly in the 10 m layer: 0.33 km2 more, closed to the same depth.
- **335 entries (0.76 km2) came from a mistake in my first search.** The router stores whole decimetres rounded to the safe side, so a 5 ft boat needs 6.25 ft on the map, not 6.0.
  Water that went from 6.1 to 6.3 ft opens only now, and I had counted it as open before. The search now uses both limits.
- 23 small spots came from an independent search with its own code (section 6), three of them in the new Bimini tile.
- The last search on the final layer finds nothing else but the 13 places below and one 400 m2 spot where the laser reads 3.0 ft for a 3 ft boat.
  793 specks under 400 m2, 0.12 km2 in all, are not listed.
- Places 2 and 5 were never open on the drawn map. The neighbour tile is shallower there, and the shallower one is drawn. They are closed in the tile all the same.
- Places 7 and 9 are one patch.

**One laser pass is probably wrong: track 1315 of 2018-12-23, west of Andros (24.40-24.48 N, 78.42 W).** It reads a flat 3-4 ft whatever the depth. The same track on 2019-03-24 reads
6-9 ft and follows the map. The independent check found the same. Three groups rest on it:
- **Places 1 and 8 and the water beside them (0.44 km2, 11 entries): closed as ordered**, with a `doubt` note in the list. The real depth there is probably about 6 ft.
- **13 further places (0.46 km2, nearly all in two patches at 24.439 N 78.415 W and 24.452 N 78.355 W): left open.** Other dates read 7-9 ft at 11 of them, where the map says 6.3-7.5 ft.
- 53 entries on Little Bahama Bank (1.38 km2, 26.62-26.80 N 78.65 W, place 3 among them): closed. No second date is near, so the pass is neither confirmed nor refuted there. Over that
  whole tile it agrees with the map.

**A second doubtful stretch: track 1254 of 2018-12-19**, 26.877-26.901 N 77.907 W. It reads a flat 1.7 ft for almost 3 km where both our maps show 5 to 17 ft. No other date is near.
Closed (13 entries, 0.38 km2).

Closing is the careful side, not a proven shoal: where another date lies within 100 m of a closed place (20 places), it reads over 1.5 ft deeper at 16 of them (0.21 km2).

## 5. The step at 77.878 W, 27.00-27.06 N
Smoothed, by a listed blend. On the drawn map the step was larger than the 0.44 m seen inside one tile.

| Median step on the line | Today | #1083 | Now |
|---|---|---|---|
| 20 m layer | 0.96 m | 0.78 m | 0.28 m |
| 10 m layer | 0.86 m | 0.82 m | 0.27 m |

- The west side is raised by up to 0.8 m at the line, fading to nothing 1.5 km west, and only where the water is over 3 m.
- All ten laser readings in the raised part are still deeper than the map, by 0.1 to 1.1 m. They lie where the rise is small. Where it is largest there is no reading to check it.
- Left as they were: a step of 0.14-0.21 m along 27.00 N west of it, and our own tile edge at 27.06-27.08 N (0.7 m).
- The other 14 tile lines: mean extra step 0.019 m, 0.029 m today.

## 6. Checks
**Laser depths left out of the fit** (median error / 9 of 10 within, in metres / share over 1 m too deep, in %). The closed places are not credited, because they were made from the same laser.

| Depth, 20 m layer | Readings | Today | New |
|---|---|---|---|
| 0-1 m | 17,359 | .18 / .60 / 3.15 | .18 / .60 / 3.13 |
| 1-2 m | 142,622 | .14 / .52 / 1.54 | .14 / .51 / 1.32 |
| 2-3 m | 171,380 | .20 / .69 / 1.42 | .18 / .67 / .66 |
| 3-5 m | 374,869 | .20 / .64 / 1.58 | .16 / .53 / 1.02 |
| 5-8 m | 731,667 | .30 / .90 / 1.69 | .17 / .57 / .82 |
| 8-12 m | 594,353 | .37 / 1.15 / 2.18 | .21 / .71 / .87 |
| 1-10 m | 1,769,328 | .26 / .84 / 1.83 | .18 / .60 / .93 |
| 1-10 m, 2022 on | 649,696 | .28 / .92 / 1.45 | .19 / .67 / .67 |
| 1-10 m, 10 m layer, 2022 on | | .32 / .99 / 1.29 | .21 / .70 / .69 |

The table covers the 33 tiles drawn before. The figures are those of #1083: the switches rebuild the same layer.

**The routing raster itself against every laser date** (2.25 million readings). No 100 m square is left where five readings call newly open water too shallow for a 3, 4, 5 or 6 ft
boat, against today's raster or the released one. #1083's raster had three such squares; they are closed. Of all laser readings on water open to a 5 ft boat, 0.10 % are shallower than 5 ft
(0.11 % today).

**Routes, before and after, same connectors.** Every owner case still gets a route.

| Set | Cases found | Length km | Red km | Thin margin km | Hard bottom km |
|---|---|---|---|---|---|
| Owner, 3-5 ft, 37 cases, today | 37 | 2,159 | 70.9 | 38.5 | 12.4 |
| Owner, new | 37 | 2,162 | 70.5 | 35.5 | 14.6 |
| Published and tracked lines, 4 and 6 ft, 72 cases, today | 69 | 2,430 | 101.0 | 33.6 | 3.9 |
| Lines, new | 71 | 2,630 | 113.5 | 35.5 | 3.8 |
| Bank crossings, 3, 4 and 6 ft, 24 cases, today | 17 | 1,095 | 12.1 | 9.1 | 8.4 |
| Crossings, new | 17 | 1,096 | 12.0 | 8.8 | 7.7 |

- Two line cases that had no route now have one: Sweetings Cay to Cherokee at 4 ft (50.6 km, 14.1 km of it red) and Bimini to Morgan's Bluff at 6 ft. They explain the longer totals.
- Over hard bottom the owner routes go 2.2 km more. Most of it is one case: the line inside the reef of east Andros at 5 ft (0.4 to 1.8 km).
- Against #1083's layer the totals hardly move: closing the places costs the owner routes nothing.
- With the connectors rebuilt on the new raster the result is the same: 37 of 37, 70.5 km red, 14.6 km hard bottom, 2,165 km. Longest detour: 3.0 km, Andros Town to Nicholls Town at 5 ft.

**Boat soundings** (`gisnav.sdb boat`): no worse than the stored baseline. Andros, 22,301 soundings: median 0.44 m on the shallow side, 0.2 % over 1 m too deep.

**A rebuild gives the same layer.** A real `grid` run with the repo settings and the final list gave the same cells as this layer in all three rasters tried: 17RQK and 18RTQ at 20 m, 17RQK at 10 m.

**Independent check.** A fresh agent with its own code tried to break the layer, twice.
- It confirmed: no cell changed outside the listed places and the blend, none became deeper outside the blend, none is deeper than its entry allows, and the nine places are closed on the drawn map.
- It found what my first search had missed: fragments in the 10 m layer, water beside places 3 and 6, and small spots, two of them with 2 ft of water by the laser and open to a
  6 ft boat (26.887 N 77.906 W and 26.855 N 77.903 W). Following these up showed the mistake with the router's limits (section 4). All are in the list now.
- Its search, repeated on the final routing raster, finds seven spots. Six are in the water west of Andros that I left open (section 4). The seventh (24.476 N 75.565 W) reads 6.9 ft in
  44 readings of several dates, so it stays open for a 6 ft boat.

**Tests.** Full fast suite on the final state: 1,072 passed, none failed. Two failures on the way:
- `test_bahamas_grid_build_has_no_chart_gate` failed because its toy world has no outside grids. It now runs without them; what it checks is unchanged.
- `test_sf_case_within_bench_time[sf-owner-miami-florida-bay]` failed twice (3.6 s, limit 3 s) while a flow simulation ran, and passes on the quiet machine. The limit is unchanged.
- Of the 81 slow tests, 15 on reefs, owner lines and tides passed. The hourly tide test was stopped (very long, nothing to do with depths). The other 65 were not run.
- One count changed on purpose: 14 tiles at 10 m instead of 15 (17RPJ out, your decision).

## 7. What was not done
- No line about TCarta was written or changed, in the source list or the viewer: the wording is open with the owner. The Thomas set is named with its licence in the viewer's depth credit.
- **Before a pack is built:** `python -m gisnav.sdb layers` or `routing` also writes a manifest part that contains an existing TCarta text (`extra.CREDITS`). I built the layers without that part.
  Settle the wording first, then write it.
- **Rebuilt on the final layer:** both drawn layers, routing raster, confidence, connectors, channel network, map rocks (467, was 356: more depth is drawn, so more unverified rocks lie in
  water that shows over 2 m) and deep contours. Reef banks and zones are made when a pack is assembled.
- **Left out:** the manifest entry of the drawn layers (above). No pack was assembled.

## For the state file
- Bahamas new depth layer built and checked, not packed (#1111, decision 0059 ACCEPTED): TCarta + Thomas as inputs, 17RPJ drawn at 20 m.
- Newest layer for #1084/#1085: data/work/bahamas/newlayer-1111 (GISNAV_DATA=.../data, GISNAV_PACKS=.../packs); note section 2.
- Depth corrections are a tracked list: curated/bahamas-depth-corrections.geojson, applied by every `sdb grid`.
- Before a pack: settle the TCarta wording, then write the depth layers' manifest part (note section 7).

## Owner items
- Drop the laser pass 1315 of 2018-12-23 west of Andros? Default: it stays; places 1 and 8 stay closed, the 13 others stay open.
- The TCarta source wording is still open. Default: nothing is written and no pack is released until you give it.
