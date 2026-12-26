# Bahamas: single coral heads found in pictures

Date: 2026-12-26. Task #1121. Work folder: `data/work/bahamas/coralheads-1121`.

## 1. The owner's page

**The method finds most of the coral heads in north Exuma, but too many of its marks are wrong, so it did not pass. Nothing on the map or in the routes has changed.** By the rule written down before the test, I stopped there and did not run the rest of the chart.

### The test in north Exuma
| | Result | Limit | |
|---|---|---|---|
| Heads drawn by coral scientists that the method also finds, sand ring of 900 m2 or more | 177 of 186, 95 % | at least 60 % | passed |
| **Marks that are not a head, 100 looked at by two readers who did not know which was which (separate Claude runs, not people)** | **28 %** | **at most 25 %** | **failed** |
| Marks crossed by the satellite laser where something stands up from the bottom | 25 %; open water beside them 4 % | 3 times the open water | passed |
| Marks on ground where both readers see no head | 0.13 per km2 | at most 0.5 | passed |
| The four clear places from the old chart | a mark on a head at each | all four | passed, but see below |

- **The wrong marks are mostly the faint ones:** small smudges and the edges of grass patches. Of the marks the method was surest of, none was wrong.
- **The 95 % flatters:** the scientists drew only some of the heads. In random squares of the area the method marks about 7 of 10 heads that both readers are sure of.
- **One big head is missed:** the dark patch at 24.440 N 76.948 W, about 200 m across. The method looks for spots up to about 120 m. The marks at that place sit on small heads near it.
- **Of the three less clear places,** two have marks, 24.547 N 76.956 W has none.

### Your question: was the Allen Coral Atlas not meant for this?
**Its map no, its picture yes.**
- **The map of the bottom does not show these heads.** At the seven places it knows only sand and seagrass. At 355 heads drawn by scientists in north Exuma it says "seagrass" 61 % of the time, and 60 % at random spots there: no better than chance.
- **It is better elsewhere:** on the reef side of Andros, such as Calabash Cay, it does draw coral, rock and rubble.
- **The 2020 picture behind that map does show them,** as dark dots with a bright sand ring. The method reads that picture together with the free Sentinel-2 one.

### What I recommend: one more try, with two changes fixed beforehand
1. Keep only the surer marks. In the readings already made that would leave 15 % wrong marks and still find 87 % of the scientists' larger heads. **This is not a pass:** I chose the line after seeing the result, so it needs new marks and new readers.
2. Add a rule for big heads, built outside north Exuma.

The limits stay the same. If it passes, the rest of the chart follows, area by area. If it fails, the yellow warning stays the only answer.

### What to remember on the water
- The yellow warning on the north Exuma bank stays as it is. Most single heads are still not on our map.
- No depth is known for any of these heads. Where the laser hit one, it stood 1.1 to 2.5 m above the bottom in half of the cases.

### Pictures
In `/data/runner/reports/gisnav-coral-1226/`: `1-four-clear-places`, `2-three-unclear-places`, `3-true-and-false-marks`, `4-laser-over-marks`, `5-atlas-all-classes`.

## 2. Rules written down before any north Exuma score

Known when this was written: pictures of the seven old-chart places, the scores on the development areas (section 4), and how many marks and laser crossings there are. Not known: any score of the method in north Exuma.

**Development areas**, used for training and tuning: the hand-drawn heads of Franceschini et al. (2023) in BHS02, BHS03 and BHS05, and two boxes of 3.3 km in each of 16 other parts of the chart, read by me.
**Never used in training:** all of north Exuma (77.35-76.30 W, 24.05-25.10 N) with the paper's area BHS04 (355 heads), and the paper's areas BHS01 (374) and BHS06 (52).

**A mark** is a dark spot with score 0 or more (both classifiers averaged), in water, at most one within 17 m. The line of 0 was chosen on the development areas.

**North Exuma passes when all five hold:**

| | Test | Limit | Development areas |
|---|---|---|---|
| 1 | **Found:** heads of BHS04 whose sand ring covers 900 m2 or more, with a mark on them (6 m margin). Every size is reported | at least 60 % | 85, 68 and 72 % |
| 2 | **False:** 100 marks drawn at random from the whole area, mixed with 50 decoys, shown to two readers who do not know which is which. A third reader settles a split. "Unclear" counts as false | at most 25 % | 24 % on a sample made hard on purpose |
| 3 | **Laser:** single photons where a satellite laser track crosses a mark. The share that stands 0.4 m or more over the bottom beside it, against the same count 45 to 110 m further along the track | at least 3 times the control, and the lower end of its 90 % range above the control | 35 % against 8 % (the experts' own heads: 38 %) |
| 4 | **Clear ground:** 36 squares of 650 m drawn at random. Two readers who have not seen the marks say which hold no head | at most 0.5 marks per km2 in the squares both call clear | not measured |
| 5 | **The four clear old-chart places** | a mark on a head at each of the four | |

If north Exuma fails, the work stops there and is reported.

**Then the rest of the chart, area by area** (17 areas, `tools/areas.py`). An area is drawn when at most 25 % of 40 random marks are false (test 2) and, where the paper has heads, test 1 holds. The laser is reported per area, and an area with 15 or more crossings
must also beat its control. In the paper's development areas a model that has not seen the area is scored. An area with fewer than 40 marks is judged on all of them; under 10 marks it is not judged and not drawn.

**What cannot be tested:** the depth of a head, and heads too small for the pictures. A head narrower than about 9 m is one or two pixels. What two readers call a head in a picture may still be a weed patch; only the laser speaks to that.

## 3. What the atlas's whole map says

All classes, not only hard bottom (`benthic.gpkg`; `out/atlas-at-places.json`, `out/atlas-at-expert-heads.json`).

| Where | What the map says |
|---|---|
| The seven old-chart places, within 841 m | Sand and Seagrass only. Seagrass 55, 78, 55, 2, 34, 17 and 47 % |
| At the 355 heads of BHS04 (north Exuma) | Seagrass 61 %, Sand 39 %; at random water there 60 and 40 % |
| Small Seagrass patches (80-4,000 m2) as a sign of heads | touch 10 % of the heads, at 7-21 patches per km2: useless |
| The big head at 24.440 N | outlined, but as Seagrass |
| Hard bottom within 100 m of a head | BHS04, BHS01, BHS05 0 %; BHS03 2 %; BHS02 19 % |
| East Andros (BHS06) | 100 % of heads, 85 % of random places; at the head itself Coral/Algae 31 against 7 % |
| Calabash Cay, within 841 m | Coral/Algae 38 %, Rubble 23 %, Rock 9 % |

## 4. Method, and its scores on the development areas

**Search first** (small, 2026-12-26; one agent, 14 calls; words: patch reef, coral head, halo, Bahamas, Exuma, map, data set). No ready map of single heads in the Exumas was found.
- Franceschini et al. 2023 (Remote Sensing of Environment 292:113584): networks on 0.5-0.8 m pictures, precision 0.83, recall 0.93. They warn against pictures coarser than 2 m; ours are 4.3 and 10 m. Their labels are used here (BCO-DMO 932211, CC BY 4.0). Their weights are free (943698); not run, for we hold no such pictures of the area.
- The Nature Conservancy's Caribbean map (Schill et al. 2021, 4 m): no class for patch reefs according to its paper; the data were not opened.
- Not looked at: the Millennium reef map, the Bahamas National Trust and Exuma Park, Purkis and Harris. The Living Oceans atlas was read only in summary.

**Method.** Dark spots at seven sizes in the 2020 mosaic (4.3 m) and the Sentinel-2 median (10 m; no clouds). Two classifiers score each spot: boosted trees on the brightness from the middle outward, and three small networks on the patch. Their mean is the score.
Trained on 496 labelled heads (BHS02, BHS03, BHS05) and on 32 boxes read by me.

**Scores with the area left out of training.** Labels found: 82, 57 and 57 % (rings of 900 m2 or more: 85, 68, 72 %). My own readings: 76 % true on a sample made hard on purpose. Laser: 35 % of 46 marks stand up, 38 % of 8 expert heads, 8 % of 219 control spots.
The paper's areas hold real heads it did not label, so "false against the labels" is not a fair count there.

## 5. North Exuma: the scores

17,682 marks, of which none was used in training.

| Test 1, sand ring | found |
|---|---|
| under 400 m2 | 8 of 25 |
| 400-900 | 129 of 144 |
| 900-2,000 | 160 of 168 |
| 2,000-4,000 | 17 of 18 |
| **all** | **314 of 355, 88 %** |

| Test 2, false share | by score | | by size of the dark core | |
|---|---|---|---|---|
| | 0-0.7 | 52 % | smallest | 57 % |
| | 0.7-1.5 | 45 % | second | 31 % |
| | 1.5-2.5 | 9 % | third | 25 % |
| | over 2.5 | 0 % | larger | 0 % |

- **Test 2.** Both readers said head at 69 of 100, and disagreed at 5; the third reader gave 3 of those to "head", 2 "unclear". So 72 true, 28 false. With all 5 counted as heads it is still 26 %. Decoys: 4 of 25 low-score spots and 0 of 25 random spots were called heads.
- **Test 3.** 98 of 395 crossed marks stand up, 24.8 % (90 % range 21.3-28.4); control 4.2 % of 1,633. By size: 12, 21, 27, 48 % from smallest to larger. Expert heads: 1 of 3. Height: middle 1.7 m, quartiles 1.1 and 2.5 m.
- **Test 4.** 18 of 36 squares are empty to both readers; they hold one mark. Of 40 heads both readers see in the others, 27 carry a mark (68 %).
- **Test 5.** 4, 7, 19 and 2 marks within 841 m of the four clear places. Less clear: 10, 1 and none.

**After the fact, evidence only.** With the line at score 1 the same readings give 15 % false (68 marks), 87 % of rings of 900 m2 or more found (81 % of all), 12,321 marks. At 0.5: 22 % false, 14,893 marks.

## 6. The independent check

A fresh agent recomputed everything with its own code (`verify/`). **It confirms the fail and overturns nothing.** No training place lies in the test area; the nearest is 9 km outside it.

| | Mine | The check |
|---|---|---|
| 1 found, rings of 900 m2 or more | 185 of 194 at first | 177 of 186, both 95 % |
| 2 false | 28 % | 28 % (95 % range 19-38); its own reading of 30 other marks: 20 heads, 7 unsure, 3 not |
| 3 laser | 24.8 against 4.2 % | 29 against 3.7 %; with a stricter measure 35 against 3.3 % |
| 4 clear ground | 0.13 per km2 | 0.13 per km2 |

- **One count was wrong and is corrected above.** I had used the map scale of 24.0 N for the whole area, which made the rings 2 % too large. 8 heads drop under 900 m2; the share stays 95 %.
- **Chance:** marks moved 150 m aside hit only 6 % of the scientists' heads.
- **The laser result depends on the measure.** It holds for the third-highest photon (8.6 times the control), the middle one (22 times) and rises of 0.3 to 1.0 m (7 to 21 times). With the single highest photon it is 3.3 to 3.8 times.
  When the check added photons the satellite product leaves unclassified, its own measure gave only 1.7 to 2.1 times, under the limit. My measure uses such photons too, but subtracts those expected from the water beside the mark.
- **The 95 % flatters.** The scientists drew only some of the heads one can see. In the random squares the marks cover 27 of about 40 heads that both readers are sure of, near 70 %, and about half when unsure ones count. That is the better guide to what a boat meets.
- **Test 4 passes on the figure, not beyond doubt:** one mark in 7.7 km2 could by chance stand for up to 0.7 per km2.
- Two marks sit on a cloud in BHS04.

## 7. What stays weak
- **Test 5 was met by its letter only.** It asked for a mark on a head, not on the big one.
- **The readers saw the same pictures as the method.** Three programs agreeing on a dark dot does not make it coral. A round weed patch looks the same.
- **The laser confirms only a quarter of the crossed marks**, and that share does not fall with the score (28, 26, 24, 21 %). A track may cross the edge of a mark, or a flat dark patch. So a high score means "looks like a head", not "stands up".
- **100 marks cannot tell 28 from 25 %:** the true share lies between 19 and 38 %. It is a fail by the fixed rule, not proof that the share is over 25 %.
- **Sizes:** under about 9 m a head is one or two pixels; over about 120 m the method does not look.

## 8. Not done, because the test failed
The rest of the chart (about 2,600 blocks, some 75 minutes), Calabash Cay, your Bimini heads, the charted rocks, BHS01 and BHS06, the map class and legend, the routing and the before and after of the owner's lines, Nassau - Highborne - Warderick among them. No code of the app or the pipeline was changed.

**Licence, only if a later try passes.** The marks are read partly from the Planet mosaic (CC BY-NC-SA 4.0). Decision 0034 lets that picture ship only in its own optional, non-commercial file. Marks made with it may fall under the same terms.

**Files.** Work folder `data/work/bahamas/coralheads-1121`: README.md, SOURCES.json (source, licence, checksum), `tools/`, `out/marks-north-exuma.csv`, the readers' answers in `read/`.
