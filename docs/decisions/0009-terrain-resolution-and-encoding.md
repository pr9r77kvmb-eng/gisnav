# 0009 Terrain resolution and encoding
Status: ACCEPTED (owner, 2026-11-28)
Date: 2026-11-28

## Context
Terrain layers (hillshade, contours, terrain-RGB, slope bands, topobathy, lake bathymetry) are a large share of a
region pack. The owner priority is the smallest pack at full fidelity. Rasters are written by our own tiler
(GDAL 3.13's PMTiles driver writes vector only) and vectors by GDAL's MVT/PMTiles writer (no Tippecanoe on Windows
without WSL2). Every number below was measured on 2026-11-28; files and scripts are named so it can be re-run.

## Decision

### DEM source and resolution per zoom
- Land: USGS 3DEP 1/3 arc-second COGs (about 10 m: 7.4 m E-W x 10.3 m N-S at 44 N), read with GDAL /vsicurl/
  windows. One crop per 1x1 degree tile, cut to the box plus 0.02 deg (GY) or to the land_clip mask plus 0.01 deg (SF).
- Every product is computed on a "zoom grid": EPSG:3857 rasters aligned to the XYZ tile grid, 256 px per tile, one per
  zoom. z14 grid (9.55 m Web Mercator, 6.9 m ground at 44 N) = cubic resampling of the 1/3" mosaic, about native.
  Each lower zoom = 2x area average of the zoom above (no aliasing, hillshade computed per zoom so low zooms are not
  blurred shadows of z14).
- Hillshade, slope and terrain-RGB compute their gradients on the zoom grid with the true ground spacing
  res(z) * cos(lat) per row (Web Mercator is conformal), so slope angles are not inflated by the projection
  (unit test: a 32 deg plane reads 32.0 +- 0.05 deg).
- Contours: z12-14 are traced on the DEM of the same zoom grid, z9-11 (index only in GY) on the next finer grid;
  the DEM is gaussian-smoothed (sigma 1.5 px), the lines simplified at 0.5 px of the tile zoom and thinned (closed
  rings shorter than 8 px and open lines shorter than 3 px at that zoom are dropped, before clipping). Tracing z12-14
  one zoom finer with sigma 1 was measured on teton-jackson: 3.67 MB vs 3.21 MB, no visible difference in a z13
  render (data/work/greater-yellowstone/terrain/pilot/contour_variants_z13.png); full GY 112.0 -> 104.0 MB.
- 1 m lidar (teton-jackson): it exists there (WY_GrandTetonNP_D22, 2025; WY_North_Converse_2020; Elk Refuge 2014).
  On a 3 x 3 km window under Teewinot, z14 hillshade from 1 m and from 1/3" are the same size (42 vs 44 kB, 6 tiles)
  and look alike; the 1 m data only shows more at z15+ (trails, stream banks, moraines), where it costs 1.4x (z15) and
  2.9x (z16) the bytes of upsampled 1/3". Not used by default; candidate for an optional z15-16 sub-box add-on.
- Topobathy (SF): NCEI CUDEM 1/9 arc-second (about 3.4 m), read at 6.9 m through the COG overview. Picked over NOAA
  BlueTopo: on one coastal window (Coconut Grove / Key Biscayne) CUDEM had values on 100% of land and water samples,
  BlueTopo on 22% of land (it is a bathymetry product) at 4 m. Coverage for the full region: CUDEM 1/9" covers
  Biscayne Bay and the Keys (Key Largo, Marathon, Key West) but not the Dry Tortugas; BlueTopo covers all three
  (bathymetry only, 4-16 m). A full-region topobathy would need CUDEM plus BlueTopo for the Dry Tortugas.

### Zoom caps
- Hillshade z8-14 (GY and SF). z13 upsampled to z14 is visibly blurrier than z14 in the Tetons (RMSE 13 grey levels);
  z14 costs 92.7 of 134.9 MB in GY. Cap at z13 if size matters more: GY hillshade becomes 42.2 MB.
- Slope z10-14 (GY), computed on the z14 grid; lower zooms keep the steepest band of each 2x2 block (max), so a
  narrow 35-45 deg chute never disappears when zoomed out.
- Contours z9-14 with overzoom past 14 (GY: 200 ft index only below z12; SF 1 ft: 5 ft index only below z13).
- Terrain-RGB z8-12, optional layer (see below). Topobathy (biscayne-bay) z8-14.

### Encodings (measured on teton-jackson and biscayne-bay sub-boxes, z10/z12/z14)
- Hillshade: WEBP lossy q80, grey (alpha only where needed: SF land mask, data edges). See the table below. At the
  style's 0.4-0.5 opacity the q80 error (RMSE 2.0-3.5 of 255) is invisible next to lossless in side-by-side renders.
  JPEG q85 is 1.85x larger at similar error and has no alpha (cannot keep hillshade off SF open water).
- Slope: WEBP lossless of the 4-colour classes (15-28% smaller than 2-bit palette PNG). Vector polygons were measured
  and rejected: 3.3x the raster size at z14 (5.6 MB vs 1.7 MB on teton-jackson) for the same picture.
- Terrain-RGB: Mapbox encoding, WEBP lossless; GY rounded to 1 m (halves the size; contour and hillshade use is
  unaffected at 40 ft), SF and topobathy kept at 0.1 m (1 ft contours, shallow water).
- Contours: MVT extent 1024 (quantisation 0.25 px at z14), 23% smaller than the 4096 default at no visible cost.

Sub-box bytes (data/work/<region>/terrain/encoding-compare-<sub-box>.json; RMSE in grey levels vs lossless):

| teton-jackson | z10 (6 tiles) | z12 (45) | z14 (561) |
| --- | --- | --- | --- |
| hillshade PNG | 263 K | 1567 K | 16193 K |
| hillshade WEBP lossless | 244 K | 1396 K | 13552 K |
| hillshade WEBP q70 | 66 K (4.5) | 280 K (3.6) | 2301 K (2.8) |
| **hillshade WEBP q80** | **81 K (3.5)** | **353 K (2.9)** | **2900 K (2.3)** |
| hillshade WEBP q90 | 118 K (2.0) | 541 K (1.8) | 4524 K (1.5) |
| hillshade JPEG q85 | 113 K (3.2) | 578 K (2.2) | 5367 K (1.4) |
| terrain-RGB 0.1 m PNG / WEBP | 598 / 450 K | 3426 / 2437 K | 25763 / 16217 K |
| terrain-RGB 1 m PNG / **WEBP** | 494 / **320 K** | 2087 / **1384 K** | 11611 / **8123 K** |
| slope PNG (2-bit palette) / **WEBP lossless** | 29 / **21 K** | 225 / **182 K** | 2037 / **1721 K** |
| contours MVT (built layer) | 92 K | 631 K | 2056 K |

| biscayne-bay (land only) | z10 (5) | z12 (34) | z14 (312) |
| --- | --- | --- | --- |
| hillshade PNG / WEBP lossless | 49 / 37 K | 559 / 481 K | 6841 / 6052 K |
| **hillshade WEBP q80** | **4 K (1.5)** | **52 K (2.0)** | **1025 K (2.2)** |
| terrain-RGB 0.1 m PNG / **WEBP** | 92 / **69 K** | 650 / **451 K** | 4500 / **3203 K** |
| contours MVT (1 ft) | 0 K | 59 K | 1902 K |

Full-region results (bytes in the pack, per zoom):

| layer | GY | SF |
| --- | --- | --- |
| hillshade | 134.9 MB: z8-11 3.6, z12 8.7, z13 29.9, z14 92.7 | 11.5 MB: z8-12 0.5, z13 1.9, z14 9.2 |
| contours | 104.0 MB: z9-11 3.3, z12 14.0, z13 28.5, z14 58.3 | 23.0 MB: z11-12 0.6, z13 5.5, z14 16.9 |
| slope | 78.1 MB: z10-11 2.9, z12 6.5, z13 18.6, z14 50.1 | - |
| terrain-RGB (optional) | 48.3 MB: z8-11 15.4, z12 33.0 | 5.2 MB: z8-11 1.5, z12 3.8 |
| topobathy | - | 7.6 MB (biscayne-bay): z8-12 0.8, z13 1.7, z14 5.2 |
| lake-bathy | 0.46 MB | - |
| total | 365.8 MB (317.4 without terrain-RGB) | 47.4 MB |

A z13 cap on hillshade, slope and contours would cut GY to 164.8 MB (with terrain-RGB) at visibly softer z14+.

### Terrain-RGB vs contours-only
MapLibre Native has no client-side contour renderer, so terrain-RGB cannot replace the contour layer on the iPhone;
nor does it beat the raster hillshade for size at equal zoom (teton-jackson z14: 8.1 MB terrain-RGB 1 m WEBP vs
2.9 MB hillshade WEBP q80). It is kept as an optional layer for 3D terrain and on-tap elevation; drop it first if a pack
must shrink.

### Topobathy and land layers
The topobathy layer is continuous by definition. The style draws `topobathy-hillshade` at order 100, after the marine
depth-area fills and before the opaque land fills, so over land it is covered and land relief comes only from the
land-clipped hillshade raster (order 400). Requirement on the marine fragment: its land-area fill must sort after
`topobathy-hillshade` (same order 100, later in the list, or order 101+).

## Alternatives considered
- GDAL MBTiles raster driver + gdaladdo + pmtiles convert: works, but overviews would average hillshade/RGB pixels
  (wrong for terrain-RGB and blurry for hillshade) and gives no per-zoom product control.
- rio-rgbify for terrain-RGB: per-tile reprojection of the source; slower and duplicates our zoom grids.
- Hillshade only to z13: saves 69% of the hillshade bytes; visibly softer at z14+ in steep terrain.
- PNG everywhere: 4-7x the hillshade bytes.
- BlueTopo for topobathy: not continuous over land.

## Consequences
- WEBP decoding is required in the viewer and the app. MapLibre GL JS decodes it in every current browser.
  MapLibre Native iOS relies on the platform image decoders (WEBP since iOS 14); unverified on the owner's
  device. Fallback is a config change in src/gisnav/config/terrain.yaml: hillshade jpg q85 (+85%, GY only; SF needs
  alpha, use png), slope png (+20%), terrain-RGB png (+45%).
- The contours layer dominates vector size; per-zoom traced/simplified layers keep tiles under about 60 kB.
- Hillshade colour/opacity is a style choice (grey raster at 0.4-0.5 opacity); changing the light direction or z-factor
  needs a rebuild of the hillshade layer only.
