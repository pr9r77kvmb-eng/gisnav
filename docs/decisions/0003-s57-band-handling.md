# 0003 S-57 usage bands: one band per location per zoom range
Status: ACCEPTED (owner, 2026-11-28)
Date: 2026-11-28

## Context
NOAA ENC cells come in usage bands 1-6 (3rd character of the cell name; overview to berthing). Cells of different
bands overlap, so drawing all of them double-draws coastlines, depth areas, soundings and aids. The owner rules
require the best band per zoom range with no double drawing, while isolated dangers stay visible at every zoom.
South Florida has 176 active cells: band 1: 1, band 2: 2, band 3: 8, band 4: 55, band 5: 110, band 6: none.

## Decision
- Band-zoom map (MapLibre zoom, `src/gisnav/config/marine.yaml`): band 1 z0-6, band 2 z7-8, band 3 z9-10,
  band 4 z11, band 5 z12-14 (tiles stop at z14; MapLibre overzooms), band 6 z15-16 (none here).
  At lat 25 the display scale is about 1:2M at z7, 1:495k at z9, 1:124k at z11, 1:62k at z12, 1:31k at z13
  (0.28 mm pixel). Band 5 starts at z12 because band-4 cells are sparse where band-5 cells exist; measured cost:
  z12 3.83 MB -> 5.20 MB (x1.36), whole archive 29.9 -> 31.6 MB.
- At each zoom range every location shows exactly one band: the highest preferred band whose M_COVR (CATCOV=1)
  covers it, else the nearest finer band that does. Lower-priority bands are clipped to outside the coverage of
  every band ranked before them, so the drawn areas are disjoint by construction.
- Isolated dangers (WRECKS, OBSTRN, UWTROC) ignore the band map: at every zoom (z3-z14) they come from the finest
  band at each location, so a rock charted only in a harbour cell still shows at overview zooms. Still one band per
  location, so no duplicates. The style draws them with allow-overlap and no maxzoom, small at overview zooms.
  Seam rule: the clip gives a location to the finest band whose coverage covers it, so a point exactly on the edge
  between two finer cells is "covered" by the finer band even if neither finer cell charts it (south-florida: one
  WRECKS of US4FL2AI at -80.144444 25.65, on the US5FL5MO / US5MIABC seam, was missing at every zoom). A point
  hazard dropped by the clip comes back from its own band when no finer cell contains it in its interior and no
  kept hazard of the same class lies within 10 m (`bands.seam_hazards`).
- Coarse-band-only hazards: a hazard strictly inside a finer cell's coverage is not shown even where the finer cell
  charts nothing near it; the finer cell is authoritative (as in ECDIS, which shows the larger-scale cell's
  objects only). South-florida: 321 such hazards (146 OBSTRN, 113 WRECKS, 62 UWTROC; band 1: 26, 2: 44, 3: 118,
  4: 133) have no finer-band hazard within 100 m; the nearest finer hazard is a median 337 m away (80 are over
  1 km), i.e. mostly generalised or superseded positions. Not drawn, by design.
- Hazard test (`tests/test_marine.py::test_hazards_from_raw_cells_present_at_zoom`, slow): reads WRECKS / OBSTRN /
  UWTROC straight from the raw .000 cells with OGR, keeps those not strictly inside a finer cell's M_COVR
  CATCOV=1, merges within 30 m, and requires 100 % present in the tiles at z4, 6, 8, 10, 12, 14 (same class,
  within max(50 m, 2 tile units), tile coordinates decoded in Web Mercator; decoding them linearly in latitude
  is off by ~160 m at z8 and gives false misses).
- Soundings are not thinned in the data. Each zoom carries every sounding of the band shown there (bands are
  compiled for their scale). The style places shoaler soundings first (`symbol-sort-key` = depth) and drying heights
  before ordinary soundings (layer above), so sounding-vs-sounding collisions hide only deeper soundings. Labels drawn
  above the soundings (names, light and aid labels) can still displace soundings of any depth; hazard, aid and
  light SYMBOLS never collide (allow-overlap, ignore-placement). Depths in feet snap to the whole foot when within
  0.17 ft (NOAA stores charted 30 ft as 9.1 m = 29.86 ft); this can show up to 0.17 ft deeper than the metric value.
- Tiling: one OGR layer per (object class, zoom range) in a GeoPackage, written to one PMTiles archive with GDAL's
  PMTiles driver, using `CONF` `target_name` to merge them into one MVT layer per object class with per-layer
  minzoom/maxzoom. MAX_SIZE/MAX_FEATURES are raised so the writer never drops features in dense tiles.
- Overscale: `m_covr` carries `ovz`, the first zoom at which the display scale is larger than the cell's
  compilation scale; the style hatches it from that zoom.

## Alternatives considered
- Draw all bands, let higher bands paint over lower: double-draws soundings, aids and labels. Rejected.
- Pick bands by compilation scale per zoom (ECDIS "not overscaled" rule) instead of fixed band ranges: equivalent
  here except band 4 cells of 1:90k vs 1:45k; fixed ranges are simpler to test and explain.
- Tippecanoe: needs WSL2 (admin + reboot). GDAL 3.13 expresses per-zoom layers directly. Not needed.
- Thinning soundings by grid (shoalest per cell): smaller tiles, but risk of dropping a shoal sounding next to a
  hazard; the size gain was not needed (see sizes below).

## Consequences
- Visible seams where the band changes (different generalisation on either side of a cell edge), as on paper charts.
- Some band-4 cells carry little detail where band-5 cells exist (e.g. northern Biscayne Bay at z11: one
  0-6 ft depth area and few soundings) until z12 switches to band 5.
- Depth shading uses DRVAL1 (the shoal end of each depth area), so a 0-6 ft area shades as 0-3 ft: conservative.
- marine.pmtiles for south-florida, 2026-11-28 build: 31.6 MB, of which z14 is 16.1 MB (sizes per zoom in
  `data/work/south-florida/marine/sizes.json`).
- features/marine.gpkg (pack): finest band, tile attributes, geometry simplified ~0.5 m and snapped to 1e-6 deg:
  81 MB; the full-attribute, full-precision copy stays on the laptop (`data/work/<region>/marine/marine-full.gpkg`,
  101 MB). Size is geometry-bound (depth areas 22 MB, contours 10 MB).

## Follow-ups noted at acceptance (2026-11-28, not decided)
- Phase 4: consider a rule that text labels never displace soundings shoaler than about 6 ft.
- Feet snapping can show up to 0.17 ft deeper than the stored metric depth; chart convention rounds shoaler. Revisit in Phase 4.
