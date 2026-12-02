# Independent check: routing-depth-0.1.9 (OLD) vs depth-merged (NEW), Bahamas, z14

## Verdict
The safety part of the claim holds exactly: no cell with a depth in OLD is deeper in NEW, no blocked
cell (0) is opened, no coverage is lost, no chart cell (catzoc 1-3, 6) changes. Two small departures from
the wording, neither of which opens a route:
- 480 changed cells had OLD catzoc 0 with a real depth (1-52 dm), so they were neither chart nor SDB in
  OLD. All 480 got shallower in NEW.
- 30,136 newly filled cells (255 -> 0) carry catzoc 0, not 4/5. Every NEW catzoc-0 cell is 0, 251 or 255.
Beyond the claim: NEW is shallower than OLD on 246.7 M cells (18,637 km2, 16.7 % of all OLD SDB cells),
median decrease 3 dm. That is safe (it can only close routes), but it is a large change. See point 6.

## Claim and tolerance
Claim: NEW differs from OLD only in satellite-derived cells. No cell with a depth in OLD is deeper in NEW.
The only new water is in cells that were 255 in OLD.
Tolerance: exact. These are integer cell counts, so any count above 0 for "deeper", "0 -> >0", "chart
changed" or "coverage lost" would falsify the claim. Areas use each tile's centre latitude:
cell km2 = (2*pi*6378137/(256*2^14)*cos(lat_tile_centre))^2 / 1e6. That is about 7.6e-5 km2 per cell at
the southern edge. A single 24.3 N value would shift the areas by a few percent (the data spans 21-27 N)
but would not change any count or the verdict.

## Route (independent)
Two numpy scripts, written fresh, decode every z14 tile of both archives with `pmtiles.reader.all_tiles`
plus gzip and split the depth and catzoc planes. They compare the planes cell by cell, and a second pass
cross-tabulates by catzoc. I did not read or run any code under `src/gisnav/sdb`. Consistency checks
passed: changed cells = shoaled (246,688,229) + filled (864,610) = 247,552,839 exactly, so no change
falls outside those two classes. The fill bins and catzoc splits also add up to their totals.
Scripts: `...\scratchpad\verify\compare.py`, `detail.py`, `detail2.py`. Raw output: `out.txt`, `out2.txt`, `out3.txt`.

## Results

| # | Quantity | Cells | km2 | Claim expects |
|---|---|---|---|---|
| 1 | z14 tiles OLD / NEW / both | 26,943 / 26,944 / 26,943 | - | - |
| 1 | Tiles only in OLD | 0 | - | - |
| 1 | Tiles only in NEW: x=4638 y=7104 (-78.0798, 23.2313) | 96 cells with a value (61 or 65 dm, catzoc 4); rest 255 | 0.0074 | allowed (fill) |
| 2 | OLD catzoc 1-3 or 6 cells with a changed depth | 0 | 0 | 0 - holds |
| 3 | Depth in both, deeper in NEW | 0 | 0 | 0 - holds |
| 3 | Increase histogram 1 / 2-3 / 4-10 / >10 dm | 0 / 0 / 0 / 0 | - | - |
| 3 | Top 5 tiles by increase | none (no such cells) | - | - |
| 3 | OLD = 0 and NEW > 0 | 0 | 0 | 0 - holds |
| 4 | OLD 255 -> NEW value (z14 tiles in both) | 864,610 | 66.52 | allowed |
| 4 | plus the NEW-only tile | 96 | 0.0074 | allowed |
| 5 | OLD value -> NEW 255 (coverage lost) | 0 | 0 | not stated; none found |
| 6 | Shallower in NEW (both have a value) | 246,688,229 | 18,637.06 | allowed |
| 7 | NEW depth values outside {0-251, 255} | 0 | - | 0 - holds |
| 7 | NEW catzoc > 6 | 0 | - | - |

Point 4, values of newly filled cells (dm): 0: 35,258 | 1-9: 14,336 | 10-20: 5,192 | 21-45: 17,458 |
46-100: 770,030 | 101-250: 22,336 | 251: 0.
Catzoc of the filled cells in NEW: 4: 824,178; 5: 10,296; 0: 30,136 (all with depth 0, i.e. land or blocked).
Top 5 fill tiles (lon, lat of tile centre; cells):
(-77.4207, 22.6444) 6,412; (-77.4207, 22.6647) 5,576; (-77.1570, 22.6444) 5,232;
(-77.4207, 22.6242) 5,076; (-77.4207, 22.6039) 4,984. These are tiles x=4668 y=7132-7135 and x=4680 y=7133.

Point 6, shallowing detail:
- Median decrease is 3 dm. Decrease bins: 1: 721,944 | 2-3: 150,442,001 | 4-10: 80,720,044 |
  11-50: 14,512,200 | >50: 292,040.
- By OLD value: 0-9: 5.61 M | 10-20: 11.47 M | 21-45: 71.36 M | 46-100: 151.78 M | 101-250: 6.46 M | 251: 0.
- 975,604 cells (72.53 km2) went from a positive depth to 0 (blocked).
- Cells passable in OLD but not in NEW, by draft: 1.5 m: 4,728,436 (352.15 km2); 2.0 m: 5,985,744
  (446.23 km2); 3.0 m: 13,865,370 (1,038.17 km2).
- km2 by latitude band (rounded deg): 23: 7,801 | 24: 2,192 | 25: 2,659 | 26: 3,159 | 27: 2,827.

Point 7, catzoc on changed cells:
- Shoaled cells (OLD cz -> NEW cz): 4->4 235,044,061; 5->5 11,528,756; 4->5 7,476; 4->0 80,880;
  5->0 26,576; 0->0 104; 0->4 64; 0->5 312. Every NEW catzoc-0 shoaled cell has NEW depth 0.
- The 480 shoaled cells with OLD catzoc 0 had OLD depths of 1-52 dm (most common pair 1->0, 220 cells).
  OLD has 464 cells at catzoc 0 with depth 1, and a few dozen at other depths. Those cells were
  unlabelled water in OLD.
- Catzoc changed but depth unchanged: 619,132 cells. 4->0: 513,712; 5->0: 79,152 (all at depth 0, so
  land relabelled); 4->5: 25,232; 0->5: 916; 0->4: 120.
- Chart catzoc totals are identical in both archives (catzoc 3: 73,707,956; catzoc 6: 5,102,620). No
  cell with catzoc 1, 2, 3 or 6 changes depth or catzoc.

## Which part of the claim holds, and which does not
- "Never deeper", "no closed route opened", "no chart cell changed": hold exactly (0 cells).
- "Only in satellite-derived cells": holds except for 480 cells (about 0.04 km2) that had OLD catzoc 0
  with a depth value. They got shallower, which is safe.
- "Fills only in former 255 cells": holds. All 864,706 fills, including the NEW-only tile, were 255 in
  OLD or absent from it. 30,136 of them are depth-0 cells labelled catzoc 0 rather than 4/5.
- Not covered by the claim, but material: about 18.6 thousand km2 shallower; 352-1,038 km2 no longer
  passable at 1.5-3.0 m draft; 72.5 km2 newly blocked.

## Not checked
- Whether the NEW depths are correct against truth (charts, soundings). This only compares the archives.
- Whether the widespread shallowing is intended (for example a deliberate conservative offset or a
  datum change) or a regression.
- The z11 tiles (both archives have 618), and whether z11 is consistent with z14 in NEW.
- Router behaviour (how 251 and 255 are used at query time). Archive metadata beyond the compression flag.
- Areas use the tile-centre latitude, not a per-row latitude. Error well under 0.1 %.
