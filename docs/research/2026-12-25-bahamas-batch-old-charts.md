# Bahamas batch: old charts as a check where our depths are least certain

Date: 2026-12-26. Task #1084, owner's order of 2026-12-25. Verification only: no old sounding enters the depth layer or a fit. Newest layer: `newlayer-1111` (17QPG and 17RPH blank).

## 1. For the owner

- **North Exuma bank: coral heads are missing from our depths.** The US chart of 1882 marks rocks and coral heads where we show 6 to 7 m and nothing shallower than 5.3 m nearby. At four of seven such places the satellite
  picture clearly shows dark heads with a ring of bright sand. The chart itself prints "numerous small rocky shoals easily seen" there, and the US pilot book of 1877 warns of small coral heads. Go there by eye, not by our numbers.
- **West of Cay Sal Bank (tile 17QNG), the clear reading you asked for: of 86 charted shoals under 3 m, we show 35 deeper than 5 m.** They are not old soundings but a laser survey on the NOAA chart. So the fault is ours. Nothing was changed;
  the choice is yours (Owner items).
- **The two blank corners stay rightly blank.** The unused map of Cay Sal Bank east has 15 of 17 laser shoals wrong, the one round Orange Cay 8 of 33 old-chart shoals.
- **The general depth level holds** on three wide, uncertain banks: off Eleuthera, south-west of Andros, and the drawn strip at the west edge of the Great Bahama Bank. That says nothing about single rocks there.
- **Doubtful, for lack of soundings or a too rough chart position**: Berry Islands, Joulters, east Andros, north-west Little Bahama Bank, north of Cat Island. South Eleuthera with Powell Point and Cat Island itself could not be checked at all:
  the old chart is 1.7 to 2.8 km off there. South Eleuthera carries 21 % of the uncertain route length, more than any other area.
- No depth and no route was changed. Pictures: `/data/runner/reports/gisnav-batch-1225/`, files `10-old-charts-1` to `-3`.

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

## 3. Where our depths are least certain

Of 116,936 km2 of water on the map, 17,246 km2 (15 %) are uncertain by the rule above, of which 5,049 km2 are blank. The 133 stored route cases run 3,261 km on this map, 380 km (12 %) of it through uncertain water (lines that overlap count once).

| Block (about 28 km wide) round | Uncertain route, km | Checked as |
|---|---|---|
| 24.73 N 76.23 W, Schooner Cays and Powell Point | 54 | South Eleuthera (stopped) |
| 23.98 N 77.73 W, south Andros | 26 | East of Andros, small part only |
| 25.23 N 77.98 W, Joulters | 25 | Joulters and north Andros |
| 24.48 N 76.73 W, Exumas | 24 | North Exuma bank |
| 24.98 N 76.23 W, Eleuthera | 24 | Bank off Eleuthera |
| 25.48 N 76.73 W, Current and Spanish Wells | 17 | Bank off Eleuthera |

The boxes hold 71 % of the uncertain route length and 37 % of the uncertain water; without the two stopped ones 49 % and 35 %. The rest, mainly the south of the Great Bahama Bank, Abaco and the far south-east, has not been looked at.
Grid: `work/score.npz`; ranking: `out/blocks.json`; map: `10-old-charts-1-where-least-certain.png`.

## 4. Cay Sal Bank: the NOAA chart is a laser survey

The survey notes inside NOAA's digital chart (layer `m_qual`) say it: chart US5PP2U4 comes from "Lidar Survey, NGA Archive No. SF402442" and the four around it from lidar surveys "NGA Doc. No. CSR4338" flown 2016-04-04 to 2017-02-27, all quality
class B. That settles the question left open in the laser note, 13.5: the chart is not off by some hundred metres, our layer is wrong.

**17QNG, drawn, not routed.** 92 charted soundings are under 3 m; at 86 we have a depth.

| Ours, against the 86 charted shoals under 3 m | Number |
|---|---|
| deeper than 5 m at the spot | **35 (41 %)** |
| nothing under 5 m within 100 m | 31 |
| nothing under 5 m within 250 m | 24 (the fresh check: 23) |
| nothing under 5 m within 500 m | 16 |

The limit other tiles must meet is 2 %, so this tile fails it by far. The misses sit on the north-west rim, along the Double Headed Shot Cays from 23.90 N 80.48 W to 24.06 N 80.08 W, and one at 23.773 N 80.458 W. The reef near 23.69 N 80.385 W
is shown right. Away from shoals the tile is fair: middle error +0.35 m in 6-10 m and +0.67 m in 10-15 m. NOAA's own figures stay printed on the map at these places; it is our colour round them that is too deep. List: `out/qng-soundings.csv`.

**17QPG, blank.** In the build that was not used, 15 of 17 lidar soundings under 3 m and 42 of 43 between 3 and 6 m read over 5 m. Blank is right.

**17RPH and the west edge, blank.** Here NOAA's chart is small-scale with no survey named. Its soundings fit the old British chart, put in its right place, to about 0.2 km between 24.6 and 25.1 N. So the two are one source, not two. I first thought NOAA's
shoals stood 1.5 km too far west; the matching does not bear that out. In the unused build the depth level is good (difference to the control +0.16 m, 309 soundings), but 8 of 33 charted shoals or rocks have nothing under 5 m
within 520 m, most of them round and south of Orange Cay. The pilot book of 1877 names a coral ledge there with 12 ft over it. Blank is right here too.

## 5. The old charts and how well they lie

Used: US chart 26b (surveys 1836-43, corrected to 1882), British charts 1496 (Great Bahama Bank) and 659 (Little Bahama Bank, 1927). R is the position error after the local fit.

| Area | Chart | R, m | Use |
|---|---|---|---|
| Berry Islands | 1496 | 211 | single places |
| West edge, Great Bahama Bank | 1496 | 259 | single places |
| North Exuma bank | 26b | 421 | single places |
| North of Cat Island | 26b | 435 | single places |
| Joulters and north Andros | 1496 | 458 | single places |
| East of Andros | 1496 | 470 | single places |
| North-west Little Bahama Bank | 659 | 484 | single places |
| Bank south-west of Andros | 1496 | 606 | depth level only |
| Bank off Eleuthera | 26b | 1,021 | depth level only |
| Cat Island | 26b | 1,746 | stopped |
| South Eleuthera, Schooner Cays, Powell Point | 26b | 2,764 | stopped |

Not used: other scans that are smaller in scale or cover only the edges (British 269, 390, 1266, 2009, 2075, 2866, 3006, 3042; US 26a, 26c, 944, 946), NOAA's contour maps NG 17-3/6/9 and L-185, and the NOAA surveys H08104-05 and H08733-36. Their
numbers did not reach a shallow, uncertain place at a better scale. North Cat Island was split off from the rest of Cat Island by position error, before any depth was compared.

## 6. The readings

- First round: 1,744 figures picked by code, read twice. 1,708 agree (98 %). Of the 36 left, 19 were settled by a third look, mostly a quarter against a half fathom on chart 26b; 17 were dropped. 184 of the 1,744 were added
  after the first comparison, because five areas had fewer than 30 soundings; they were picked by code from places not read before.
- Second search, for shoals: 161 pictures. Both readers have 1,383 places with the same figure, 48 with a different one; 154 were seen by one only. 360 of the 1,383 lie on uncertain water (`out/old-chart-shoals.csv`).
- Three rocks near Chub Cay were first placed with the Joulters fit and looked contradicted. With the closer Berry Islands fit our map shows them. The change was made after seeing the result, but the closer fit is the right one to use.

## 7. Comparison and verdicts

"Difference" is ours minus chart on uncertain water, less the same on the control. Plus means we are deeper.

| Area | Soundings (control) | Difference, m | Spread wider by, m | Shoals tested / contradicted | Verdict |
|---|---|---|---|---|---|
| North Exuma bank | 136 (68) | -0.09 | 0.16 | 69 / 7 | **contradicted** |
| 17QNG, west of Cay Sal | lidar | | | 86 / 35 | **contradicted** |
| Bank off Eleuthera | 167 (44) | +0.40 | 0.28 | not judged | confirmed, depth level only |
| Bank south-west of Andros | 35 (72) | +0.18 | -0.10 | not judged | confirmed, depth level only |
| West edge, drawn strip | 41 (79) | +0.35 | -0.15 | none charted | confirmed, depth level only |
| East of Andros | 37 (19) | +0.61 | 0.24 | 124 / 0 | doubtful |
| Berry Islands | 26 (120) | -0.72 | 0.70 | 25 / 0, 1 open | doubtful |
| Joulters and north Andros | 23 (47) | -0.67 | 0.77 | 59 / 0 | doubtful |
| North-west Little Bahama Bank | 21 (77) | +0.07 | 0.30 | 11 / 0 | doubtful |
| North of Cat Island | 4 (26) | | | 3 / 0 | doubtful |
| South Eleuthera; Cat Island | | | | | not checked |

- On the control our depths read 0.25 to 1.05 m deeper than the charts. The two known pushes explain about 0.5 m of that.
- The zero contradicted shoals at Andros and Joulters mean little: with a circle of 900 m, 98 to 100 % of random places there also have something shallower than 5 m in it.
- Little Bahama Bank blank corner (17RPL), listed only: circled shoals of 2 fathoms at 27.358 N 79.058 W, 1 1/2 at 27.242 N 79.137 W, 2 1/2 at 27.194 N 79.161 W, and nine of 2 to 3 fathoms seen by one reader. The chart itself
  calls the shoals there doubtful. The pilot book gives 12 ft on Matanilla Shoal. The corner stays blank.

**The file for the next step:** `data/work/bahamas/oldcharts-1084/out/certainty-verdicts.geojson`. A verdict holds only for the uncertain cells inside its box, not for the whole box.

## 8. The contradicted places

North Exuma bank, chart 26b. "Shallowest" is ours within 841 m. No laser reading lies in any of the circles. Picture: `10-old-charts-2-exuma-coral-heads.png`.

| Place | Chart | Ours at the spot / shallowest, m | Picture |
|---|---|---|---|
| 24.966 N 76.809 W | 1 1/4 to 1 1/2 fathoms (2.3-2.7 m) | 6.8 / 5.9 | heads with sand rings, clear |
| 24.972 N 76.819 W | rock or coral mark | 7.0 / 6.1 | clear |
| 24.981 N 76.824 W | 1 1/4 to 1 1/2 fathoms | 6.6 / 5.8 | clear, about twenty heads |
| 24.440 N 76.948 W | rock or coral mark | 6.2 / 5.3 | one large head, clear |
| 24.910 N 76.863 W | rock or coral mark | 6.6 / 6.0 | small heads, faint |
| 24.407 N 76.969 W | rock or coral mark | 6.2 / 5.6 | one small head 450 m off, unclear |
| 24.547 N 76.956 W | rock or coral mark, "crl" | 5.9 / 5.4 | dark patches, unclear |

Four more finds were not counted. At 24.892 N 76.839 W laser within the circle reads no less than 6.6 m, which overrules the chart. At 24.845 N 76.794 W, 24.398 N 76.943 W and 24.424 N 76.667 W the picture shows no head.
One figure (24.419 N 76.982 W) could not be read.

**Why our layer misses them.** A dark head on bright sand reads as deep water, and the bright ring as slightly shallow. In the pictures the heads are a few tens of metres wide. TCarta and the Thomas depths show 6 to 7 m at the same places, so
they miss them too. The hard-bottom layer has nothing there either, and NOAA's chart has no soundings at all on this bank. So nothing on the map warns today. Three stored routes (Nassau to Allan's Cays, Nassau to Highborne, Highborne to Warderick)
pass within 841 m of 2, 3 and 4 of the 64 old-chart marks; none passes that close to the seven places.

**Berry Islands, open:** 1/4 fathom at the bank edge at 25.438 N 78.014 W; we show 8.9 m at the spot and 5.2 m nearby. The picture does not tell.

## 9. What stays weak

- **The Exuma verdict passes the 5 % line by little.** With the four clear places only it is 4 of 69 (5.8 %). With one less it would be 4.3 % and "doubtful".
- **The chart alone proves nothing there.** 49 % of random uncertain places in the north Exumas also have no depth of ours under 5 m within 841 m. Of the old marks only about 1 in 8 do, so our layer does find most of the shallow ground.
  What makes the case is the pictures, and they give no depth for a head. The depths of 2.3 to 2.7 m are the old chart's.
- **Position.** The four northern places lie 8 to 14 km from the nearest headland used for the fit, the other three 17 to 22 km. 421 m is too kind there. Under another fair fit one place (24.981 N) has a depth of ours just under 5 m in its circle.
- **The verdicts "confirmed" rest on wide error bars** (table below). East Andros and Little Bahama Bank cannot be told either way.
- The shoal search and the 184 added figures came after a first look at results, as section 2 says.
- The old chart shows heads by a symbol and may not place each one. The pilot book gives 10 ft at low water across the Middle Ground, "avoiding the small coral heads, which are easily seen".
- In deep water off the shelf our raw layer shows speckles of 4 to 10 m, seen south of Chub Cay and east of the Exumas. I did not check whether the map draws them.

**The fresh check.** An agent with its own code, not shown this note, got the same counts (86 and 35; 23 instead of 24 within 250 m), the same middle values to 0.01 m, and found all seven marks on the chart. It had seen my picture verdicts in the
output file before looking at the pictures, so that part is not blind. Its objections are taken up above. Its error bars (95 %) for the difference, by resampling blocks:

| Area | Difference, m | From / to |
|---|---|---|
| North Exuma bank | -0.08 | -0.37 / +0.25 |
| Bank off Eleuthera | +0.40 | +0.02 / +0.89 |
| Bank south-west of Andros | +0.17 | -0.04 / +0.32 |
| West edge, drawn strip | +0.35 | 0.00 / +0.56 |
| East of Andros | +0.60 | -0.62 / +1.62 |
| North-west Little Bahama Bank | +0.07 | -0.64 / +0.80 |

It also compared like depth with like depth. Then the Exumas are +0.76 m deeper than the control (+0.32 to +1.14), and where the chart has under 4 m, +2.8 m against +0.7 m (18 and 5 soundings). That fits missing heads. It did not check the
readings themselves or the headlands.

## 10. Sources of this step

2026-12-26; checksums, dates and licences in `oldcharts-1084/SOURCES.json` (28 files). All requests carried a neutral name.
- British Admiralty charts: scans on Wikimedia Commons, marked public domain. US Hydrographic Office charts: Leventhal Center, Boston Public Library, no known restrictions. NOAA contour maps and surveys: US Government work.
- US Hydrographic Office No. 63, The Navigation of the Caribbean Sea and Gulf of Mexico, 1877, text at archive.org (`navigationofcari00unit`).
- NOAA digital chart as held since #1083.
- Out of reach: Stanford's scans of the newer US military charts (among them 27087 Cay Sal Bank and 26308) open only for Stanford members. Links: https://purl.stanford.edu and https://earthworks.stanford.edu, search the chart number.

## For the state file
- Old-chart check done (#1084), check only, no depth changed: `oldcharts-1084/out/certainty-verdicts.geojson` for the next step.
- North Exuma bank contradicted: coral heads missing (4 of 7 places clear in pictures). 17QNG: 35 of 86 NOAA lidar shoals under 3 m read over 5 m.
- 17QPG, 17RPH, 17RPL: blank confirmed right. South Eleuthera and Cat Island not checkable with the old charts.

## Owner items
- 17QNG, west of Cay Sal Bank (item 60, now with the reading you asked for). Default: stays drawn. Recommended: leave a 1 km strip round the charted shoals and along the rim blank, keep the rest.
- North Exuma bank: mark it "coral heads, not all shown, go by eye". Default and recommended: yes, in the next step that uses the verdict file; finding the heads by their sand rings in the pictures is a separate task.
