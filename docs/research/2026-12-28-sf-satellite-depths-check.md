# South Florida satellite depths: the check report (pg-run #1221)

Reader: the owner, who decides which areas, if any, go into a pack (decision 0052, PROPOSED). Nothing was put in a pack.

## Answer
**Only Florida Bay passes.** It passes both the gate and the airborne laser test: half the water is within 0.23 m (9 in), nine tenths within
0.56 m (2 ft). The estimate shows where the banks and basins lie. It adds little inside a basin, and it reads the banks too deep. Everywhere else the estimate fails or cannot be judged.

| water | result | charted under 18 m | would gain a depth | error against airborne laser, 1-10 m deep: middle / 9 of 10 / bias |
|---|---|---|---|---|
| Florida Bay (tile 17RNH) | **pass** | 1,754 km2 | **620 km2** | 0.23 / 0.56 / +0.15 m |
| Biscayne | fail (laser) | 1,319 km2 | none | 0.61 / 2.30 / -0.27 m |
| Keys, ocean side, Marquesas, Dry Tortugas | fail (laser in the east, gate in the west) | 6,425 km2 | none | 0.72 / 3.33 / -0.28 m |
| Ten Thousand Islands | fail (gate) | 2,171 km2 | none | 1.16 / 1.63 / -1.16 m |
| Gulf side | fail or no tracks (gate) | 10,660 km2 | none | 1.68 / 2.62 / -1.68 m |

Plus = the estimate reads deeper than the truth. Florida Bay and Biscayne after both gates, the others before the chart gate. One 107 km2 strip of the Gulf side beside Florida Bay also passes on paper, but on only
13 km2 of laser; in the water a pack would draw, only 1 km2 was checked, and there it does worse than one constant depth. Leave it out.

**What the pack would look like.** A pack draws an estimate only where the chart has no reading within 250 m and holds it to the
chart's limits. In Florida Bay that leaves a lace of patches between the soundings, not the full picture of banks and basins that the
estimate itself shows (picture 1). The gain is modest.
Putting it in takes a small code change: today the code ships whole tiles, and tile 17RNH also holds failed Keys and Biscayne water.

**The router would not change.** Florida Bay has no wide chart band, and its tile fails the routing gate as well. The most the router could
have changed with all of gate A and B is 1.6 km2, all in Biscayne, which fails C.

**Recommendation.** Florida Bay on the map only, only in the 5 km squares where the laser was flown and agrees: 267 km2 of the 620. No routing. Nothing
anywhere else. As drawn there it is off by 0.16 m in the middle; the Bahamas depths the owner accepted are at 0.23 m (measured on other water, so not like for like).
Cutting it down to the checked squares was decided after seeing the results; it is stricter than the pass lines, not looser. The other 353 km2 wait for a check. Without a yes, nothing goes in.

**Checked by a second route.** An independent agent, without these scripts or numbers, drew random cells and read the 2018-19 Keys survey at full 1 m
detail. Same verdicts: Florida Bay passes (0.25 / 0.63 / +0.16 m), Keys ocean side (0.73 / 2.34 / -0.33) and Biscayne (0.63 / 2.36 / -0.24) fail. On
that survey alone the banks look worse: +0.48 m under 1 m deep.

## Where it reads deeper than the truth: the dangerous side
- **Florida Bay, on the banks.** Water truly under 1 m reads 0.35 m too deep in the middle, and 31 % of it over 0.5 m too deep.
  In the pack (held to the chart's limits): 0.23 m and 15 %. Of the water truly under 1 ft at low water, 13 % would show 3 ft or more
  (1.1 km2 of the 215 km2 checked). Over 1 m too deep is rare: under 0.1 %.
- **Reef side of the Keys, 5-8 m deep:** 13 % reads over 1 m too deep. Worst 5 km square, off Lower Matecumbe Key: 24 % (picture 3).
- **Biscayne, on the flats under 1 m:** 0.61 m too deep in the middle; against chart soundings under 1 m, 32 % read over 1 m too deep.
- **West of 81 W the satellite's own laser disagrees even more:** on the kept-out tracks 53 % (17RLH) and 12 % (17RMJ) of the water under 3 m
  came out over 5 m. The finished grid hides this, because it takes the shallower of two models: there it mostly reads far too shallow.

The estimate is unsafe on thin water everywhere: under 1 m it reads too deep in all waters but the Ten Thousand Islands.

## Per tile
Gate A on kept-out satellite laser tracks. Laser and charts: the finished grid before the chart gate cut anything. Metres.

| tile | samples / tracks | median | 9 of 10 | bias | under 3 m shown over 5 m | gate A | airborne laser: median / 9 of 10 / bias (km2) | charts: bias, share over 1 m too deep |
|---|---|---|---|---|---|---|---|---|
| 17RNH upper Keys, Florida Bay | 21,413 / 7 | 0.33 | 1.20 | -0.02 | 0.4 % | **pass** | 0.42 / 1.77 / +0.10 (1,595) | +0.40, 19 % |
| 17RNJ Biscayne | 10,394 / 3 | 0.22 | 1.07 | -0.09 | 0.2 % | **pass** | 0.66 / 2.37 / -0.18 (634) | +0.17, 17 % |
| 17RMH middle and lower Keys | 28,135 / 9 | 0.56 | 3.09 | -0.02 | 4.8 % | fail | 0.53 / 2.84 / -0.11 (1,684) | +0.10, 14 % |
| 17RMJ Everglades coast | 7,098 / 8 | 1.76 | 5.36 | +0.61 | 12.4 % | fail | 1.17 / 1.67 / -1.17 (243) | -1.14, 0 % |
| 17RLH Key West to Marquesas | 5,063 / 9 | 2.53 | 8.03 | +0.54 | 53 % | fail | 2.34 / 5.92 / -2.34 (412) | -2.63, 3 % |
| 17RKH Dry Tortugas | 109 / 1 | | | | | no data | 0.51 / 1.89 / -0.31 (19) | -1.58, 14 % |
| 17RLJ, 17RLK Gulf | 184 / 6, 127 / 4 | | | | | no data | none | -9.4 and -7.0, 0 % |
| 17RMK, 17RNK, 16RHN slivers | 0 | | | | | no data | none | |

The gate alone would have passed Biscayne: it has three satellite tracks, and most of their samples are under 3 m deep, where the estimate does
best. The airborne survey caught it.

**Second gate (chart soundings, 5 km squares).** It cut 416.7 km2 of 17RNH and 218.2 km2 of 17RNJ (whole tiles, deep water included), all on the ocean side and in Biscayne, none in Florida Bay.

## By depth band
Estimate less airborne laser: bias, and the share over 1 m too deep. Florida Bay after all gates; the others before the chart gate cut
anything, to show the method itself.

| true depth | Florida Bay | Ten Thousand Islands | Gulf side | Keys | Biscayne |
|---|---|---|---|---|---|
| 0-1 m | +0.35, 0.5 % | -0.14, 0 % | +0.36, 0.5 % | +0.47, 3.1 % | +0.63, 6.9 % |
| 1-2 m | +0.18, 0.2 % | -0.90, 0 % | +0.01, 0 % | +0.16, 1.6 % | +0.34, 5.3 % |
| 2-3 m | +0.08, 0.8 % | -1.44, 0 % | -0.44, 0 % | -0.17, 3.4 % | -0.08, 4.1 % |
| 3-5 m | -0.68, 6.1 % (5 km2) | -2.50, 0 % (1 km2) | -1.92, 0 % | -1.01, 8.6 % | -0.85, 5.6 % |
| 5-8 m | | | -3.54, 0 % (2 km2) | -0.95, 12.9 % | -0.22, 10.3 % |
| 8-12 m | | | | -1.76, 5.0 % | -0.36, 4.2 % |

The same against charted soundings (old, and picked for shoals, so plus is expected):

| charted depth | Florida Bay | Ten Thousand Islands | Gulf side | Keys | Biscayne |
|---|---|---|---|---|---|
| 0-1 m | +0.52, 10 % | -0.14, 0 % | +0.28, 5 % | +0.71, 21 % | +0.82, 32 % |
| 1-2 m | +0.34, 3 % | -0.84, 0 % | -0.17, 0 % | +0.45, 12 % | +0.39, 12 % |
| 2-3 m | +0.11, 3 % | -1.65, 0 % | -0.75, 0 % | +0.07, 14 % | -0.16, 9 % |
| 3-5 m | -1.51, 0 % | -2.35, 0 % | -1.91, 0 % | -0.38, 22 % | -0.76, 20 % |
| 5-8 m | | -3.41, 0 % | -4.48, 0 % | -1.44, 20 % | -0.66, 19 % |
| 8-12 m | | | -7.50, 0 % | -4.76, 4 % | -3.53, 6 % |

In murky water (Gulf side, Ten Thousand Islands) the satellite sees the water, not the bottom, and calls almost everything 1.5 to 3 m deep.

## Is the Florida Bay pass real?
- **It knows banks from basins, not much more.** Over all depths it is off by 0.24 m in the middle, one flat depth by 0.40 m; correlation 0.85. In water over
  1 m deep the lead is thin: 0.23 against 0.30 m. Inside single 5 km squares it beats the square's own flat depth in only 11 of 51.
- In the water a pack would draw, held to the chart's limits, it is off by 0.16 m in the middle; the middle of the chart's own band by 0.64 m.
- Where it shows over 3 m (10 km2) it is wrong: 74 % of that is over 0.5 m too deep.
- **Over half of it has no laser check.** The surveys cover the side by the Keys and the north-east. Of the 620 km2, 279 km2 lie in 5 km squares with laser
  and 341 km2, the inner and western bay, in squares without. Three other sources reach there, and all say it reads too shallow, the safe side:
  sonar -0.29 m (10 km2), kept-out satellite tracks -0.27 m (1,114 samples), chart soundings -0.14 m (748). Over 1 m too deep in water 0.5-3 m deep:
  at most 0.5 % in each. That is thin evidence, not a test.
- Two surveys agree on the pass: Keys 2018-19 (335 km2; 0.26 m, bias +0.17) and Key Largo 2018, read through CUDEM (409 km2; 0.20 m, +0.13). Of the
  water a pack would draw, 196 of the 215 checked km2 rest on Key Largo, whose holes CUDEM may have filled.
- Seven of the 55 squares with laser miss a near-miss line when judged alone; they hold 13 km2 of the 620.

## How much water
| | km2 |
|---|---|
| charted under 18 m | 22,329 |
| of it with no chart reading within 250 m | 12,930 |
| a pack would draw after gates A and B | 888 |
| **after the laser test: Florida Bay** | **620** |

Wide chart bands, the only place the router may use an estimate: 138 km2, of which 35 km2 have no reading near and 5 km2 start at 0 ft. 1.6 km2 of
that has a routing estimate after A and B, none after C.

## Pass lines, written down before any result was looked at
Committed on 2026-12-28 while the downloads were still running. Settings: 20 m pictures, router rules unchanged, `ship: false`.

**A. The gate of decision 0032, unchanged, per picture tile.** Laser tracks of the ICESat-2 satellite that were kept out of the
fit, water 1-10 m deep: median error at most 0.50 m, 9 of 10 errors within 1.50 m, bias within 0.30 m, at most 2 % of the water
truly under 3 m shown deeper than 5 m. Near miss: 0.60 / 1.80 / 0.40 m, same 2 %. A tile that fails, or has no tracks, gets no depths.

**B. The chart gate, unchanged (`grid.CHART_LIMITS`, set in December 2026), per 5 km square.** Charted soundings under 14 m outside dredged
areas: pass if the estimate reads at most 0.5 m deeper in the middle and at most 25 % of soundings read over 1 m too deep; near
1.0 m and 40 %; a square that fails is cut; a square with fewer than 10 soundings counts as unchecked.

**C. The independent test: airborne laser, per tile and water area, on what is left after A and B.** Never used in the fit. Cells of
20 m, laser depth 1-10 m under chart datum (MLLW):

| | median error | 9 of 10 within | bias | true under 3 m shown over 5 m | true 0.5-3 m shown over 1 m too deep |
|---|---|---|---|---|---|
| pass | 0.50 m | 1.50 m | 0.30 m | 2 % | 5 % |
| near miss | 0.60 m | 1.80 m | 0.40 m | 2 % | 8 % |

The first four are 0032's. The last is new and looks at the dangerous side only; the Bahamas tiles that shipped had 2.2 %, their
worst bottom type 6.4 %. Fewer than 2,500 cells (1 km2) or fewer than three 5 km squares: "not tested".

**What each outcome means, decided now.** Pass or near miss in both A and C: the area may be offered to the owner (near miss: marked
lower confidence). Fail in A or C: no depths, whatever the other says. Not tested in C: not recommended, and said so.

**What counts as airborne laser.** CUDEM is a mix. Its source map shows land laser that sees only the water's surface, sonar, old
soundings and chart digits beside the seabed laser. So the test uses the seabed laser surveys themselves (NOAA NGS), with their holes left as
holes, and from CUDEM only cells whose source is a seabed laser survey. CUDEM's sonar cells are reported apart, as a second look.
Heights go from NAVD88 to MLLW with NOAA VDatum, not with the tide stations the estimate uses, so a datum fault shows up as error.

**The five waters** are drawn in `scripts/sdb_sf_areas.py`: Florida Bay, Ten Thousand Islands, Biscayne (with Card Sound and the ocean side up
to Fort Lauderdale), Keys (ocean side, lower Keys, Marquesas, Dry Tortugas), Gulf side (the rest).

## Pictures
In `/data/runner/reports/gisnav-sf-depths/`, on the box: `0-pass-fail-map.png`, `1-florida-bay.png`, `2-biscayne-bay.png`, `3-worst-place-lower-matecumbe.png`.
"Worst" = the largest share over 1 m too deep among 5 km squares with at least 20 km2 checked, in the two tiles that passed gate A.

## Weak points
- Airborne laser has holes where the water is murky, so it tests the clearer water. The same is true of the satellite laser used for the fit.
- The laser was flown in 2018-2019 (Everglades 2024, Miami 2017, Dry Tortugas 2015); the pictures are from 2024-2026. Sand moves.
- A 20 m cell hides narrow cuts and small shoals. The laser depth is the cell's mean, not its shallowest point.
- The chart soundings are both the second gate and a comparison, so the comparison after the gate is flattered. Tables show it before the gate.
- The fit used two satellite passes per track. More passes could rescue the tiles with few tracks; the two murky coasts would stay murky.

## Data and how to repeat it
| what | source | read |
|---|---|---|
| Sentinel-2 L2A, 11 tiles, 5-7 scenes each | Earth Search (AWS) | 2.04 GB |
| ICESat-2 ATL24, 22 cells, 206 passes, 102,089 bins | NASA OpenAltimetry, no account | bins 5 MB kept |
| Seabed laser: Keys 2018-19 (9060), Everglades 2024 (14654), Miami 2017 (8728), Dry Tortugas 2015 (6212) | NOAA Digital Coast (AWS) | overviews |
| CUDEM 1/9 arc-second, 27 tiles, with its source map | NOAA NCEI (AWS) | overviews, 0.15 GB |
| NAVD88 to MLLW, 1,497 points | NOAA VDatum web service | |

Every download worked; none had to be replaced. CUDEM's laser cells and the surveys agree (middle difference 0.00 m, 9 of 10 within 0.03 m). Checksums:
`data/2026-12-28-sf-satellite-depths-checksums.json`; scene lists and NOAA file tags beside the data in `data/work/south-florida/sdb/`.

```
python -m gisnav.sdb refl|atl24|fit|grid|check --region south-florida
python scripts/sdb_sf_truth.py datum laser cudem merge
python scripts/sdb_sf_check.py diag tables
python scripts/sdb_sf_pictures.py <folder>
```
`rules.sdb.ship` is still false: the grids are on disk and nothing reads them into a pack or the router.
