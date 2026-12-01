# 0029 Lake Powell depths: 2017 multibeam floor below the current pool level
Status: ACCEPTED (owner, 2026-12-01)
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
- Floor averaged to a 6 m grid, despiked (5x5 median, 30 m: a median keeps uniform slopes, removes pits) and smoothed (gaussian, 1 px) before contouring; simplified
  2 m; contour pieces under 60 m dropped (sonar speckle: 74 % of pieces, 3 % of length). Area that is dry at the day's
  pool gets no depth.
- Independent check (2026-12-01, a fresh agent that did not see the code, own route on the raw 2 m grid): 2,905 of
  2,927 random wet points (99.25 %) lie in their depth band or within one 6 m cell of it (93.2 % strictly inside);
  contours sit a median 1.2-2.6 m sideways from the raw-grid depth; datum arithmetic and the VDatum offsets confirmed
  (four more points 0.94-1.05 m). It found the first build's 396 ft maximum set by 77 spike pixels near the dam (floor
  otherwise about 350 ft): hence the despike. After it (5x5): deepest band ends at 364 ft; 255.2 km2 wet; 12,983
  contours; layer 8.9 MB.
- Every feature carries `surface_date`; the layer notes give the pool, its date and datum. Deleting the markers
  data/work/canyon-country/.done/terrain.lake_bathy.json and terrain.manifest.json, then
  `python -m gisnav build --region canyon-country --layers terrain`, picks up the newest level (about 15 min).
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
- Smoothing rounds off small features: rocks and pinnacles under about 10 m across can be hidden inside a depth band
  (the check found an 88 m2 rock 51 ft above the pool drawn partly inside the 30-60 ft band). Adjacent bands overlap in
  strips under 1.5 m wide (0.2 % of the area): harmless on screen, area sums double-count slightly.
