# Bahamas batch: old charts as a check where our depths are least certain

Date: 2026-12-26. Task #1084, owner's order of 2026-12-25. Verification only: no old sounding enters the depth layer or a fit. Newest layer: `newlayer-1111` (17QPG and 17RPH blank).

## 2. Rules written down before any old chart was compared with our depths

Known when this was written: the scans, their printed grids, the digital NOAA chart at Cay Sal (section 4, looked at first and scored by the rule of the conductor's order). No paper chart had been compared.

**Low certainty.** A 100 m cell scores one point each for: over 2 km from any laser reading; TCarta, Thomas or the new layer over 1 m away from our own model, in under 10 m of water; a tile with
no true shoal to test or close to a limit (two points if it failed); within 1.5 km of the open ocean, in under 10 m. Two points or a blank cell = low certainty. Areas rank by the length of the stored
route cases through low cells, then by low water under 8 m.

**Position.** The printed grid is fitted first, then a shift, scale and turn on headlands and cays that also stand on the modern coast. The residual R is the leave-one-out error at those points (root mean square).
- R over 1,500 m: the area is stopped. R over 500 m: only the statistics count, no single place is judged.
- A sounding is compared with our depth at its place (middle of the cells within 100 m), and with the shallowest and deepest of ours within the search circle, 2 R and at least 300 m.

**Reading.** The places are found by code; two readers who do not see each other give the figure for each. Different answers go to a third look; if still unclear, the sounding is dropped and counted.
Fathoms x 1.829 m. The datum is about mean low water springs, ours mean lower low water: under 0.1 m apart here, not corrected. Two known pushes make ours look deeper than an old chart without any
error of ours: figures cut down to a quarter fathom (about 0.2 m) and the sea-level rise since 1840 (about 0.3 m).

**Control.** On the same chart, soundings in cells with laser within 500 m and no other point against them show what this chart is worth. Each area is judged against its control, not against zero.

**A place is contradicted** when the chart shows a rock, a head or under 3 m, and our shallowest depth in the search circle is over 5 m. It is then looked at:
laser readings in the circle first (they overrule the chart), then the pictures. Rock and hard bottom count; bare sand is listed as "may have moved".

**Verdict per area**, on low-certainty cells, at least 30 soundings:
- *confirmed*: middle difference within 0.5 m of the control's, spread (MAD) at most 0.3 m wider, and at most 2 % of the charted shoals under 3 m contradicted after the look;
- *contradicted*: over 5 % of the charted shoals contradicted by rock or hard bottom, at least 2 places, or a middle difference over 1.0 m deeper than the control's;
- *doubtful*: anything between, or too few soundings.

A verdict changes no depth. It goes into a file for the next step.

**Added later, not fixed in advance.** The code that finds the figures loses most shoals drawn inside a dotted circle, and those matter most. So for the seven areas where single places may be judged,
two readers also searched every chart picture over low-certainty cells by eye, for soundings under 2 fathoms, circled shoals and rock marks. How finds are matched was decided when the readers were sent out,
but the first try to save it here failed, and this text was saved only after the first comparison of those shoals with our depths had been seen. Read it as a method note, not as a rule set beforehand.
A find counts when both readers have it within 40 picture units (inside the search circle) with the same figure; the same place with another figure gets a third look; a find by one reader only gets a third look
when our depth contradicts it, otherwise it is dropped and counted. The shares of contradicted shoals in the verdicts come from this search; the middle difference and the spread come from the first round.
The limits of the verdicts above are unchanged.
