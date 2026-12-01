# 0029 Lake Powell depths: 2017 multibeam floor below the current pool level
Status: PROPOSED
Date: 2026-11-30

## Context
Lake Powell is the main boating water in canyon-country. The USGS and Bureau of Reclamation surveyed its floor with
multibeam sonar in October-November 2017 (Field Activity 2017-049-FA; 2 m GeoTIFF, lake-floor elevation in metres
NAVD88, 331 km2 of floor along the main channels; doi:10.5066/P90BU2VS; public domain). The pool level moves tens of
feet from year to year, so a depth is only true for one level. Reclamation reports the pool elevation daily in feet
on its own datum (NGVD29).

## Decision
- The `lake-bathy` layer (the same layer and style as Yellowstone Lake) for canyon-country holds depth areas and
  10 ft depth contours (50 ft index) computed as depth = pool level - floor, for the pool level on the day the pack is
  built. Bands: the five depth_bands.yaml bands (0-3, 3-6, 6-12, 12-30, 30+ ft) plus finer splits below 30 ft
  (60, 100, 150, 200, 300, 400, 500 ft) that shade as 30+.
- Pool level: USBR RISE item 508 (Lake Powell daily elevation, ft NGVD29), the latest value; moved to NAVD88 by
  +0.96 m. NGS VDatum (VERTCON) NGVD29 -> NAVD88: 0.885 m at Glen Canyon Dam, 1.023 m near Bullfrog, 0.983 m at
  37.6 N 110.6 W; 0.96 m is within 0.08 m of each (0.25 ft, well under the 10 ft contour step).
- Floor averaged to a 6 m grid and smoothed (gaussian, 1 px) before contouring; simplified 2 m. Area that is dry at the
  day's pool gets no depth.
- Every feature carries `surface_date`; the layer notes give the pool, its date and datum. Rebuilding the pack
  (terrain.lake_bathy with --force) picks up the newest level.
- Water class in the inland-water layer: Lake Powell is "surveyed" through lake-coverage.json.

## Alternatives considered
- Depths below full pool (3,700 ft): about 160 ft too deep at the November 2026 level (3,541 ft): misleading.
- Floor-elevation contours only (no depth): correct at every level but needs mental arithmetic on the water.
- A per-point datum offset: the 0.14 m spread along the lake does not change any contour at a 10 ft step.

## Consequences
- Depths are as good as the 2017 survey: sediment has built up since then near the Colorado, San Juan and Escalante
  inflows, so the upper arms read deeper than they now are. Areas outside the multibeam swaths (side canyons, the
  flats exposed since 2017) have no depth data.
- The pack must be rebuilt to follow the pool; the depth at a given level is the value at build date only.
