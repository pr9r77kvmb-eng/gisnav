# Land / water masks and seam rules

Readers: every workstream that clips a layer. Code: `src/gisnav/mask.py`; decision: `docs/decisions/0008-land-water-mask.md`.
Output: `data/work/<region>/mask/mask.gpkg` (EPSG:4326, polygons, attribute `kind`) and `mask-stats.json` beside it.

## Layers

| layer | south-florida | greater-yellowstone |
| --- | --- | --- |
| `land` | ENC `LNDARE` areas, largest-scale band at each location, minus `inland_water` (Keys and Dry Tortugas islands included) | region box |
| `marine` | ENC data coverage (`M_COVR` CATCOV=1) in the box, minus `land` and `inland_water` | empty |
| `inland_water` | first pass: ENC `LAKARE`/`RIVERS`/`CANALS` areas lying on land and not covered by `DEPARE`/`DRGARE` (147 km2). Workstream D adds NHD/OSM water | empty (D fills it from NHD) |
| `seam` | see below | empty |
| `land_clip` | (`land` + `inland_water`) inside Collier, Broward, Miami-Dade, Monroe (TIGERweb counties), buffered 200 m, cut to the box | region box |
| `marine_clip` | `marine` buffered 200 m, cut to the box | empty |

"Best band" = for every location the highest usage band (3rd character of the cell name) whose `M_COVR` covers it.
Buffers are computed in EPSG:5070 (metres). The whole south-florida box has ENC coverage (bands 3-5 everywhere).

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
