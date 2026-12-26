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
