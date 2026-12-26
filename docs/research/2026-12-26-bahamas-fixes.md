# Bahamas: fixes after the whole-batch check

Date: 2026-12-26. Task #1120. Built and tested only: no pack, no release. Before this: 2026-12-25-bahamas-batch-second-opinion.md (#1085). Work folder: `data/work/bahamas/fixes-1120`.

## 1. The owner's page

**All doubtful places but the 13 west of Andros are closed, and the depths west of Cay Sal Bank are nearer to the laser. The one open question, the laser pass west of Andros, you have since answered: it is dropped there (#1140).** Nothing is packed or released.

### Your question: drop the laser pass of 23 December 2018 west of Andros?
**Recommended: yes, drop it there.** My first test, fixed beforehand, did not quite show it faulty, so by your rule I left it in. The way I had written that test counted places the pass does not question.
A second test on pictures not used before is clear: at all 308 places where the pass calls our map too shallow, the pictures say 2.6 m of water, the pass 1.5 m, our map 2.3 m.
- *Yes:* the 13 places stay open, as they are in the new files. No rebuild before the release. The pass also has a small part in our model of that tile, which makes it too shallow, not too deep; it comes out at the next build. Places 1 and 8 can be looked at again then.
- *No:* the 13 places are closed, 0.46 km2, and the files are built once more, about two hours.

### What came of your five answers
| Your answer | Result |
|---|---|
| **A. The pass west of Andros** | See above: probably faulty, not proven by the first rule. Nothing reopened. |
| **B. Close the 42 places** | Closed. The extra laser dates I fetched showed 381 more small places nearby, closed too. In the Bimini lagoon our map was wrong in more spots than the one found: also closed. In all 616 closings, about 0.9 km2. |
| **C. Fit to the NOAA soundings west of Cay Sal** | Works on the open bank, not on the reefs. The fit now has 254,520 laser readings, 43,801 before, and 6,511 NOAA soundings. The strip of 1 km along the edge and round the charted shoals is blank. |
| **D. Cay Sal Bank east** | Not tried: your condition was that the west side works on at least one reef. |
| **E. Orange Cay** | Failed again, stays blank. The shoal at Orange Cay itself is right now, but 8 of 33 charted rocks and shoals nearby have nothing on our map. |

### Before and after
| | Before | Now |
|---|---|---|
| Places of 400 m2 or more that open to a 3 to 6 ft boat where the laser says too shallow, without the 13 west of Andros | 132 at 5 ft, 63 at 4 ft, counted with the new laser dates | **none, of any size** |
| West of Cay Sal, laser of 4-12 m: our map is too shallow by | 0.29 m | **0.10 m** |
| the same, 9 of 10 depths are within | 1.00 m | **0.87 m** |
| the same, over 1 m too deep | 0.9 % | 2.0 %, mostly in 10-12 m of water |
| Charted shoals there that our map shows as deep water | 35 | **none drawn** |
| Water west of Cay Sal with our depths | 2,720 km2 | 2,490 km2 |
| Your 37 routes at 3, 4 and 5 ft: found, red, length (released pack: 37, 70.9 km, 2,160 km) | 37, 70.5 km, 2,165 km | 37, 70.5 km, 2,165 km |

### Why not closer to the NOAA shoals
- **The reef edge is narrower than our 20 m pixels**, and the lidar chart gives only the top of each head. With the whole rim held back from the fit, 18 to 25 of 46 charted shoals still showed as deep water.
- **More data:** I used every free laser date of the six tracks. The lidar survey itself is not public. Two owners could have it or something as good: NGA, and the Living Oceans Foundation (its 2011 expedition counted 1.9 million soundings in the Bahamas). Both give data on request only (section 11).

### Pictures
In `/data/runner/reports/gisnav-fixes-1226/`: `1-west-of-cay-sal-before-after`, `2-charted-shoals-before-after`, `3-pass-west-of-andros`, `4-bimini-lagoon`.

### What remains unsure
- **The laser sees only its tracks.** Most newly open patches have no laser reading near them. They are not checked, and the closings do not change that.
- With stricter settings the independent check still finds a few near misses: single dates that read 1 to 13 cm short, and one spot at 24.82 N 78.47 W that rests on the same doubtful pass.

**IMPROVEMENT: YES** (2026-12-26, #1140). You answered "Yes on west Andros". The pass is out of the open-places check there by a named list (`rules.sdb.check_dropped_passes`), and the whole check was run again on the same files: no patch opens over shallow laser at 3, 4, 5 or 6 ft, of any size; all other figures as in section 9.
The TCarta wording is settled (item 62) and in the code; before the pack is built, `sdb/manifest-part.json` is written again with it.

## 2. Rules written down before any picture, new laser date or score was opened

Known when this was written: the notes of the earlier steps, the positions of the charted soundings, the number of samples of each pass, and the first look at the survey notes of the chart (section 5.1).

### 2.1 The pass west of Andros (track 1315 of 2018-12-23)
**The stretch in question:** 24.37 to 24.48 N, tile 17RQH. North of it the pass and the other dates come together.
**Pictures, as in the laser note 12.1:** the 24 clearest Sentinel-2 scenes of the 24 months before and the 24 clearest of the 24 months after; same clear-water test, same 3 x 3 pixel median. Places: every 20 m sample of
the pass in the stretch. Two models read each scene: the tile's own, trained again without this pass, and that of the next tile east, 17RRH. Both must give the same verdict.
The pass and the other dates are only about 1 m apart here, not 4 m, so two numbers of 12.1 are scaled down:
- *A place sides with the pass* when its middle picture depth is nearer to the pass than to the other depth, that is above the middle between the two. The other depth is the reading of 2019-03-24 within 100 m, else our map.
- *Bottom changed:* at more than 10 % of the places the middle depth after is over 0.5 m shoaler than before.
- *Cannot tell:* under 3 clear scenes on a side at more than half the places; or the scenes do not know shoal from deep: samples of other dates of 1.0-1.7 m in the tile must read under 2.1 m, and samples of 2.3-3.5 m over 2.1 m, at 80 % of the places each, before and after.
- *Faulty:* nothing changed, the scenes can tell, and at most 10 % of the places side with the pass, before and after. The scenes nearest to the day itself are looked at too and described; they do not decide.

**If faulty:** the pass is left out of this stretch only: as laser that closes places, in the score, and in the fit of 17RQH, provided the tile still passes the limits of 0032. The 13 places stay open.
Places 1 and 8 and the other places that were closed on this pass alone open again only where (a) no other date with five readings within 60 m reads under the boat, and (b) the pictures' middle depth over the place, before and after, by both models, is at least the
depth of the boat. **If not faulty:** the pass stays, nothing reopens, owner item.

### 2.2 The place off Bimini (25.752 N 79.276 W)
Pass 1376 of 2018-12-27, tile 17RPJ. The check of 12.1 with its own numbers (4 m apart): places are the samples of the pass within 3 km that read under 3 m where our map is over 5 m. Models: 17RPJ trained again without the pass, and 17RQJ. Known shoals: samples of other dates under
2 m in 17RPJ, or in 17RQJ if there are under 20. Pictures contradict the pass: the place stays open. Anything else: closed.

### 2.3 The 41 patches and the like at 3, 4 and 6 ft
All patches of `secondop-1085/out/openscan.csv` but the 13 places and the Bimini place, at every size. For each track named there, every date we do not hold is fetched in a box of 1 km round the patch.
A patch that opens to a boat of D feet stays open only if
- at least three dates other than the one or ones that question it have five or more readings within 60 m of it,
- the middle of all dates (one value a date, the questioned ones included) is at least D + 0.5 ft, and
- at least three of four of all these dates read D or more.

Readings as in the scan: bins of five photons or more, depth under the tile's own mean sea level less 0.42 m. Rough dates (over 0.3617 m) do not count for or against. All else is closed, to the depth that three of four readings within 60 m reach (the rule of
#1111). Where a new date questions other water that is newly open, the same rule and the same closing apply.

### 2.4 West of Cay Sal Bank (17QNG)
**Soundings.** Only those inside a lidar survey polygon of the chart's own quality layer. Datum and class are read from the chart file. A sounding becomes a depth under mean sea level by adding a shift: for soundings of 6 m and more the middle of laser minus
chart within 40 m (dates of the fit only); for soundings of 3 m and less the tile's own step from low water to mean level (0.42 m), so that a shoal is not moved deeper by the average; between, a straight blend.

**Laser.** Tracks 50, 225, 553, 667, 995 and 1170: all dates not held, over the bank in this tile. Of each track's sorted list of free dates the 3rd, 7th, 11th and so on are the test and never enter a fit. Rough dates by 0058. Every reading under 3 m that another date
within 100 m puts over 5 m, or where the present tile model reads over 5 m, is questioned, single ones too. Pictures recognise no reef on this bank (laser note 13.4), so two witnesses are left: photons (bottom at 1.5 or more, none at 1.2 or less) and other dates within 100 m (agree
within 1 m, contradict when over 2 m deeper). *True:* a bottom, or more dates agree than contradict. *Out:* no bottom, or refuted by the dates, and not confirmed. *Open:* the rest: not in the fit, but true in the test. A date is *milky* where at 20 or more readings with two or more other dates near it
reads over 0.5 m shallower than their middle; that stretch of the date (joined over 2 km) is left out of fit and test and listed.

**Stretches** (from the positions of the charted shoals alone; a shoal is a lidar sounding under 3 m):

| | Stretch | Box | Charted shoals |
|---|---|---|---|
| R1 | rim along the Double Headed Shot Cays | 80.50-80.22 W, 23.88-24.05 N | 46 |
| R2 | reef at 23.69 N | 80.41-80.30 W, 23.66-23.72 N | 41 |
| R3 | rim east of it, 80.22-79.99 W, north of 23.95 N | | 4 |
| R4 | the shoal at 23.773 N 80.458 W | | 1 |
| R5 | all the rest of the rim in the tile | | 0 |

**The test.** For each stretch the model is trained without any sounding and any laser inside the stretch and 1 km round it, and then draws the stretch. R1 is 24 km long and is held out in pieces of about 6 km, each with 1 km round it; one verdict for the stretch, each piece reported. True shoals are the lidar soundings under
3 m and the true laser readings under 3 m (thinned to one per 100 m cell). The depth shown is that of the finished form: the shallower of tile and shared model, after the despeckling of the grid step, at the sounding's own cell. A stretch passes when
- at most 2 % of its true shoals show over 5 m, for the soundings alone and for both together,
- it has at least 30 true shoals from at least two places 500 m apart.

**The whole tile** must also pass the limits of 0032 on held-out tracks and on the test dates. And **the open bank must not get too shallow**: on the test dates, laser 4-12 m, the middle of map minus laser is at least -0.30 m and not over 0.10 m shallower than today's layer; the 9-of-10
error is not over 0.05 m worse than today's.

**What may be tuned, and on what.** The form of the model (which inputs, what weight a sounding gets) may be chosen on charted depths of 3 to 6 m and on laser of the fit dates only, with the same blocks. The shoals under 3 m are in the training of the other blocks, but no score of them is looked at before the choice is
made. They are scored once.

**What follows.** A stretch that fails, or has too few shoals, is blank within 1 km of its charted shoals and within 1 km of the bank's edge (the 18 m line the layer is cut by). If the open-bank test fails, the soundings stay out and only the blanking is done. The final map may use all soundings after the scoring.
**C "works"** when at least one stretch with charted shoals passes.

### 2.5 Cay Sal Bank east (17QPG), only if 2.4 works
The same fit and test, lidar soundings only, with the dates of #1113 (fit and test split as they are). Stretches: north corner (north of 23.98 N, 5 charted shoals), north-east rim (23.60-23.98 N, 14), south-east corner with the reef at 23.57 N (south of 23.60 N, 7). The part at the edge of the Great Bahama Bank (east of 79.35 W) has no lidar soundings
and stays blank. No routing unless the tile meets the gate of 0032.

### 2.6 Orange Cay (17RPH)
Dates and rules of the laser note 13.1, with the corrections of 13.6:
- Every questioned reading is checked, whatever the size of the group.
- Set aside for the test: date 606 of 2021-11-01, the one furthest in time from the held date (2024-10-26) among those with at least 30 readings on the shoal.
- The limits of 13.1 are unchanged (2 %, at least 30 true shoals from at least 2 places, on the held-out tracks and on the test dates each; the limits of 0032).
- **The chart:** of the 33 charted shoals or rocks of #1084 at most one may have nothing under 5 m within 520 m (5 %, the line by which #1084 calls an area contradicted). Today 8.
- One failure is enough: the tile stays blank.

### 2.7 The new layer
A tile changes only by the steps above. After the build: `openscan` on the finished routing file finds no patch of 400 m2 or more, but for the places cleared by 2.1 to 2.3, listed one by one. The whole-batch check is that of the second-opinion note, section 5, unchanged.

## 3. The pass west of Andros
**By the letter of rule 2.1: not shown faulty.** I took every sample of the pass as a place. Along 24.46-24.48 N, 88 of the 429 are places where the pass reads deeper than our map, so it does not call the map too shallow there and has nothing to be right or wrong about. They decide the outcome: with "nearer to the pass"
the neighbour's model has 19-20 % siding with the pass (limit 10 %), with "above the middle" the tile's own model has 14-16 %. Only when both must hold, as the sentence says, is it 0.2 and 0 %.

**A second look, fixed on 2026-12-26 after that result and before the scenes were fetched:** places as in 12.1 are only those the pass questions: it reads over 0.5 m shallower than the other depth (308 of 429). Scenes: the next 24 clearest on each side, none of which was used in the first look. All limits as
in 2.1. This cannot undo the first result. It is evidence for the owner, whose word it then needs.

**Result of the second look: faulty, without exception.** None of the 308 places sides with the pass: 0 of 308 by both models, before and after. Known shoals and known deeper water were recognised at 92-100 % of their places in the first look.

| Middle depth under mean sea level at the places | Pass | Other date or our map | Pictures before | after |
|---|---|---|---|---|
| Tile's own model | 1.5 m | 2.3 m | 2.6 m | 2.6 m |
| Model of the next tile | | | 2.8 m | 2.8 m |

**The day itself:** no scene. The nearest ones read, with the tile's own model, 2.6 m on 2018-12-14, 3.3 m on 12-19, 2.5 m on 12-29 and 3.2 m on 2019-01-03. None reads 1.5 m.

**What I did with it.** The rule fixed first did not give the word "faulty", so I did not use it: the pass stays in the layer, nothing reopens, and it goes back to you with my advice to drop it. The 13 places stay open meanwhile, as ordered. The layer needs no rebuild for a yes.

**The two places with no second date.** What there is instead:

| | Pass | Our map | Pictures before / after, both models | Thomas set | Photons |
|---|---|---|---|---|---|
| 24.4651 N 78.4223 W | 1.4 m | 2.3 m | 2.5-2.8 / 2.7-2.8 m | 2.6 m | no bottom |
| 24.4647 N 78.4214 W | 1.4 m | 2.3 m | 2.6-2.8 / 2.7-2.9 m | 2.6 m | no bottom |

All under mean sea level; 2.3 m is 6.2 ft at low water. The second place has one single reading of 2019-03-24 within 120 m: 2.65 m. The 100 m set reads 1.5 m at both, but it reads 0.8-1.6 m too shallow against every laser date in this water, so it does not speak for the pass.

**Places 1 and 8** stay closed (rule: "if not faulty, nothing reopens"). For your answer: at place 8 the pictures read 2.4-2.8 m, 6.4-7.7 ft at low water, enough for a 5 ft boat by the rule. At place 1 the middle of the patch lies
700 m from the pass and was not read. If you drop the pass, both need the second half of the rule run, about an hour.

## 4. The place off Bimini, and the patches
### 4.1 Bimini: closed, and the laser pass is right
No reading qualifies as questioned: along pass 1376 of 2018-12-27 the tile's own depth agrees with it within 0.1-0.35 m. The patch is the shallow lagoon behind North Bimini (25.746-25.756 N, 79.271-79.281 W, 0.19 km2). The released pack holds about 1 ft there.
**The fault was ours.** The new estimate for tile 17RPJ reads up to 5.4 m in that lagoon, and the step that fills wide chart bands took it. It is now held at 0.34 m.

### 4.2 The patches: all closed, and the new laser dates found more
I scanned the finished routing file again: the same 41, 10 and 62 patches of 400 m2 or more at 5, 4 and 6 ft as #1085 found. For every track over them I fetched all dates not held: 1,004 passes, 315 with readings, 8 of 220 dates too rough.
- **First round:** 163 closed, 0.37 km2 (Bimini 0.19). For 158 of 185 no other date has five readings over them, so nothing could clear them. One patch passed the rule and stays open: 24.312 N 76.55 W, 5 ft, 303 m2; six other dates, their middle 6.0 ft.
- **Second round:** the fetched dates cross more water than the patches, and there they question other places that are newly open: 409 patches at 3 to 6 ft, counted at every size. None met the rule. 381 more closings, 0.30 km2, most of them on Little Bahama Bank round 26.6-26.9 N 78.6-78.9 W.
  Our map reads 1.1 ft too deep there in the middle, 3.6 ft at worst. 232 of the 409 rest on one date or less, the others on two to seven.
- **Third round:** nothing new.
- The closings are entries in `curated/bahamas-depth-corrections.geojson`. The 13 places west of Andros are not among them.
- **What this says about the rest:** water with no laser track near it has never been asked. The closings remove what the laser can see, not every such place.

### 4.3 The same fault where no laser runs: Bimini to 25.2 N
**Found on the picture of the closed Bimini place, and by the independent check:** other spots in the same lagoon still opened, up to 18 ft deep in the file, where the released pack has 0.3 ft. No laser runs within 250 m of them, so my scan could not see them.
**Cause.** The chart gives only a wide band there ("0 to 18 ft"). By decision 0051 that counts as no figure, and our depth fills it. Tile 17RPJ is drawn for the first time in this batch, and beside land its estimate is wrong. All such water in the batch lies on this tile: 2.98 km2 that open to a 3 ft boat.
**Rule, written before its result was looked at** (I had seen the 100 m set at three of the spots): such water stays open only where the 100 m set reads at least what the routing file stores, less 1 m. All other of it is held at 0.34 m, as the first Bimini place. The laser scan runs again afterwards.
**Result.** The 100 m set confirms 2.78 km2, nearly all on the outer shores from Bimini to 25.2 N. **0.20 km2 is closed**, most of it lagoon and creeks behind Bimini, where our estimate read up to 34 ft. In the lagoon 52 cells stay open
near 25.758 N 79.270 W: both sets read 2.1 m there. Only 23 cells of all this water have a laser reading within 60 m, too few to check the rule itself.
I had first searched under one quality code of the chart only. Under the others lie 0.38 km2 more, near 26.03 N 79.01 W: the 100 m set reads 7-11 m there as we do, and nothing had to be closed.

## 5. West of Cay Sal Bank (17QNG)
### 5.1 Which form of the fit, chosen before any shoal under 3 m was scored
Looked at: 224 charted depths of 3-6 m, each drawn by a fit that saw nothing within 1 km of its block, and laser of the fit dates, each track drawn by a fit without it. 17 forms, some with seven windows.

| Form | Charted 3-6 m shown over 2 m too deep, all | On the rim at the Double Headed Shot Cays | Open bank, laser 4-12 m: middle | 9 of 10 within |
|---|---|---|---|---|
| As today, with the new laser dates | 21 % | 54 % | -0.45 m | 1.16 m |
| and with the soundings, each once | 21 % | 53 % | | |
| soundings under 6 m counted 50 times | 20 % | 51 % | | |
| and the colour of the 100 m and 300 m around | 16 % | 37 % | -0.47 m | 1.17 m |
| and, where the ground is uneven, the shallowest within 60 m | 8 % | 12 % | -0.50 m | 1.25 m |
| **and the shared model only in shallow water: the one tested** | **9 %** | **12 %** | **-0.08 m** | **1.12 m** |

- **Shared model.** "Take the shallower of tile and shared model" makes this bank 0.4-0.5 m too shallow already in today's layer, measured on the fit dates. My limit of -0.30 m cannot be met with it. Without it the reef at 23.69 N is lost (64 % of its 3-6 m depths too deep, against 7 %).
  So it now counts fully where it reads up to 6 m, and not at all from 8 m on. Rule 2.4 named the old form; what is scored is, as there, exactly what would be drawn. The limits are as they were.
- **Uneven** means that the drawn depths of the 7 x 7 cells differ by more than 3 m. A charted sounding is the shallowest spot of its surroundings, so the pixel under it alone reads too deep.
- **What is drawn differs from this in two points**, because of a fault I saw only on the built map (5.5).
- Heavier weights (100, 200 times) and a cautious fit find a little more on the rim but spoil the open bank (9 of 10 within 1.4-2.5 m).

### 5.2 The survey behind the charted depths
Four NOAA charts cover the tile. Their own quality layer says which survey each sounding comes from.

| Chart | Lidar soundings (under 3 m) | Others |
|---|---|---|
| US5PP2U4, 1:12,000, Double Headed Shot Cays and the reef at 23.69 N | 6,570 (81), "Lidar Survey, NGA Archive No. SF402442" | 738 of H08105, 1950s |
| US4PP2Z0, US4PQ1Q0, US4PQ1V0, 1:45,000 | 1,032 (37), "CSR4338", flown 2016-04-04 to 2017-02-27 | old surveys and ship tracks |

- **None of the older surveys has a depth under 3 m here.** Only the lidar soundings are used, 6,754 of them on this tile's pixels.
- **Quality class:** all lidar areas are B (CATZOC 3). **Datum:** lowest astronomical tide on the 1:12,000 chart but for two areas, mean low water on the 1:45,000 ones but for one. The two differ by a few centimetres here.
- The laser reads 0.905 m deeper than the chart at 6-14 m (961 pairs): the tide step of 0.36 m and about 0.5 m of the chart's habit of giving the shallowest spot.
- NGA's note in the chart: many coral heads are not shown.
- This changes 0032, which called these soundings a 1950s survey on another datum.

### 5.3 More data
**Laser.** All dates of the six tracks: 80 with samples for the fit, 20 for the test. 295,667 readings were added for the fit before the checks, 254,520 used in all where 43,801 were used before.
They hold real shoals at last, nearly all at the reef at 23.69 N 80.38 W. Hazy stretches were found on 40 of the 100 and left out; the worst are 995 on 2021-05-28 and 2023-11-23 and 50 on 2021-06-26.
**Single doubtful readings** were checked too: of 348 under 3 m, 337 are true, 8 false, 3 open.

**Is the raw lidar survey free anywhere?** Not found. Searched on 2026-12-26 with "Cay Sal Bank" and "Double Headed Shot Cays" together with lidar, bathymetry, SF402442 and CSR4338:
OpenTopography, the US elevation inventory, NOAA BlueTopo, NOAA's hydrographic and crowdsourced archives, GMRT, PANGAEA, Zenodo, figshare, DataCite, ArcGIS Online, the web. Not searched: NCEI ship tracklines (server error), the US Army's JALBTCX, USGS, NGA itself.
Leads that stayed closed are in section 11.

### 5.4 The test
Each stretch was drawn by a fit that had seen neither its soundings nor its laser, nor any within 1 km.

| Stretch | Charted shoals under 3 m shown over 5 m | Today's layer | With the laser shoals | Verdict |
|---|---|---|---|---|
| Rim at the Double Headed Shot Cays | **18 of 46** (39 %) | 28 of 46 | 18 of 48 | **fails** |
| Reef at 23.69 N | **1 of 41** (2.4 %) | 2 of 41 | 1 of 71 | **fails, narrowly** |
| Rim east of the cays | 0 of 4 | 4 of 4 | 0 of 4 | too few to test |
| Shoal at 23.773 N 80.458 W | 0 of 1 | 1 of 1 | 0 of 1 | too few to test |
| Rest of the rim | none charted | | | cannot be tested |

| The whole tile | Middle error | 9 of 10 within | Middle, open bank 4-12 m | 9 of 10 within there | Shoals over 5 m | |
|---|---|---|---|---|---|---|
| Held-out tracks | 0.38 m | 0.98 m | | | 0 of 70 | passes 0032 |
| Test dates, new | 0.31 m | 0.83 m | **+0.04 m** | **0.90 m** | 0 of 58 | passes |
| Test dates, today's layer | 0.41 m | 0.85 m | -0.26 m | 1.01 m | 0 of 58 | |

- **The reef at 23.69 N fails by one sounding.** With 41 shoals, 2 % means none. The one is charted at 2.8 m and shown at 5.12 m. The limit was fixed before, so it is blank. The chart shows these shoals.
- **The rim does not work.** The share of missed shoals falls from 61 to 39 %, but the limit is 2 %. The reef edge there is narrower than our 20 m pixels, and its colour is not that of the reefs the fit has seen.
- **A slip, corrected:** I first took 0.42 m for the tile's step from low water to mean level; it is 0.356 m. The whole test was run again with the right figure: 15 of 46, 2 of 41, 2 of 4, 0 of 1, and the same on the open bank. No verdict changes.

### 5.5 What was built, and one fault the test did not see
**Fault.** The tested form drew 16.6 km2 of water under 5 m on the open bank, where today's layer has 0.8 km2. The laser says none of it is that shallow. "The shallowest within 60 m" smears each shallow speck beside steep ground. Neither my limits nor the test caught it: they look at the middle and at 9 of 10 readings.
**Remedy, chosen on the fit dates only, before the test dates were read again.** That step served the reefs alone, and the reefs are blank. So it is out. Without it, laser of 4-8 m was shown over 1 m too deep in 20 % of the readings.
So the shared model now fades out between 8 and 10 m instead of 6 and 8 m; that share is 4 %, near today's 3 %.

**Scored again on everything, same limits. All verdicts stay:** rim 25 of 46, reef 2 of 41, east rim 2 of 4, single shoal 0 of 1, so all of it blank; held-out tracks 0.48 m in the middle and 0.96 m for 9 of 10; test dates 0.38 and 0.80 m, no shoal over 5 m. The open bank passes.

| Outside the blank strip, test dates | Middle error | Middle, map minus laser | 9 of 10 within | Over 1 m too deep | Under 5 m though deeper, readings | Water under 5 m |
|---|---|---|---|---|---|---|
| Laser 4-12 m, today's layer | 0.44 m | -0.29 m | 1.00 m | 0.9 % | 1 | 0.8 km2 |
| the form first tested | 0.30 m | +0.04 m | 0.85 m | 2.8 % | 178 | 16.6 km2 |
| **as built** | **0.36 m** | **-0.10 m** | **0.87 m** | **2.0 %** | **14** | **1.4 km2** |

- **The price:** today's layer erred to the shallow side, the new one hardly does. So more readings are over 1 m too deep, 2.0 % for 0.9 %; three quarters of them lie in water of 10-12 m, one reading in water under 6 m.
- **As built:** `gisnav.sdb.charted`, setting `charted_fit`, all soundings in the fit.
- **Blank: everything within 1 km of a charted shoal under 3 m and within 1 km of the bank's edge**, because no stretch passed. The tile drew 2,720 km2 before and draws 2,490 km2 now; 231 km2 are blank.
- The tile is still not used for routing: 70 shoal readings where the gate of 0032 asks for 300. The routing file did not change there, it holds the chart's depths.
- **Where it is weakest** (found by the independent check, on all laser): just inside the blank strip on the west and south side. In one patch at the west rim 72 % of 216 readings are over 1 m too deep, 44 % before. It is water of 7-12 m. I did not widen the strip after the fact.

## 6. Cay Sal Bank east (17QPG): not tried
You asked for it only if the west side works. The rule was: at least one stretch with charted shoals passes. None did. The tile stays blank.

## 7. Orange Cay (17RPH): fails again, stays blank
Fit without the set-aside date (606 of 2021-11-01) and without seven dates that hold a false or unsettled group; 145 groups checked, down to single readings. No date was fetched.

| | Shoals under 3 m shown over 5 m | Limit | |
|---|---|---|---|
| Held-out tracks | 7 of 127, 5.5 % | 2 % | fails |
| Test dates | 13 of 66, 20 % | 2 % | fails |
| Chart: shoals and rocks with nothing under 5 m within 520 m | 8 of 33 | 1 | fails |

- **The shoal at Orange Cay itself is right now:** 0 of 103 held-out readings and 0 of 50 on the set-aside date read over 5 m (laser 2.3 m, map 1.9 m). At 25.28 N 0 of 17.
- **The laser misses are probably no shoals.** All 7 are one group (24.917 N 78.992 W, 2021-05-03) with no bottom in the photons, kept because the pictures there changed. 12 of the 13 are leftovers of the milky day 2023-01-17. The rule counts them, so the tile fails.
- **The chart decides it anyway.** Eight charted shoals and rocks have nothing near them on our map, the same number as before. The new fit moved none of them. They lie at 24.46-24.50 N 79.20 W, 24.92-24.97 N 79.15 W and 25.23-25.25 N 79.15 W.
- The coral-head job has to cover this edge first, as you said.

## 8. The new layer
`data/work/bahamas/fixes-1120`, built from `newlayer-1111` by the steps above and nothing else.
- **Depth tiles:** 17QNG with the new fit and the blank strip; 616 closings on the others. No cell outside 17QNG became deeper (independent check).
- **Routing file:** 116 of 122,212 fine tiles changed, all inside the closings. Charted depths are as they were.
- **Drawn layers, deep contours, unverified rocks, depth warnings:** built again. The tint west of Cay Sal is gone, because that water is blank now. North Exuma stays, 729 km2.
- **Seams:** the 55 overlaps of neighbouring tiles differ by the same amounts as before (middle 0.13 m, 9 of 10 within 1.05 m, under 10 m deep). 17QNG overlaps no other drawn tile.
- **Connectors and channel network** traced again where a tile near them changed, the rest taken over with the new checksum.

## 9. The whole batch against the released pack
The rule is that of the second-opinion note, section 5, unchanged.

| Condition | Result | |
|---|---|---|
| Held-out laser: 9-of-10 error and share over 1 m too deep both lower at 1-10 m, neither worse at 0-5 m | .84 to .60 m and 1.83 to .94 %; .63 to .56 m and 1.57 to 1.05 % | met |
| Every owner case works at 3, 4 and 5 ft, red not up by more than 8 m | 37 of 37; red 70.88 to 70.49 km in all, no case up by more than 8 m | met |
| Boat soundings no worse than the baseline | "no worse" at Andros and Glass Window, run again | met |
| None of the nine places, and no newly found place, open where the laser says too shallow | none at 3, 4, 5 and 6 ft at any size; the 13 west of Andros stay open, the pass is dropped there by your answer (item 70, #1140) | met |
| TCarta and Thomas in the source list and the credits | sentence approved (item 62) and in the code (#1131); the layer's own list is written again before the pack | met |
| Tests pass | section 10 | met |

- **Held-out laser** is #1085's table with the 17QNG samples drawn by the new fit, each track by a fit without it. On this tile alone, 20,875 samples at 1-10 m, all over 5 m deep: middle 0.59 to 0.50 m, 9 of 10 within 1.10 to 0.96 m, over 1 m too deep 0.9 to 2.3 %.
- **The finished files at the same laser readings**, 1.84 million on satellite cells, released / #1111 / now: 0-5 m .20/.65/.82, .15/.55/.46, .15/.55/.46; 1-10 m .28/.95/.78, .18/.66/.44, .18/.66/.44 (middle / 9 of 10 within in m / over 1 m too deep in %).
- **Routes against #1111:** four owner cases shift a little (length by 0.02 to 0.08 km, no red). Guide and tracked lines 71 of 72 found, bank crossings 17 of 24, red the same as #1111 on every one. Owner cases run 14.6 km over coral or rock, 12.4 km in the released pack, as #1085 had it.

## 10. Independent check and tests
**An agent with its own code**, which had not seen this note, checked the files twice.
- **First round:** agreed on the patches, on "nothing became deeper", and on 17QNG. It **disagreed on Bimini**, as I had just seen on the picture; that led to section 4.3.
- **Second round, final files:** no patch of 400 m2 or more over shallow laser but west of Andros; no cell deeper; the lagoon closed but for 590 m2 at 25.759 N 79.270 W. Nothing is drawn in the blank strip.
- **How much hangs on the settings:** with 100 m instead of 60 m round a patch, 86 patches at 5 ft would count; with each date for itself instead of all together, 9. Most of the latter are 1 to 13 cm short of the boat's need. The worst at 6 ft: 24.820 N 78.468 W, again the pass of 2018-12-23, outside the stretch in question.
- **Look at these some day:** newly open water within 100 m of land and without laser, at 25.56-25.58 N 79.29 W, 26.03-26.04 N 79.00 W and 25.751 N 79.286 W. The 100 m set agrees with our depth there.

**Tests:** the fast suite on the final code, main data folder and packs: 1,090 passed, none failed. On a scratch pack with the new files: 1,060 passed, 6 failed, the same six as in #1085, because the scratch data folder lacks their files; they pass on the main one.
Slow tests of routes, reef, marine, depths, mask and the owner's South Bight lines with the new files: 51 passed. The slow terrain, inland, tide, imagery and end-to-end tests were not run; nothing of theirs changed.

## 11. Leads for the shoals west of Cay Sal that stayed closed to me
| Lead | What it may hold | Why not |
|---|---|---|
| Living Oceans Foundation, Bahamas expedition 2011 with Cay Sal Bank, https://www.livingoceansfoundation.org/?p=46834 | says 1.9 million depth soundings and habitat maps | the site has a bot check; the data is given on request |
| Starr 1970, scan at https://www.biodiversitylibrary.org/itempdf/125455 | a study of the bank, may have depth profiles | download refused |
| Stanford's scan of the old chart | the same charted shoals | download refused |
| NOAA cruise NF-14-01T, multibeam sonar | shelf edge near the bank | found, not looked into: ship sonar rarely covers 1-3 m |
| NGA, survey SF402442 itself | the raw lidar behind the 41 and 46 shoals | no public copy found; would need a request |

The first and the last would settle the rim. Both need a letter in your name, so I did not write.

## 12. Files
- Decision 0063. Corrections: 0032 (what the Cay Sal soundings are), 0061 (tint).
- Work folder `data/work/bahamas/fixes-1120`: `README.md`, `SOURCES.json` (1,191 laser files, 175 picture files, with checksums), `tools/`, `out/`, `log/`, `verify/` (independent check).
- Pictures: `/data/runner/reports/gisnav-fixes-1226/`.
- What was fetched: ICESat-2 ATL24 (NASA, open data, through OpenAltimetry) and Sentinel-2 (Copernicus, free and open), both already in the source list of the pack. Nothing else is in the layer that was not there before.
- New routing file: `packs/bahamas/routing/depth.pmtiles`, sha256 `19a2f4e6...799d`. Build steps: 2026-12-25-bahamas-batch-second-opinion.md, section 7, updated.
