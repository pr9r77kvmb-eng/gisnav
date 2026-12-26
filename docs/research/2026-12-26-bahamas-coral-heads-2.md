# Bahamas: single coral heads, second and last try

Date: 2026-12-26. Task #1140. Before this: 2026-12-26-bahamas-coral-heads.md (#1121). Work folder: `data/work/bahamas/coralheads-1140`.

## 1. The owner's page
(written after the test)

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
