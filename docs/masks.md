# Land / water masks and seam rules

Readers: every workstream that clips a layer. Code: `src/gisnav/mask.py` (bahamas: `coastmask.py`, `coastline.py`,
`depthmask.py`); decisions: `docs/decisions/0008-land-water-mask.md`, bahamas `0023-mask-without-enc.md` (PROPOSED).
Output: `data/work/<region>/mask/mask.gpkg` (EPSG:4326, polygons, attribute `kind`) and `mask-stats.json` beside it.

## Layers

| layer | south-florida | greater-yellowstone | bahamas (no ENC) |
| --- | --- | --- | --- |
| `land` | ENC `LNDARE` areas, largest-scale band at each location, minus `inland_water` (Keys and Dry Tortugas islands included) | region box | OSM `natural=coastline` rings (land left of the way), minus `inland_water` |
| `marine` | ENC data coverage (`M_COVR` CATCOV=1) in the box, minus `land` and `inland_water` | empty | Geofabrik extract polygon (bahamas.poly: keeps Florida and Cuba out) inside the box, minus coastline land |
| `inland_water` | first pass: ENC `LAKARE`/`RIVERS`/`CANALS` areas lying on land and not covered by `DEPARE`/`DRGARE` (147 km2). Workstream D adds NHD/OSM water | empty (D fills it from NHD) | OSM `natural=water` / `water=*` polygons whose interior point is on coastline land (706 km2) |
| `seam` | see below | empty | OSM tidal wetlands (mangrove, tidalflat, saltmarsh, marsh, swamp, saltern) + `coast_band_200m` |
| `land_clip` | (`land` + `inland_water`) inside Collier, Broward, Miami-Dade, Monroe (TIGERweb counties), buffered 200 m, cut to the box | region box | (`land` + `inland_water`) + 200 m |
| `marine_clip` | `marine` buffered 200 m, cut to the box | empty | `marine` + 200 m, inside the extract polygon |
| `shallow` (bahamas only) | - | - | water at most 18 m deep: GEBCO 2026 bilinear surface contoured at -18 m, cut to `marine` (below) |

"Best band" = for every location the highest usage band (3rd character of the cell name) whose `M_COVR` covers it.
Buffers are computed in EPSG:5070 (metres). The whole south-florida box has ENC coverage (bands 3-5 everywhere).

## Bahamas: OSM land and the 18 m depth layer (2026-11-30 build)

- Inputs: Geofabrik `bahamas-261129.osm.pbf` and `bahamas.poly`; GEBCO 2026 15 arc-sec grid and TID (subset in
  data/raw/gebco/, public domain, cite "GEBCO Compilation Group (2026) GEBCO 2026 Grid"). Areas in the region's Albers
  CRS (rules.metric_crs).
- Coastline: 15,459 ways merge into 14,700 closed rings, all counter-clockwise (land), none nested, no open chains.
  Coastline land 12,122 km2; minus 706 km2 inland water = `land` 11,417 km2. Published land area of the Bahamas is
  about 10,010 km2 (CIA World Factbook); OSM counts interior swamp and mangrove as land, hence about +14 %.
- `shallow` = 117,285 km2 in 463 polygons. Over the banks 98.8 % of the mask's sampled cells are GEBCO TID 16
  ("optical", satellite-derived depths), 0.8 % TID 40 (predicted). Method choice and alternatives:
  data/work/bahamas/research/depth-sources.md.
- Depth model: the GEBCO grid, bilinear between cell centres. Contouring the raw 450 m cells put 35 of 20,000 check
  points below 18 m by bilinear (one at 107 m, a cell with a wall corner), so the grid is first resampled
  bilinearly to 1/8 cell (~55 m), then contoured. Check after the fix: 0 of 20,000 random points deeper than 18 m by
  the bilinear model (deepest -18.0 m); 35 points sit in a 450 m cell whose own value is deeper (the cell-value model).
- No widening past the 18 m line (owner rule). The research suggests one cell (~450 m) of padding: open question.
- Error band (research E, S2 bank edge against the GEBCO 18 m line): 53-156 m on 4 steep walls, so about +/-250 m on
  walls; about 690 m on a 16-20 m terrace at Cay Sal west, so up to 1-2 km on gentle slopes and terraces. Vertical
  accuracy of the optical depths is not published (generic Sentinel-2 SDB: 0.5-2.6 m near 15-20 m).
- Spot check, 10 random mask points, GEBCO vs ETOPO 2022 vs a Sentinel-2 chip (data/work/bahamas/mask/
  spotcheck.json, spotcheck-s2.png): 6 agree in all three; 2 where ETOPO says 27 m and 18.1 m show bottom features
  in Sentinel-2, so GEBCO is right (ETOPO's 18 m line is kilometres off here); 2 doubtful: a Cat Island wall point
  whose chip centre is in deep water (inside the wall band), and a dark south Great Bahama Bank point (GEBCO 9 m,
  ETOPO 26 m, Sentinel-2 dark navy: deep or very dark bottom).

## Rules for clipping

- Land layers (hillshade, contours, OSM, agency data) clip to `land_clip`. They may extend 200 m over water.
- Marine layers clip to `marine_clip`. The marine group itself is clipped to the region box only: its land area
  (`lndare`) is the chart's own land and is drawn under the land layers.
- Inland-water layers clip to `inland_water` plus their own buffer. Where `marine` covers a water body (ICW, Miami
  River, charted Everglades routes) the chart wins; inland layers only add what the chart lacks.
- Imagery-shallow and bathymetry never draw on `land` beyond the 200 m seam; hillshade/contours never on `marine`
  beyond it.

## Seam zones (both layer sets may draw here)

`seam` polygons, `kind`:
- `intertidal`: DEPARE with DRVAL1 < 0 (drying), best band.
- `florida_bay_mud`: DEPARE with DRVAL2 <= 0.6 m (2 ft) inside a hand-drawn Florida Bay polygon (`mask.FLORIDA_BAY`).
- `mangrove`: VEGATN with CATVEG 7.
- `marsh_swamp`: LNDRGN with CATLND 1, 2, 3, 12 (fen, marsh, moor/bog, swamp).
- `coast_band_200m`: 200 m either side of the land/marine boundary.

Seam zones overlap each other and overlap `land` or `marine`; they are a permission, not a fourth class.
`land`, `marine` and `inland_water` do not overlap.

## Checks (2026-11-28 build)

- ENC land inside the four counties: 15,511 km2. Census TIGER AREALAND for the four whole counties: 15,755 km2
  (-1.6 %); about 609 km2 of Collier lies north of the box, so the like-for-like difference is about +2.4 %.
  Census 1:500k cartographic counties cut to the box: 16,780 km2 (-7.6 %; that file is generalised and counts
  mangrove islands and Florida Bay keys as solid land). Per county numbers: `mask-stats.json` -> `crosscheck`.
- Fort Jefferson, Loggerhead Key, Key West, Naples are in `land`; Biscayne Bay and Florida Bay points in `marine`.
- must_contain places: `data/work/must_contain.json` (OSM Nominatim); all 11 inside their boxes.
