# Bahamas: single coral heads found in pictures

Date: 2026-12-26. Task #1121. Work folder: `data/work/bahamas/coralheads-1121`.

## 1. The owner's page

(written at the end)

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
