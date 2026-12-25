# Bahamas batch, step 7: TCarta's depths as a check on ours, and a better layer of our own

Date: 2026-12-25. Task #1083. Built and tested only: no pack, no release.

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
