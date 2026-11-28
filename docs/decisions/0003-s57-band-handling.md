# 0003 S-57 usage bands: one band per location per zoom range
Status: PROPOSED
Date: 2026-11-28

## Context
NOAA ENC cells come in usage bands 1-6 (3rd character of the cell name; overview to berthing). Cells of different
bands overlap, so drawing all of them double-draws coastlines, depth areas, soundings and aids. The owner rules
require the best band per zoom range with no double drawing, while isolated dangers stay visible at every zoom.
South Florida has 176 active cells: band 1: 1, band 2: 2, band 3: 8, band 4: 55, band 5: 110, band 6: none.

## Decision
- Band-zoom map (MapLibre zoom, `src/gisnav/config/marine.yaml`): band 1 z0-6, band 2 z7-8, band 3 z9-10,
  band 4 z11-12, band 5 z13-14 (tiles stop at z14; MapLibre overzooms), band 6 z15-16 (none here).
  At lat 25 the display scale is about 1:2M at z7, 1:495k at z9, 1:124k at z11, 1:31k at z13 (0.28 mm pixel).
- At each zoom range every location shows exactly one band: the highest preferred band whose M_COVR (CATCOV=1)
  covers it, else the nearest finer band that does. Lower-priority bands are clipped to outside the coverage of
  every band ranked before them, so the drawn areas are disjoint by construction.
- Isolated dangers (WRECKS, OBSTRN, UWTROC) ignore the band map: at every zoom (z3-z14) they come from the finest
  band at each location, so a rock charted only in a harbour cell still shows at overview zooms. Still one band per
  location, so no duplicates. The style draws them with allow-overlap and no maxzoom, small at overview zooms.
- Soundings are not thinned in the data. Each zoom carries every sounding of the band shown there (bands are
  compiled for their scale). The style places shoaler soundings first (`symbol-sort-key` = depth), so label
  collisions can hide only deeper soundings.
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
- Some band-4 cells carry little detail where band-5 cells exist (e.g. northern Biscayne Bay at z11-12: one
  0-6 ft depth area and few soundings) until z13 switches to band 5.
- Depth shading uses DRVAL1 (the shoal end of each depth area), so a 0-6 ft area shades as 0-3 ft: conservative.
- marine.pmtiles for south-florida, 2026-11-28 build: about 30 MB, of which z14 is about half (sizes per zoom in
  `data/work/south-florida/marine/sizes.json`).
