# Bahamas batch, step 7: TCarta's depths as a check on ours, and a better layer of our own

Date: 2026-12-25. Task #1083. Built and tested only: no pack, no release. Decision 0059 (PROPOSED).

## 1. For the owner

**The new layer is better than ours. It is built; nine small places need closing by hand before it ships.** Between 3 and 33 ft of water, 9 of 10 depths are now within 0.60 m (2 ft) of the laser instead
of 0.84 m, and half as many read over 1 m too deep (0.9 % against 1.8 %). In the shallow water that decides, 0-5 m, too-deep readings fall by a third. Under
about 5 ft nothing changes: nothing we tried did better there without new too-deep spots.

**Three things to know:**
1. **TCarta by itself is weaker than our own depths**, in every depth of water. At 16 large places where the two disagree the laser could decide 13: ours was right
   at 11, TCarta at 2.
2. **Most of the gain comes from the other set**, the free 30 m "Thomas" depths found by #1078. On the Great Bahama Bank TCarta adds nothing on top of it. TCarta
   helps a little where Thomas has nothing: Little Bahama Bank and the south-east. I added Thomas to the test myself.
3. **The new layer is our own.** The two sets are inputs from which our model learns; neither is drawn, packed or offered.

**What you would see:**
- Bimini, Great Isaac and the bank to the east get depths on the map (2,241 km2). Today only the router knows them.
- Bank depths that read too shallow today get deeper, and some that read too deep get shallower. Where the two differ by over 1 m the laser backs the
  new depth: in 94 % of cases where it is deeper, 58 % where it is shallower.
- Routes: all 37 of your cases still work at 3, 4 and 5 ft, with the same water shown red (at most 8 m more). The South Bight routes keep their water. Details in section 6.
- The routing file and the fine depth layer get smaller, because the new layer is less grainy: about 80 MB off the pack.

**Not solved:** a 5 ft boat gains 71 km2 and a 6 ft boat 209 km2 of water that was just too shallow before, mostly by a few inches (section 6). At nine
small places the laser says that is wrong; they are listed and should be closed by hand first. At Cay Sal the new depths read deeper than the old NOAA chart more often
than today's do (section 5). On Little Bahama Bank one TCarta seam shows, a 1.4 ft step in 18 ft of water. The corner north-west of Little Bahama Bank (17RPL) stays blank: it failed on fresh laser dates.
Around Glass Window, north Eleuthera, today's depths stay, because the boat soundings there were matched worse.

**Your call:** use it in the next batch? I recommend yes. If you would rather keep TCarta out altogether, the layer with Thomas alone is as good on the Great Bahama
Bank and opens Bimini too; Little Bahama Bank and the south-east then stay as today. A short letter asking TCarta's permission is in section 9; not sent.

## 2. Rules written down before the run that counts

Committed after one pilot (8 of 44 tiles, 12,000 laser points each, tile model only) and before any score of the full run.

**What the pilot showed was achievable** (held-out tracks, middle error / 90 % of errors / share over 1 m too deep, 3-5 m): ours
0.21 / 0.63 / 1.8; with TCarta's 100 m depths as an extra input 0.20 / 0.57 / 1.4; TCarta alone, recalibrated 0.40 / 1.10 / 6.8; with
TCarta and the 30 m Thomas set as inputs 0.14 / 0.41 / 1.4. Under 2 m TCarta as input was no help (90 % 0.58 against 0.51 m).

**Candidates.** Every one is scored in the form that would ship: the shallower of the tile's model and the shared model.

| Name | What it is |
|---|---|
| ours | today's depths, refitted by #1082 |
| tcarta alone | TCarta 100 m, recalibrated on the tile's laser tracks |
| average | ours and "tcarta alone", weighted by their squared error on the tile's other tracks, per depth band |
| input | our model with TCarta's depth as a fourth input |
| input, deep | ours up to 2 m, "input" from 4 m, blended between |
| both, both deep | the same two with the Thomas set as a fifth input where it exists. Added by this task, not in the order |
| filler | "input" or "both" only where our tile fails today |

**Scored on** tracks the tile model has not seen and tiles the shared model has not seen; drawn tiles only; all points, points of 2022
and later, and points of 2022 and later over 2 km from any older laser point we hold.

**A candidate passes when:**
1. every tile drawn today still meets the 0032 limits, and every tile routed today still passes the 0032 routing gate. A tile that
   would lose either keeps today's model; more than three such tiles fail the candidate;
2. in each band 0-1, 1-2, 2-3, 3-5, 5-8 and 8-12 m, on all points and on those of 2022 and later: the middle error, the 90 % error and the share over
   1 m too deep are no worse than today's (equal means within 0.01 m, or 0.1 points);
3. it is better where it matters: the 90 % error over 0-5 m falls by at least 5 %, or the share over 1 m too deep over 0-5 m falls by at least a fifth;
4. the boat soundings are no worse than the recorded baseline;
5. the step between overlapping tiles is no larger than today's (median and 90 %);
   Added after the disagreement map and before any score of the full run: TCarta has straight steps of its own along 25.25 N, 23.4 N and 78 W.
   Across those lines the new layer's step may be at most 0.05 m larger (median) than today's;
6. every owner route that exists today still exists at 3, 4 and 5 ft, and has no more than 0.1 km more red.

**Winner:** of those that pass, the smallest 90 % error over 0-5 m on points of 2022 and later. "both" may win only if it closes no owner
route; the "input" layer is then built as well, so the owner can choose.
**Near miss:** a miss of rule 2 in one band by up to 0.02 m or 0.3 points is reported and does not fail the candidate; anything more does.
**If nothing passes:** ours stays, TCarta is used for the check and the filler. A filler tile must pass the 0032 limits on its own.

## 3. The check: TCarta against our depths

**What was fetched.** The offered files, by #1080 on 2026-12-25; this task downloaded nothing more. Sizes, checksums and the rest are in
`docs/sources/tcarta-bahamas-sdb.md`.
- The 100 m set as a grid (27 MB). This is what everything below uses.
- The 10 m file for the Little Bahama Bank (294 MB). It holds coloured pictures; read back through its colour ramp it gives the 100 m set
  within about 0.1 m, so it carries no more depth.
- 153 vector tiles with 1 m contours. Tried as an extra input in eight areas (68,271 laser points): no gain over the
  100 m set (90 % of errors under 1.43 against 1.44 m). So the rest was not fetched. Neither service refused anything.

**One datum.** Ours is low water (MLLW), the laser is mean sea level, TCarta says lowest astronomical tide, which lies 0.25 m under low water here
(18 stations, 0.23-0.33 m). TCarta's file is labelled as a geoid height, but against the laser it reads like the item page says.

**How independent is the laser?** Not fully. Ours, TCarta and Thomas are all fitted to ICESat-2. Ours is always scored on tracks left out. TCarta used
2017-2021 pictures, so points of 2022 and later are the fairest, and those over 2 km from any older laser point fairer still.

**Error against the laser, 2022 and later, all at one zero level** (middle error / 90 % of errors under, m / share over 1 m too deep, %):

| Depth | Ours today | TCarta 100 m | Thomas 30 m, where it exists |
|---|---|---|---|
| 0-1 m | .19 / .59 / 2.8 | .36 / 1.10 / 10.8 | .41 / .73 / 5.9 |
| 1-2 m | .16 / .51 / 1.3 | .38 / .97 / 6.8 | .16 / .42 / 2.0 |
| 2-3 m | .20 / .80 / 1.6 | .43 / 1.02 / 4.6 | .16 / .44 / 0.7 |
| 3-5 m | .22 / .81 / 1.6 | .48 / 1.14 / 7.4 | .16 / .47 / 0.7 |
| 5-8 m | .34 / 1.02 / 1.2 | .51 / 1.36 / 3.4 | .23 / .69 / 0.4 |
| 8-12 m | .41 / 1.20 / 2.0 | .44 / 1.21 / 6.8 | .23 / .69 / 0.3 |
| **1-10 m** | **.29 / .97 / 1.6** | **.48 / 1.24 / 5.2** | **.21 / .64 / 0.6** |

TCarta on its own is weaker than ours in every band. Read without moving its zero level it would look safer (1.3 % too deep) but 0.85 m too shallow.
GEBCO 2026, unshifted, 1-10 m: .88 / 1.91 / 3.9. Thomas, trained on much of the same laser, is the best of the three where it exists, except under 1 m.

**Against depths nobody was fitted to** (the tile models alone, without the shared shoal guard; middle offset / share over 1 m too deep once that offset is out):

| Place | Depth | Points from | Ours | Ours + TCarta | Ours + both |
|---|---|---|---|---|---|
| Andros | 0-3 m | boat | +0.12 m / 3.5 % | +0.15 / 3.3 % | +0.12 / 0.2 % |
| Andros | 3-6 m | boat | +0.34 / 15.8 % | +0.04 / 4.0 % | -0.28 / 0.8 % |
| Glass Window | 3-6 m | boat | +0.10 / 14.5 % | +0.24 / 11.8 % | +0.16 / 7.2 % |
| Cay Sal | 6-14 m | NOAA chart | +1.14 / 10.4 % | +1.19 / 8.3 % | no Thomas there |

On the NOAA chart at Cay Sal TCarta alone has 24 %, GEBCO 26 %. Charted soundings there are old and chosen shallow, so all sets look too deep.
Under 3 m at Cay Sal every set is far off (ours 7 m, TCarta 1.6 m): clear water over old, chosen soundings. Nothing here is drawn from it.

**Where they disagree** (105,267 km2 compared, same datum):

| | Over 0.5 m | Over 1 m |
|---|---|---|
| TCarta shallower than ours | 18,084 km2 | 5,445 km2 |
| TCarta deeper than ours | 34,405 km2 | 14,978 km2 |

| Our depth | Compared | TCarta shallower by over 0.5 / 1 m | Deeper by over 0.5 / 1 m |
|---|---|---|---|
| 0-1 m | 3,585 km2 | 441 / 85 | 1,055 / 443 |
| 1-2 m | 5,188 | 537 / 86 | 1,499 / 583 |
| 2-3 m | 6,655 | 1,145 / 300 | 2,052 / 790 |
| 3-5 m | 19,942 | 3,598 / 902 | 5,977 / 2,460 |
| 5-8 m | 36,789 | 7,384 / 2,421 | 10,228 / 3,990 |
| 8-15 m | 33,107 | 4,979 / 1,650 | 13,593 / 6,713 |

TCarta has a depth on 6,318 km2 where ours has none; ours has one on 2,878 km2 where TCarta has none.
Map: `0-where-tcarta-and-ours-disagree.png` in the report folder. By tile, worst first:

| Tile | Compared km2 | TCarta minus ours, middle | Shallower by over 0.5 / 1 m, km2 | Deeper by over 0.5 / 1 m | 90 % error against the laser, 2022 on: ours / TCarta, same datum / new layer |
|---|---|---|---|---|---|
| 17QQG | 11,704 | +0.04 | 2,297 / 823 | 2,931 / 909 | 1.04 / 1.16 / 0.84 |
| 18RTQ | 6,163 | +0.54 | 307 / 75 | 3,213 / 1,643 | 0.77 / 1.04 / 0.74 |
| 18QUL | 11,542 | +0.24 | 1,361 / 372 | 3,938 / 1,325 | 0.68 / 0.93 / 0.5 |
| 18RUN | 5,461 | +0.11 | 1,238 / 434 | 1,951 / 1,230 | 1.05 / 1.29 / 0.53 |
| 17QRG | 6,237 | +0.40 | 288 / 49 | 2,765 / 1,573 | 0.81 / 1.0 / 0.55 |
| 17RQJ | 7,462 | +0.35 | 714 / 217 | 2,991 / 1,262 | 0.86 / 1.12 / 0.75 |
| 18QUK | 5,036 | +0.41 | 329 / 46 | 2,269 / 1,116 | 1.15 / 0.95 / 0.6 |
| 18QTM | 5,540 | +0.27 | 462 / 84 | 2,028 / 1,060 | 1.19 / 1.81 / 0.89 |
| 17QNG | 2,684 | +0.35 | 554 / 202 | 1,220 / 870 | 1.45 / 1.3 / 1.12 |
| 18QUM | 5,835 | -0.02 | 1,342 / 493 | 1,267 / 539 | 0.72 / 0.93 / 0.42 |
| 17RQH | 8,853 | +0.09 | 1,694 / 269 | 2,568 / 736 | 1.01 / 1.27 / 0.88 |
| 18QVL | 4,829 | +0.24 | 879 / 228 | 1,762 / 768 | 0.52 / 1.15 / 0.45 |
| 17RRH | 4,611 | -0.32 | 1,798 / 590 | 779 / 403 | 1.22 / 1.6 / 0.6 |
| 18QTL | 11,473 | +0.20 | 868 / 58 | 3,241 / 900 | 0.71 / 0.81 / 0.53 |
| 18QVK | 1,813 | +1.00 | 112 / 46 | 1,329 / 911 | 1.28 / 2.02 / 0.75 |
| 17QRF | 11,327 | +0.19 | 989 / 101 | 3,146 / 809 | 0.66 / 0.92 / 0.35 |
| 17RQL | 3,386 | +0.18 | 454 / 80 | 1,265 / 789 | 1.18 / 1.19 / 0.92 |
| 18RUP | 1,508 | +0.22 | 519 / 386 | 651 / 467 | 2.04 / 3.46 / 1.11 |
| 18QTK | 3,049 | -0.07 | 823 / 405 | 669 / 221 | 1.76 / 0.54 / 0.52 |
| 17RRJ | 2,148 | +0.29 | 217 / 52 | 868 / 569 | 0.64 / 0.92 / 0.57 |
| 18RTP | 2,136 | +0.30 | 210 / 51 | 879 / 567 | - / - / - |
| 17QQF | 6,077 | +0.21 | 1,034 / 195 | 1,953 / 321 | 0.9 / 0.92 / 0.68 |
| 17QRE | 2,218 | -0.17 | 711 / 356 | 373 / 156 | 0.67 / 1.23 / 0.51 |
| 17RQK | 5,036 | -0.27 | 1,758 / 269 | 570 / 217 | 1.45 / 1.19 / 1.16 |
| 18QVM | 1,670 | +0.45 | 173 / 79 | 789 / 398 | 0.61 / 0.98 / 0.69 |
| 18RVN | 906 | -0.03 | 254 / 87 | 242 / 120 | 0.85 / 1.14 / 0.74 |
| 18QWL | 1,007 | +0.25 | 74 / 22 | 315 / 170 | 0.69 / 1.24 / 0.73 |
| 18QWK | 1,253 | -0.07 | 256 / 95 | 254 / 93 | 0.56 / 0.93 / 0.54 |
| 18QXJ | 279 | -0.43 | 133 / 97 | 66 / 46 | 1.34 / 2.75 / 0.97 |
| 18QWM | 224 | +1.06 | 43 / 27 | 139 / 115 | 1.17 / 2.4 / 1.29 |
| 18QXK | 454 | +0.25 | 82 / 42 | 176 / 86 | 0.51 / 1.26 / 0.49 |
| 18QXL | 380 | +0.00 | 103 / 54 | 122 / 73 | 1.23 / 2.02 / 1.17 |
| 17RPK | 792 | -0.24 | 242 / 59 | 67 / 15 | 0.93 / 0.96 / 0.71 |


**Who is right?** The 16 largest places were looked at on our Sentinel-2 pictures, with every laser point there. The laser decides 13: **ours is right at 11, TCarta at 2**
(at one of these our own seam between two satellite scenes shows). Three have no laser and the pictures cannot settle them.
Example: at 23.93 N 77.93 W TCarta draws a 6 m basin that neither the pictures nor the laser show.

## 4. The test: which layer is best

2,107,516 laser points in 44 tiles at 20 m, 973,284 in 15 tiles at 10 m. Every score is on tracks the tile model did not see and, for the shared model, tiles it did not see.
Each cell: middle error / 90 % of errors under (m) / share over 1 m too deep (%).

**All points, 20 m, drawn tiles:**

| Depth | Ours today | TCarta alone, recalibrated | Average | TCarta as input, deep | Both as inputs, deep | **As built** |
|---|---|---|---|---|---|---|
| 0-1 m | .18 / .60 / 3.15 | .52 / 1.35 / 17.26 | .26 / .68 / 5.01 | .18 / .60 / 3.13 | **.18 / .60 / 3.13** | **.18 / .60 / 3.13** |
| 1-2 | .14 / .52 / 1.54 | .33 / 1.00 / 9.96 | .14 / .48 / 1.76 | .14 / .51 / 1.31 | **.14 / .51 / 1.31** | **.14 / .51 / 1.32** |
| 2-3 | .20 / .69 / 1.42 | .34 / 1.06 / 8.90 | .19 / .60 / .96 | .20 / .67 / .68 | **.18 / .67 / .64** | **.18 / .67 / .66** |
| 3-5 | .20 / .64 / 1.58 | .44 / 1.18 / 11.62 | .19 / .59 / 1.50 | .23 / .69 / 1.25 | **.16 / .53 / .99** | **.16 / .53 / 1.02** |
| 5-8 | .30 / .90 / 1.69 | .34 / .97 / 3.78 | .25 / .77 / 1.38 | .25 / .80 / 1.25 | **.17 / .57 / .71** | **.17 / .57 / .82** |
| 8-12 | .37 / 1.15 / 2.18 | .38 / 1.04 / 4.97 | .28 / .82 / 1.73 | .30 / .87 / 1.54 | **.21 / .71 / .72** | **.21 / .71 / .87** |
| **0-5** | .19 / .63 / 1.57 | .40 / 1.13 / 10.76 | .18 / .57 / 1.50 | .20 / .66 / 1.17 | **.16 / .56 / 1.02** | **.16 / .56 / 1.05** |
| 2022 on, 0-5 | .20 / .73 / 1.40 | .39 / 1.13 / 9.45 | .18 / .64 / 1.44 | .21 / .74 / 1.01 | **.17 / .67 / .84** | **.17 / .67 / .85** |
| 2022 on, 1-10 | .28 / .92 / 1.45 | .37 / 1.08 / 5.97 | .24 / .79 / 1.30 | .26 / .85 / 1.03 | **.19 / .67 / .63** | **.19 / .67 / .67** |
| 2022 on, over 2 km from older laser, 1-10 | .29 / .93 / 1.20 | .38 / 1.10 / 5.15 | .27 / .83 / 1.41 | .30 / .86 / 1.04 | **.21 / .69 / .67** | **.21 / .69 / .68** |

At 10 m (Andros, Bimini, Berry Islands, Grand Bahama, Abaco) the same: as built 0-5 m .17 / .59 / .96 against .20 / .65 / 1.54.

**Against the rules of section 2:**

| Candidate | Rule 1 (tiles) | Rule 2 (no band worse) | Rule 3 (gain at 0-5 m) | |
|---|---|---|---|---|
| TCarta alone | - | 32 misses | worse | fails |
| Average | - | fails at 0-1 m: over 1 m too deep 5.0 % against 3.2 % | 90 % -9 % | fails |
| TCarta as input | ok | fails at 0-1 and 3-5 m | -15 % over 1 m | fails |
| TCarta as input, deep | ok | fails at 3-5 m: middle error +0.029 m, 90 % +0.044 m; the near-miss limit is 0.02 | -26 % over 1 m | fails |
| Both as inputs | ok | fails at 0-1 and 1-2 m | 90 % -17 % | fails |
| **Both as inputs, deep** | ok | **no miss, at 20 m or 10 m** | **90 % -11 %, over 1 m too deep -35 %** (as built -33 %) | **passes** |

**"Both, deep" is the winner**: our model with TCarta and Thomas as two more inputs from 4 m of water, today's depth unchanged up to 2 m (below mean sea level,
about 5 ft at low water), a straight blend between. Outside Thomas's area it uses TCarta alone; outside both, today's model.

**Two changes after the scores were seen**, both fall back to today's model, both in the column "as built":
1. *No outside depth on steep ground.* The first build made the narrow, deep Exuma cuts and the east end of South Bight several feet too shallow: a 100 m cell
   cannot see a cut. The laser says the same: where TCarta changes by more than about 5 m within 300 m the outside grids give no gain (90 % error 1.96 against
   1.84 m today). So where it changes by more than 3 m, today's model counts alone (up to the 3 x 3 smoothing at the border, 210 km2). That is 2.3 % of the water. The scores hardly move; the wrongly
   shallow cells in the Exuma box fell from 966 to 233, at South Bight from 527 to 108.
2. *Tile 18RUP (north Eleuthera, Glass Window) keeps today's model.* It missed rule 4: against the boat soundings at 6-12 m the spread rose from 0.87 to 1.16 m, mostly
   readings too shallow (over 1 m too deep fell from 15.5 to 6.5 %). The slope limit alone does not cure it. Section 2 lets a tile that loses its verdict keep today's
   model; I applied the same to the boat check. The price: on the laser the tile would have gained (90 % error 2.04 to 1.11 m).

17RPL (north-west Little Bahama Bank, blank today) scores "near" with TCarta on its few old laser dates. On 29 later dates that no fit has used
it still fails (90 % of errors under 2.2 m, limit 1.8). **It stays blank.**

**How much of this is TCarta? Little on the Great Bahama Bank, some elsewhere.**

| Drawn tiles, all points | Laser points | Ours today | New layer |
|---|---|---|---|
| Thomas and TCarta there, 0-5 m | 474,776 | .17 / .56 / .97 | .14 / .46 / .58 |
| same, 1-10 m | 1,444,111 | .25 / .80 / 1.49 | .16 / .53 / .54 |
| Only TCarta there, 0-5 m | 209,110 | .23 / .74 / 2.76 | .22 / .69 / 1.77 |
| same, 1-10 m | 301,428 | .29 / 1.03 / 3.23 | .26 / .86 / 1.98 |

Drawing tracks at random 300 times: where both exist the gain is certain in all three figures. Where only TCarta exists (Little Bahama Bank, the south-east) the
90 % error falls for certain (0.03-0.10 m at 0-5 m, 0.09-0.27 m at 1-10 m); the middle error barely moves. 

On Thomas's area, all points at 1-10 m: Thomas as the only extra input gives .16 / .52 / .54, both give .16 / .53 / .54. **There TCarta adds nothing measurable** (95 % range of the
difference: middle -0.003 to +0.002 m). Its place in the layer is the 17,200 km2 that Thomas does not cover.

## 5. The new layer on the map

Built over the whole area at 20 m, and at 10 m on the tiles that have it today, in `data/work/bahamas/tcarta-1083/both/`. Rebuilding is resumable tile by tile.

- **Source per cell** (water in our mask, 112,007 km2 with a depth): both sets 80,859 km2, TCarta alone 17,212, today's model alone 13,369 (under 5 ft, steep ground, north Eleuthera, or no outside value).
- **New water drawn:** tile 17RPJ, Bimini to Great Isaac and the bank to the east. It failed the display check before (known to the router only) and now passes it
  (90 % of errors under 0.60 m, was 1.50; true shoals shown deep 0.4 %, was 2.1, limit 2) and its routing gate. It rests on four laser tracks, 70,000 points. In all 2,241 km2 more has a depth; 4,230 km2 where TCarta
  alone has one stay blank, mostly 17RPL and the tiles that fail.
- **Changed by over 0.5 m**, by today's depth (km2, tile overlaps counted twice):

| Today's depth | Water | Deeper | Shallower |
|---|---|---|---|
| 0-2 m | 11,312 | 1 | 0 |
| 2-3 m | 8,442 | 218 | 7 |
| 3-5 m | 22,956 | 2,542 | 528 |
| 5-8 m | 47,056 | 5,800 | 2,132 |
| 8-15 m | 65,619 | 8,001 | 3,154 |

- **Who is right where the two differ by over 1 m?** On held-out laser: where the new depth is deeper (66,439 points), today's reads 1.47 m too shallow and
  the new one 0.11 m; the new one is nearer in 94 %. Where it is shallower (36,351 points), today's reads 0.80 m too deep and the new one 0.53 m too shallow;
  it is nearer in 58 %.
- **Seams are smaller.** Where two tiles overlap they now differ by 0.16 m (middle), against 0.32 m today. Along TCarta's own tile edges the extra step
  is 0.02 m, today 0.03 m.
- **NOAA chart at Cay Sal: the new layer reads deeper than today's**, by 0.24 m at 6-10 m and 0.57 m at 10-14 m; over 1 m deeper than the chart in 17 and 26 % of
  soundings, today 10 and 14 %. Where the laser crosses that chart it too reads 0.5 and 0.7 m deeper than the chart, and the new layer agrees with the laser
  (-0.14 and -0.09 m; today's -0.47 and -0.57 m). So the chart is shallow there, as old charts are. Charted figures stay on the map as printed.
- **Boat soundings:** no worse than the recorded baseline at Andros and Glass Window, at 20 m and 10 m.

**Expected error per cell** (`confidence/`, `confidence10/`): the error that 9 of 10 held-out laser depths of the same tile, source and depth stay under. Typical cell:
0.7 m under 1 m, 0.6 m from 1 to 8 m, 0.7 m at 8-12 m. A tenth of the cells at 0-1 m have 1.3 m or more, at 8-12 m 1.6 m or more. It says nothing about narrow
things the laser never crossed. Nothing in the pack reads it yet.

Pictures (`/data/runner/reports/gisnav-tcarta/`): South Bight, Bimini, Chub Cay, the Exuma cuts, Great Isaac (nothing drawn today), and the map of disagreement.

## 6. Routes

The routing raster was rebuilt from the new layer with all its usual steps, and the cases of #1082 were run before and after with the same connectors, so a difference
comes from the depths alone. The router reads the estimate less 1 ft (0050); every routed tile passes the routing gate of 0032 with the new 10th-percentile depth.

| | Cases | Found before | Found now | |
|---|---|---|---|---|
| Your cases, 3-5 ft | 37 | 37 | 37 | red in all 70.9 km before, 70.5 now; most added to one case 0.008 km; thin water 38.5 to 35.5 km |
| Published and tracked lines, 4 and 6 ft | 72 | 69 | 71 | two that hit the router's size or time limit before now finish; that is not new water |
| Bank crossings, 3-6 ft | 24 | 17 | 17 | |

Every owner route shifts by some metres. Those that change by over 0.5 km in length or 2 km in place:

| Route | Before | Now | Why |
|---|---|---|---|
| Andros Town to Nicholls, 5 ft | 55.4 km, 0.49 red | 58.4 km, 0.46 red | goes round water now read shallower |
| Bimini (Sapona) to Morgan's Bluff, 4 ft | 143.3 km | 144.9 km | same, up to 2.9 km apart |
| Bimini (Sapona) to Chub Cay, 4 ft | 143.6 km | 143.2 km | up to 2.2 km apart |
| Bimini to Andros Town, 4 ft | 213.1 km | 211.6 km | straighter |
| Cat Cay to Bimini east, 5 ft | 55.4 km, 2.1 thin | 56.5 km, 0.9 thin | up to 4.4 km apart, less thin water |
| East Andros inside the reef (line), 5 ft | 20.4 km, 0.23 red | 21.3 km, no red | more over hard bottom, see below |
| Calabash Cay, 5 ft | 10.6 km, 1.11 red | 8.8 km, 1.10 red | shorter |

At 6 ft four lines change more: Andros Town to Nicholls (3.3 km shorter), Bimini to Chub over the bank (1.3 km more red, 2.7 km shorter), Calabash Cay (12.7 km instead of 2.4 km all red), Chub to Great
Harbour (9 km shorter, 1.9 km less red).

**One rule-6 miss, found and cured.** At first Bimini was also built at 10 m, which it never had. That raster closed one pinch south-east of Bimini by 0.3 ft (5.84
against 6.17 ft; a 5 ft boat needs 6), and Cat Cay to Bimini east got 2.4 km of red. The tile is now used at 20 m only.

**From "too shallow" to "deep enough".** At 3 and 4 ft: none. At 5 ft 71 km2, at 6 ft 209 km2 (33 and 109 km2 go the other way), mostly flips of a few inches at the limit.
On TCarta's word alone: 483 patches, 4.5 km2, at 5 ft and 1,214 patches, 17.8 km2, at 6 ft, all listed in `places-opened-on-tcarta-alone.csv` in the report folder.
Of 173 listed patches with laser on them the boat floats at 164, but only 142 also have the 1 ft margin. At 5 ft nearly all rises are under 6 inches; at 6 ft a fifth are
more, 5 % over 1 ft (largest worry: 23.104 N 73.779 W, 6.5 to 8.7 ft, no laser).

**The laser contradicts nine opened places** (five points or more, 0.4 km2 in all, both sources; `places-opened-that-the-laser-calls-too-shallow.csv`). The largest, 24.469 N 78.429 W
on the bank west of Andros (0.25 km2), read 5.9 ft and was closed to a 5 ft boat; it now reads 6.0 ft and is open, and the laser there says 3 ft. The map is wrong
there today too, but the half inch opens it. **These nine should be closed by hand before the layer ships.**

**Hard bottom.** Owner routes over coral or rock near the needed depth rise from 12.4 to 14.6 km in all. The East Andros line at 5 ft loses its red but runs 1.75 km over hard bottom, was 0.43.

## 7. The fresh checks

An agent that had not seen this note recomputed the key figures with its own code, another kind of model (extra trees, and a plain regression), its own reading
of the grids and its own way of holding data out (5 km blocks; whole tracks and dates; training before 2022, testing after and over 2 km away).

- **Confirmed:** raw errors of both grids; the gain of "both" at every depth from 2 m (1-10 m, blocks: .21 / .74 / 3.1 today's kind, .16 / .53 / 1.2 "both, deep");
  it holds on later points far from older laser, so it is not the grids remembering our tracks.
- **Its main correction, taken over:** most of the gain is Thomas. In tiles without Thomas its gain from TCarta was small and not certain (middle error
  .25 to .24 m) and it got worse at 8-12 m. On our own model the 90 % error there does fall for certain (section 4), the middle error does not.
- **Also noted:** the "deep" ramp is a safety choice, not a gain in accuracy: under 2 m "both" would be slightly better in the middle and worse in the tail.
- **A second agent** checked the finished rasters and this note. Confirmed cell by cell: no place under 1.5 m got deeper, none turns deep enough for a 3 or 4 ft
  boat, 18RUP is untouched, the areas of section 5 and the routes of section 6. Its corrections are taken over in sections 1, 6 and 8.
- 12 % of laser points appear twice, where tiles overlap. Our shared models leave out whole tile areas, so this does not leak into the scores.

## 8. What stays weak

- **All three depth sets come from the same laser and similar pictures.** The only depths nobody was fitted to are the boat soundings (two places) and old charts.
- **Under 2 m nothing got better.** That is by choice: no candidate improved it safely.
- **Steep edges and narrow cuts** are as good or bad as today; a few spots beside them (2.3 km2 in the Exuma box) still come out over 1 m shallower.
- **The little water neither grid covers** keeps today's error: over 1 m too deep in 4.6 % at 1-10 m (24,000 points).
- **Two of TCarta's own seams do show**, on Little Bahama Bank north-west of Abaco in water 5-6 m deep: at 77.878 W from 27.00 to 27.06 N a step of 0.44 m (today 0.07), and
  along 27.00 N from 78.03 to 77.89 W one of 0.14-0.21 m. Too deep to matter to a boat, but not "no seams". My own check was along 14 whole lines and missed them; the
  second fresh check found them. The steep-ground rule also leaves blocky 100 m edges, clearest near 26.99 N 77.60 W (mean step 0.39 m, today 0.27).
- **By tile**, three get slightly worse at 90 % of errors on 2022-on laser: 18QWM (1.17 to 1.29 m), 18QVM (0.61 to 0.69) and 18QWL (0.69 to 0.73), all in the south-east.
- The rules' "tiles" test follows 0032: a tile is judged on its own model. In the shipped form, limited by the shared model, four tiles drawn today (17QNG,
  18QTK, 18QTM, 17RRH) already miss a limit because they read too shallow. That is so today and is not changed by this work.
- The rules did not foresee two things: what to do when the boat check fails, and that TCarta as sole input would fail. The first is told in section 4. For the
  second, the TCarta-only layer was built anyway, as promised in section 2 (`tcarta-1083/tc/`), but it cannot be recommended.

## 9. Letter to TCarta (draft, not sent)

> To: sales@tcarta.com
> Subject: Permission to use your free Bahamas depth layer in a small, free boating app
>
> Hello,
>
> I make a small, free, offline chart app for my own cruising and a few friends. It is not sold and carries no advertising.
> For the Bahamas it draws depths I estimate from Sentinel-2 pictures and NASA laser soundings.
>
> You share a "100m Satellite Derived Bathymetry - Bahamas" layer package on ArcGIS Online. I have used it to check my
> depths, and as one of the inputs of my own depth model. The result is my own blended layer. Your grid is not in the app, not offered as a
> layer and cannot be downloaded from it.
>
> May I distribute that blended layer, free of charge, with this credit: "Depth model input: TCarta Marine LLC, Satellite Derived
> Bathymetry, Bahamas"? If you prefer other wording, or would rather I did not use it, tell me and I will change it or take it out.
>
> Thank you for making the data public.
>
> [name]
> [email address]
> [link to the app]

## 10. Where things are

- Layer, routing raster, models, tools: `data/work/bahamas/tcarta-1083/` (README.md there; `SOURCES.json` has every file with source, date and checksum).
- Code: `src/gisnav/sdb/extra.py`, `grid.py`; tests `tests/test_sdb_extra.py`. **Off by default**; the switches are in decision 0059, item 8.
- The whole-area build used a faster evaluator of the same trees (`tools/fastpred2.py`): bit for bit equal to the library on 5.7 million predictions. With the library alone allow half a day.
- Sources: TCarta, see `docs/sources/tcarta-bahamas-sdb.md`; Thomas, `docs/sources/thomas-gbb-sdb.md`. This task downloaded nothing.
