# Bahamas batch: tide on the inner bank, lights, deep contours, rocks from a military map

Date: 2026-12-25. Task #1081, steps 1, 4 and 5 of docs/research/2026-12-25-bahamas-sources-review.md and its rocks. Built and
tested only: **no pack was assembled, nothing released**. Decision 0057. Pictures, before and after:
`/data/runner/reports/gisnav-batch-1225/` ("before" = pack 0.1.26; "after" = the same pack with the new files added).

## 1. Result

| Step | Test set in the plan | Result |
|---|---|---|
| Tide, inner bank | error at the three inner gauges at most 0.12 m; the two Joulters gauges no worse | **Pass**: 0.07 to 0.08 m, was 0.34 to 0.48. Joulters unchanged |
| Lights | two parses agree everywhere; 20 entries read by eye; both lights of each range present | **Pass, with one exception explained**: 201 of 201 agree; 20 of 20; the front light of the Nicolls Town range is extinguished in the list, so it is not drawn |
| Deep contours | no line inside our depths, charts or land; predicted lines look different; under 1 MB | **Pass**: 0 m; dashed orange, off until switched on; 0.77 MB |
| Rocks | none set in the plan; the brief asks for a look at 20 and the changed routes | **Done**: 356 rocks. In the fairest look 8 of 20 show a rock clearly. No route is lost |

## 2. Tide

What it does: inside the published 3-hour line north-west of Andros (1,393 km2) the app shows Fresh Creek's tide, later by the
map's lag, with its range scaled about mean level. The panel says "inner bank: Fresh Creek + 3.8 h".

| Gauge | Error before, rms (worst) | After | Limit |
|---|---|---|---|
| Triple Goose Creek | 0.478 m (0.98) | 0.080 (0.20) | 0.12 |
| South of Triple Goose Creek | 0.385 (0.73) | 0.072 (0.17) | 0.12 |
| North-west Andros | 0.335 (0.66) | 0.068 (0.16) | 0.12 |
| Joulters / North Joulters | 0.063 / 0.023 | 0.063 / 0.023 | no worse |

- These are the gauges the published maps were made from, so this shows that we apply the maps rightly, not that the maps are
  right between gauges. The boat soundings are the outside check: more than 4 km inside the line their spread is 0.115 m with the
  bank tide and 0.389 m with the ocean tide.
- Blend with the nearest station: from 0.5 km outside to 1.5 km inside the line. Chosen with the same soundings: up to 2 km inside
  the line the bank tide already fits better than the ocean's.
- The rest of the inner bank (over 8 km by water from the ocean's edge and 5 km from any station) keeps the nearest station's
  figure, now with "ocean-side tide, may be hours later here". No number is made up there. The same words stand beside a route's
  shallowest place. All 18 NOAA stations lie outside this area.
- In the example picture the route's start reads 0.9 ft; its shallowest place, on the bank, reads 2.7 ft with low water 3 h later.

## 3. Lights, beacons and buoys

- Added: 155 lights from the list, 17 beacons, 10 buoys. 39 extinguished lights are left out; 6 are left to the chart's own.
- Edition: the 2024 one (corrected to Notice 47, 23 Nov 2024). NGA's site gave "503" four times in an hour, and the web archive has no
  later copy. **Lights changed since then are wrong here.**
- 26 lights take OSM's position because it is finer and agrees with the list. At Pinder Point the list is 0.8 and 1.8 km off; the OSM
  masts match height, bearing and spacing. Rear range lights are placed by the list's own distance and bearing from the front light.
- Positions given only to 0.1 minute (up to about 100 m off) are labelled "PA".
- 49 marks lay over 300 m from land, reef or a chart mark. All were looked at: AUTEC towers, jetties, channel piles, rocks on shoals.
  One, Bitter Guana Cay (12128), could not be explained and is left out.

## 4. Deep contours

- GEBCO 2026, 50 to 5,000 m, zoom 4 to 10. Of the ocean deeper than 50 m, 78 % was never sounded, so most lines (37,000 of 45,000 km)
  show only with "Include inferred features" on. With it off the map shows broken pieces, most of them north of Nassau.
- 1,408 lines found, 831 kept. Lines under 5 km are dropped, except at 50 and 100 m, where they are shoals and pinnacles.
- A sounded run under 1 km inside predicted ground counts as predicted. This errs to the unsure side.
- One build with labels came out at 1.02 MB, over the limit. Fixed by that rule and slightly simpler lines, not by the limit.

## 5. Rocks from the military map

### Matching distance: 25 m
It is the position error the source states for every rock we could check (3,642, in 10 of its 16 cells). A rock is kept when the
**shallowest** depth we draw within 25 m is still over 2 m: then no shoal we already show can explain it. The plan's 403 was a
first count, before land and distance were settled.

| Distance | 0 m | 10 m | **25 m** | 50 m |
|---|---|---|---|---|
| Rocks | 580 | 452 | **390** | 331 |

5,651 in the source; 3,355 off land; 2,897 with a depth in our grids; 390 over 2 m; 379 of them where the map draws that depth; 23 inside
reefs we draw from OSM; none by a rock already drawn; **356 kept**. Our depth there is 3.6 m in the middle case. (The table counts
before the last three steps.) Ten of the 356 lie within 25 m of a drawn band that starts under 6 ft; they stay, on the careful side.

### On the map
An orange dotted cross, "rock? 1996", at every zoom and with inferred features off, unlike the black surveyed rocks. A tap gives the source
and the image year. Years: 1975 (46 rocks, from paper sheets), 1991-1996 (134), 2001-2008 (175), 2012 (1).

### Do they show on the imagery?

| Look | Rocks: clear / possible / nothing | Points 200 m away, for comparison |
|---|---|---|
| 1. 20 at random, Sentinel-2 (10 m) | 6 / 7 / 7 | not looked at |
| 2. 20 + 20, blind, 1 m images, murky water | 3 clear | 1 clear |
| 3. 20 + 20 new ones, blind, Sentinel-2 | **8 / 4 / 8** | 1 / 4 / 15 |

- So the rocks are real as a group (8 against 1), but one alone is no better than about even. A small rock can hide in a 10 m pixel, so
  "nothing" does not disprove it. Only 29 of the 356 have 1 m images.
- One rock of look 1 is among the 11 since left out (below); looks 2 and 3 hold none of them.
- The 1975 ones did worst: 0 clear of 7 looked at. Too few to drop them.

### Routes
A rock costs, never closes: full weight within 25 m, none past 50 m. The panel adds "Unverified rock within 160 ft: 1".
319 runs over all the owner's Bahamas cases and lines, mostly at 3 and 4 ft: 310 found before, 310 after; none lost, none with more red
line; 14 changed. Without the new file, 71 of 71 checked are identical. Time per route: 928 to 941 ms.

| Case that changes | Depth | Length before | Change | Moves sideways up to |
|---|---|---|---|---|
| Great Sale - Green Turtle | 3 ft | 101.35 km | -84 m | 308 m |
| Great Sale - Green Turtle | 4 ft | 101.78 | +82 | 140 |
| Morgan's Bluff - Bimini (owner case and owner line, 2 runs) | 3 ft | 148.46 | +1 | 112 |
| Morgan's Bluff - Bimini (same 2 runs) | 4 ft | 148.8 | 0 | 2 |
| Bimini - Andros Town channel | 3 ft | 211.84 | +67 | 95 |
| Bimini - Andros Town channel | 4 ft | 215.24 | +6 | 41 |
| Bimini - Andros Town | 3 ft | 211.85 | +38 | 92 |
| Bimini - Andros Town | 4 ft | 215.24 | +24 | 92 |
| Bimini - Morgan's Bluff - Andros Town, leg 2 | 3 ft | 60.92 | -22 | 80 |
| Bimini - Morgan's Bluff - Andros Town, leg 2 | 5 ft | 66.22 | +7 | 52 |
| Allan's Cay - Highborne | 3 and 4 ft (2 runs) | 3.68 | 0 | 10 |

The runs were made with 367 rocks. The 11 since left out lie over 300 km from every route run, so nothing here changes.
A route can get shorter because the router weighs depth and distance from shore too, not length alone.

## 6. What is weak
- Rocks: only the image look tests them. The six cells not opened are taken to have the same 25 m error.
- The map posts say "Public Release" and "UK MOD Crown copyright 2015"; 3,204 of the 3,642 rocks also say "REL MGCP participating
  nations". Written plainly in docs/sources/mgcp-dorian.md; use decided by the owner.
- The source's water-level code (is the rock awash or always under?) was not decoded, so the map does not say.
- Lights: one source, two years old, with 0.1 minute positions for many.

## 7. Checks, files and sources
- Independent check by an agent that had not seen the work: the three tide errors came out the same (0.068, 0.073, 0.080 m), and the app's
  own tide code gave the same heights within 2 mm at three times. Lights: 15 of 15 match the PDF; none of the 39 extinguished is drawn.
  Rocks: 40 of 40 rejected ones had a valid reason, but **11 kept ones lay where the map draws no depth**; they are now out.
- Tests: full fast run, 941 passed, 3 failed. Two were ours and are fixed. The third is a time limit: Miami - Florida Bay took 3.3 s
  against 3 s, with the CFD run on the machine. The older router takes 2.7 to 3.0 s there and the new one 2.7 to 3.1 s (3 and 11 runs
  of the same route), so it sits at the limit with or without this work.
- Code: `gisnav.banktide`, `gisnav.marine.lightlist`, `gisnav.deepcontours`, `gisnav.maprocks`; pipeline steps in config/pipelines.yaml.
- Staged for the next assemble in `data/work/bahamas/`: `tides/bank.json`, `marine-lights/`, `deep-contours/`, `map-rocks/` (route runs in
  `map-rocks/cases/runs.jsonl`). In all about 1.2 MB more in the pack.
- Sources with terms and checksums: docs/sources/ geyman-maloof-andros.md, nga-pub110.md, osm-seamarks.md, gebco.md, mgcp-dorian.md.

## For the state file
- Bahamas batch #1081 built and staged, not in a pack: inner-bank tide, 155 lights + 27 beacons/buoys, deep contours, 356 unverified
  rocks (0057). Note: docs/research/2026-12-25-bahamas-batch-tide-lights-rocks.md.
- Next Bahamas assemble copies them in; Pub. 110 is the 2024 edition (NGA site down 12-25).

## Owner items
- Keep the 46 rocks from the 1975 paper sheets? Default: keep (0 of 7 looked at showed clearly; too few to judge).
