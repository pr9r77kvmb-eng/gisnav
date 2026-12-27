# Bahamas: single coral heads, second and last try

Date: 2026-12-26. Task #1140. Before this: 2026-12-26-bahamas-coral-heads.md (#1121). Work folder: `data/work/bahamas/coralheads-1140`.

## 1. The owner's page

**The second try passed in north Exuma: 18 % of the marks are wrong (limit 25 %), and 98 % of the larger heads drawn by scientists are found.** After that I tested the rest of the chart area by area.
**Five areas pass and get marks, 54,047 in all. Everywhere else the map stays without marks.** It is built and tested as work files; your app does not have it yet.

| Gets marks | Wrong marks (40 looked at) | Marks |
|---|---|---|
| North Exuma, north of 24.80 N (Yellow Bank, Nassau to Allan's Cay) | 15 % | 12,770 |
| South Exumas and Long Island, east of 76.4 W | 14 % (28 looked at) | 31,694 |
| Cat Island | 12.5 % | 6,630 |
| San Salvador, Rum Cay, south-east Long Island | 22.5 %, the weakest pass | 2,815 |
| Samana and Plana Cays | 15 % | 138 |

**No marks:** the south part of north Exuma (Highborne, Warderick), the south Exumas west of 76.4 W, and all of Bimini, the Berry Islands, Andros, New Providence and Eleuthera, Abaco, Grand Bahama, Cay Sal, the Ragged Islands, Acklins to Inagua. There 25 to 58 % of the marks were wrong, or the laser did not confirm them.

### What it means on the water
- **A mark says "coral head, seen in a picture, depth not known".** About one in six or seven is wrong: a weed patch or a stain.
- **No mark does not mean no head.** In north Exuma 6 of 7 clear heads carry a mark. Small ones are missed more often. The map legend says so.
- **The yellow warning on the north Exuma bank stays as it is.**
- **The big head at 24.440 N 76.948 W is found this time, but not drawn,** because it lies in the part that failed. You can change that (question 2).

### What it does to the routes
- **Nothing is lost.** All 37 of your own cases work as before at 3, 4 and 5 ft, with the same length. Every other route found before is still found.
- **Nassau - Highborne - Warderick does not change** by more than a few metres: 63.1 and 45.2 km.
- **Routes keep off marked heads in shallow water only.** The present coral rule works fully where there is less than 2 m under the keel, and fades out at 4 m. Before, routes passed two marked heads with less than 2 m under the keel; now none.
- **In deeper water they still go over marked heads:** Nassau - Highborne at 5 ft crosses five, in 4.3 to 6.4 m of water. How high those heads reach is not known. Going round them all costs only 20 to 220 m per route (question 1).

### Your two answers of today
- **Laser pass of 23 December 2018 west of Andros: dropped,** in the check for open places only, by a list in the repo. The 13 places stay open. The whole-batch check of the depths now says **IMPROVEMENT: YES**.
- **The atlas picture is not a source.** The marks are found, placed and sized in the free Sentinel-2 picture alone. The atlas's picture was only shown to the readers who checked them. So the marks may go in the normal pack.

### Two questions
1. **Shall routes go round every marked head where there is room, at any depth?** I recommend yes: 20 to 220 m longer in the four routes I tried, and none crosses a head any more.
2. **Shall I draw the 14 big heads in the south part of north Exuma that the readers confirmed one by one, the one at 24.440 N among them?** I recommend yes. The area failed on its small marks, not on these.

### Pictures
In `/data/runner/reports/gisnav-coral2-1226/`: `1-four-clear-places`, `2-three-unclear-places`, `3-areas` (which areas carry marks), `4-on-the-map` (how it looks near 24.97 N 76.81 W, far and near).

## 2. What was fixed before any new score
Committed before the new marks were scored. Checksums of the marks, the trained files and the programs: `out/locked.sha256` in the work folder.

### 2.1 What changes against the first try
**The two changes ordered**
1. **Only the surer marks: score 1 or more** (was 0). Chosen on the readings of #1121 alone: 36 squares and 150 spots in north Exuma, scored with the new detector (2.2).

   | Line | Marks in the 36 squares | seen as a head by neither reader | Heads both readers are sure of that carry a mark | Marks in all |
   |---|---|---|---|---|
   | 0 | 54 | 19 | 27 of 38 | 24,609 |
   | 0.5 | 41 | 10 | 24 of 38 | 19,613 |
   | **1** | **31** | **3** | **23 of 38** | **16,031** |
   | 1.5 | 26 | 1 | 21 of 38 | 13,227 |

   Below 1 the wrong marks triple for one head more. Above 1 more heads are lost than wrong marks.
2. **A rule for big heads**, 105 to 400 m across (`tools/bigrule.py`): a compact dark patch with sand on at least 11 of 12 bearings, the sand at least 30 % brighter than the patch and brighter than the ground beyond it, a sharp edge, not over 2.2 times as long as wide,
   the ground further out even (sand waves repeat, a head does not), not land, not bluer than the sand (a blue hole). It gives 24 marks in north Exuma, the known miss at 24.440 N 76.948 W among them.
   *Weak point:* #1121 holds one known big head only. So I shaped this rule by looking at Sentinel-2 pictures of dark patches in north Exuma. Its marks there are no fresh test. They stay out of the count of test 2 and are read separately.

**The change ordered with your answer on the atlas picture** ("it's for verification of much larger dataset and is not primary source")

3. **The marks are drawn from Sentinel-2 alone.** The detector is new: it finds the dark spots, their place, their size and their score in the 10 m Sentinel-2 median and opens no other picture. The atlas's 2020 picture is seen only by the blind readers of the tests, beside Sentinel-2.
   I also tried a yes / no from the picture as a last step. In the 36 squares it takes away 1 of the 3 wrong marks and 1 of the 28 right ones. That is not worth it, so it is not used.
   *What the training rests on:* the heads drawn by Franceschini et al. (CC BY 4.0) and my yes / no answers of #1121 at spots outside north Exuma. Those answers were given with both pictures in view: a confirmation, no outline, place or value. Unlabelled spots that the first method liked are left out of the training, neither yes nor no.

### 2.2 The detector
Dark spots at six sizes (core radius 8 to 63 m) in the median picture on its own 10 m grid. Two classifiers score each spot, boosted trees on the brightness from the middle outward and three small networks on the patch; their mean is the score. Trained as #1121, without north Exuma, BHS01 and BHS06.
At most one mark within 18 m. Spots inside a big head are dropped.

### 2.3 The test
Same five tests and same limits as #1121, section 2. All five must hold.

| | Test | Limit | What is new |
|---|---|---|---|
| 1 | Heads of BHS04 with a sand ring of 900 m2 or more that carry a mark (6 m margin) | at least 60 % | the same 355 heads: no others are drawn in north Exuma. They were not used for the choices above |
| 2 | False marks: two blind readers, a third settles a split, "unclear" counts as false | at most 25 % | **200 marks** and 100 decoys (50 low-score spots, 50 random places). At 25 % the margin is 6.0 points. No place within 40 m of a spot read in #1121 or inside its squares |
| 3 | Laser: share of crossed marks that stands 0.4 m or more over the bottom beside them | at least 3 times the control, lower end of the 90 % range above the control | same program |
| 4 | Clear ground: marks in squares of 650 m that both readers call empty | at most 0.5 per km2 | **72 squares**, none touching one of #1121 |
| 5 | The four clear old-chart places | a mark on a head at each | same |

- **Readers:** new ones (separate Claude runs), same instructions as in #1121. They are not told the first result, the method or the share of decoys.
- **Reported, no limit:** of the heads both square readers are sure of, the share with a mark, by width.
- **Big heads:** all 24 are read in the same sheets. If more than a quarter are false, no big mark is drawn. This comes on top of the five tests.
- **Is Sentinel-2 enough?** Yes, if tests 1 and 2 hold as they stand, for the picture has no part in the marks. If not, it is a fail, and it is reported whether the picture would have to be a main source.
- **Fail:** stop, nothing on the map, no third version.
- **Pass:** the rest of the chart, area by area, by the rules of #1121, section 2: 40 random marks per area, at most 25 % false; test 1 too where the paper has heads; an area with 15 or more laser crossings must beat its control; under 10 marks not judged and not drawn.
  In the areas used for training, a model that has not seen the area is scored. Big heads are read in all areas together, at most 60, same limit.

## 3. North Exuma: the scores
16,049 marks, 24 of them big heads. **All five tests hold.**

| | Test | Result | Limit | First try |
|---|---|---|---|---|
| 1 | Found, sand ring of 900 m2 or more | **182 of 186, 98 %** | at least 60 % | 177 |
| 2 | False marks | **36 of 200, 18 %** (margin 5.3 points) | at most 25 % | 28 % |
| 3 | Laser: crossed marks that stand up | **91 of 361, 25 %** (90 % range 22-29); control 3.4 % of 1,472 | 3 times the control | 25 against 4 % |
| 4 | Marks on clear ground | **5 on 54 empty squares, 0.22 per km2** (upper end of the 90 % range 0.46) | at most 0.5 | 0.13 |
| 5 | Four clear old-chart places | a mark on a head at each; at 24.440 N on the big head itself | all four | four, not on the big head |

**By size**

| Test 1, sand ring | found | | Test 2, core radius | false | | Test 2, score | false |
|---|---|---|---|---|---|---|---|
| under 400 m2 | 6 of 25 | | 8 m, the smallest | 25 of 104, 24 % | | 1-1.25 | 11 of 19 |
| 400-900 | 141 of 144 | | 13 m | 11 of 74, 15 % | | 1.25-1.75 | 16 of 29 |
| 900-2,000 | 165 of 168 | | 19 m | 0 of 16 | | 1.75-2.25 | 5 of 26 |
| 2,000-4,000 | 17 of 18 | | larger | 0 of 6 | | 2.25-2.75 | 4 of 54 |
| all | 329 of 355, 93 % | | | | | over 2.75 | 0 of 72 |

- **Heads both square readers are sure of: 61 of 71 carry a mark, 86 %.** By width of the dark core: under 20 m 11 of 14, 20-30 m 41 of 46, 30-45 m 9 of 11. Counting heads that one or both are unsure of, 63 of 88.
- **Readers.** They agreed on 189 of the 200 marks; the third called 8 of 9 splits a head. With all splits counted as false it would be 22 %. Decoys: 3 of 50 low-score spots and 1 of 50 random places were called heads.
- **Big heads:** 23 of 24 are heads to the readers, the known one at 24.440 N among them.
- **Chance:** marks moved 150 m aside hit 3 to 7 % of the scientists' heads.
- **The picture lies wrong in places.** In squares 47 and 2 both readers found it shifted by about 80 and 65 m against Sentinel-2. The marks follow Sentinel-2.

### 3.1 The independent check, and a stricter rule that follows from it
A fresh agent recomputed everything with its own code: **pass on all five limits, every number the same.** Its laser measure gives 36 against 5.5 % or 19 against 1.4 %; in one of its 18 variants the ratio is 2.99, just under 3. It confirms that only Sentinel-2 enters the detector, and that where the 2020 picture is shifted (square 47, about 80 m) the marks sit on the Sentinel-2 spots.
**Its doubts**
- It read 40 marks of its own: 24 heads, 11 unsure, 5 not. With unsure as false that is 40 %, over the limit. It judges stricter than the two readers (13 against 11 false on the same 36 chips) and holds 18 % for somewhat lucky; pooled about 20 %.
- **The wrong marks are not spread evenly.** Of the 200 marks, 21 of 166 are false north of 24.80 N and 15 of 34 south of it. The pass rests on the north.
- Test 1 covers one patch of 60 km2 in the north. It says nothing on the south.

**So north Exuma is split** (written before any mark was read again): north of 24.80 N and south of it are two areas, each with its own 40 fresh marks and the limit of 25 %, as every other area. This can only take marks away. The method and the limits stay as they are.
All areas are read together, in mixed sheets, so that a reader does not know the area. Decoys: 1 to every 4 marks.

## 4. The rest of the chart
149,832 marks in 16 areas and north Exuma; every area drawn by a model that has not seen it. One mixed blind reading: 40 marks from each of 18 areas, 180 decoys, 60 big heads; two readers for every chip, a third for the 111 splits. A second reading of north Exuma's two parts is among them, on new places.

| Area | False, of 40 | Paper's heads found (at least 60 %) | Laser: marks against control (at least 3 times) | |
|---|---|---|---|---|
| EXN-N, north of 24.80 N | 15 % | BHS04 182 of 186 | 81 of 290, 28 %, against 3.4 % | **drawn** |
| CAT, Cat Island | 12.5 % | none drawn there | 184 of 559, 33 %, against 3.7 % | **drawn** |
| EXS east of 76.4 W | 4 of 28 | BHS01 328 of 358 | 155 of 500, 31 %, against 4.3 % | **drawn** |
| SEN, Samana, Plana Cays | 15 % | | 3 crossings, not judged | **drawn** |
| LON, San Salvador, Rum Cay | 22.5 % | | 8 of 25, 32 %, against 3.7 % | **drawn** |
| EXS west of 76.4 W | 2 of 12 | | 15 of 127, 12 %, against 6.3 %: 1.9 times | fails |
| ANW, Andros north-west | 25 % | | 4 of 31, 13 %, against 5.6 %: 2.3 times | fails |
| BER, Berry Islands | 27.5 % | | | fails |
| ANE, Andros east | 32.5 % | BHS05, 06: 38 of 103 | | fails |
| TOS, Tongue of the Ocean south | 32.5 % | BHS02, 03: 211 of 353, 59.8 % | | fails |
| SE 35, GBS 37.5, RAG 40, CAY 42.5, NEL 45 (paper 0 of 3), ABA 50, BIM 50, LBN 57.5 % | | | | fail |
| EXN-S, south of 24.80 N | 42.5 % | | 10 of 71, 14 % | fails |

- **Three rules were made precise after the first commit, all of them only taking marks away** (`out/area-rules.txt`): the paper's heads of an area count together (written before any false share was seen); "the same limits" means 3 times the control for the laser too (written after, it drops ANW); the south Exumas are cut at 76.4 W (after the independent check, on the laser).
- **Big heads outside north Exuma: 45 of 60 are false,** so none is drawn there. The rule was shaped in north Exuma and holds only there (23 of 24).
- **Decoys:** 13 of 90 low-score spots and 1 of 90 random places were called heads.
- **A mark must lie in the sea:** 25 on land or inland water and 41 more on the salt ponds of Long Island (75.17-75.08 W, 23.11-23.17 N) were dropped.
- **Known places.** Calabash Cay: 12 marks within 2 km of the anchorage, area not drawn. Your Bimini heads: 6 marks on 4.2 km2, no more than round it (17 on 12.4); area not drawn. Charted rocks and obstructions: 1 of 117 has a mark within 60 m. The detector looks for dark spots in sand, not for rocks.

**Independent check** (fresh agent, own code, `verify2/`): all counts the same, the table of marks exact. Its own look at new chips (head / unsure / not): south Exumas 15 / 12 / 3, Cat Island 20 / 7 / 3, San Salvador 31 / 24 / 15, Samana 9 / 1 / 0. Its laser measure confirms Cat Island, the south Exumas and San Salvador; Andros north-west is too thin to say. It raised the west of the south Exumas and the marks on land, both now out.
It calls San Salvador the weakest pass: if 30 % were wrong there, such a sample would still pass one time in three.

## 5. Map class and routing (work files)
- **Code:** `gisnav.coralheads` (tiles z10-14, layer `coral-heads`, 2.0 MB), its own symbol under the switch for inferred features, popup, legend, glossary. Off until `data/work/bahamas/coral-heads/marks.csv` exists in the data folder that ships.
- **Router:** `gisnav.bottom routing` burns each head as Coral/Algae (0044) at its width; same costs, no depth changed. Without the table the raster is byte for byte that of #1120 (19a2f4e6...); with it 45501b62.... The file grows from 136.2 to 139.1 MB.
- **Cases,** same connectors before and after:

| | found | red km | km | marked heads crossed |
|---|---|---|---|---|
| Owner, 37 cases at 3, 4, 5 ft | 37 of 37 | 70.49 as before | 2,164.7 as before | 0, 0 |
| Published and tracked lines, 71 | 71 as before | 113.48 as before | 2,629.8 as before | 19 to 15 |
| Bank crossings, 17 | 17 as before | 12.02 as before | 1,094.5 to 1,095.6 | 20 to 8 |

- Longest detours: Cat Island bight 470 m at 3 ft, George Town to Salt Pond 600 m at 4 ft.
- **Heads still crossed, all runs with four extra routes at 3 to 6 ft:** 101 before, 82 after; none with less than 2.4 m under the keel by our depth of the bottom beside it. 80 % of the marks lie in more than 5 m of water, where 0044 hardly counts them.
- **Tried, not built:** all heads as unverified rocks (0057, keep off where there is room, 25 m): at 5 and 6 ft Nassau - Highborne, Nassau - Allan's Cay, George Town - Salt Pond and a crossing south of Exuma each cross none and get 20 to 220 m longer; the four legs take 15 s instead of 6 (`tools/asrocks.py`).
- The bank connectors were not traced again. The next pack build does that, as after every change of the raster.

## 6. Weak points
1. What two readers call a head may be a weed patch. Only the laser speaks to that, and it says "stands up" for about a third of the marks, as it did for the scientists' own heads (38 %).
2. 40 marks an area give a margin of 10 to 13 points. San Salvador may have passed by luck.
3. Marks stop at straight lines (24.80 N, 76.4 W). The legend says that water without a mark is not checked.
4. The training used my yes / no answers of #1121, given with the atlas picture in view, and places left out because a method that used that picture liked them. No outline, place or value of it is in the marks.
5. The scan and the big-head program were changed after `out/locked.sha256` was written, for speed (blur on the graphics card): 14 blocks of north Exuma, 1,597 marks, none different.

## 7. For the next pack
Copy `coralheads-1140/out/marks-map.csv` (sha256 1854f787...) to `data/work/bahamas/coral-heads/marks.csv`; run `python -m gisnav.coralheads build`, then the chain from `gisnav.bottom routing` on. The map note asks for the attribution "Contains modified Copernicus Sentinel data"; Franceschini et al. (CC BY 4.0) are named in the manifest.
Files: `README.md` and `SOURCES.json` in the work folder.
