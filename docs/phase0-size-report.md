# Phase 0 size report

Reader: the owner, to choose zoom caps and what ships to the phone. Sources of every number: `packs/<region>/manifest.json`
(pack 0.1.4 SF, 0.1.3 GY, built 2026-11-28), `data/work/download-log.jsonl`, `data/work/imagery-sizing.json`, and the
workstream measurements quoted in `docs/phase0-log.md`. MB = 10^6 bytes.

## 1. Pack contents as built (no imagery, no GeoPackages)

| layer | encoding, zooms | south-florida MB | greater-yellowstone MB |
| --- | --- | ---: | ---: |
| marine (S-57) | MVT z3-14 | 31.6 | - |
| land (OSM + agencies) | MVT z4-13, overzoom | 23.4 | 35.1 |
| inland-water | MVT, to z14 | 6.1 | 26.4 |
| contours | MVT (SF 1 ft, GY 40 ft) | 23.0 | 104.0 |
| hillshade | WEBP q80 | 11.5 | 134.9 |
| slope bands | WEBP lossless | - | 78.1 |
| topobathy (biscayne-bay only) | raster-dem | 7.6 | - |
| lake-bathy | MVT | - | 0.5 |
| styles, glyphs, sprites | | 1.5 | 1.5 |
| **pack total** | | **104.8** | **380.5** |

Not shipped by default (opt-in with `GISNAV_OPTIONAL_LAYERS` / `GISNAV_SHIP_FEATURES=1`):

| item | south-florida MB | greater-yellowstone MB |
| --- | ---: | ---: |
| terrain-rgb (WEBP lossless) | 5.2 | 48.3 |
| GeoPackages (marine 78 + land 190 + inland 23 / land 164 + inland 44) | 291 | 208 |

Largest single zoom: marine z14 16.1 MB; GY hillshade z14 92.7 MB, slope z14 50.1 MB, contours z14 58.3 MB.

## 2. Imagery (NAIP, WebP q85, cumulative z10..cap), extrapolated from the sub-boxes

| part | z14 | z15 | z16 | z17 |
| --- | ---: | ---: | ---: | ---: |
| GY land (46,820 km2) | 0.36 GB | 1.4 GB | 5.6 GB | 19 GB |
| SF land, four counties (16,599 km2) | 0.10 GB | 0.39 GB | 1.6 GB | 6.0 GB |
| SF shallow water 0-20 ft (13,301 km2) | 0.01 GB | 0.04 GB | 0.15 GB | 0.62 GB |

Measured basis: teton-jackson 1,569 km2 and biscayne-bay 2,144 km2 built in full to z15; z16/z17 from stratified block
samples (teton 6.9 %, biscayne 19.6 %; CI < 3 % on the sub-box). Region figures assume the sub-box mix of land cover;
the quartile ranges are in docs/decisions/0007 (GY z15: 0.61-1.9 GB). Only ~50 % of the SF shallow mask lies inside any
NAIP footprint, so the shallow layer would be half blank offshore. WebP q75 is 0.63x of every figure (slightly softer).

## 3. Totals per cap

| configuration | south-florida | greater-yellowstone |
| --- | ---: | ---: |
| as built, no imagery | 0.10 GB | 0.38 GB |
| + shallow imagery to z17 | 0.73 GB | - |
| + land imagery to z15 (recommended) | 1.12 GB | 1.78 GB |
| + land imagery to z16 | 2.3 GB | 6.0 GB |
| + land imagery to z17 | 6.7 GB | 19.4 GB |
| GY terrain capped at z13 instead of z14 (no imagery) | - | 0.23 GB (softer at z14+) |

## 4. Recommended caps

Target: **each region pack under 2 GB including imagery**, so a full pack fits comfortably next to other apps on the
phone, copies over home Wi-Fi in a few minutes, and a diff-sync of a changed vector layer is tens of MB. Assumption:
real LAN throughput ~10-30 MB/s (laptop measured 180-580 MB/s on loopback; Wi-Fi not measured).

- Vector layers: as built (marine z14, land z13 + overzoom, contours/inland z14). Marine band 5 starts at z12.
- Terrain: z14 for hillshade, slope and contours (z13 saves 0.15 GB in GY but is visibly softer); terrain-rgb not shipped
  (contours + hillshade cover the use; it is the smallest relief layer in SF at 5.2 MB, so revisit if 3D is wanted).
- Imagery: land to **z15** in both regions; shallow-water imagery in SF to **z17** (Keys flats and channels are what it
  is for); z16 land only for chosen sub-areas later. Encoding WebP q85.
- GeoPackages: laptop and QField only.

Near miss: if a configuration lands within 10 % over 2 GB, cap GY slope at z13 first (saves the 50.1 MB z14 level),
then imagery to WebP q75 (0.63x); do not lower vector caps.

## 5. Encodings compared (before -> after)

- Hillshade: PNG -> WEBP q80 is 5-7x smaller; JPEG q85 is 1.85x the WEBP size and has no transparency.
- Slope: vector polygons 3.3x the size of WEBP-lossless raster.
- Imagery z10-15: JPEG q85 51 / WebP q85 48.5 / WebP q75 32 MB (teton); PNG at z14 alone 67.7 MB.
- Terrain-RGB vs contours: GY 48.3 vs 104.0 MB; SF 5.2 vs 23.0 MB. Contours ship (labelled lines in feet); terrain-RGB
  does not.
- Land vectors max zoom: z14 -> z13 is 43 % smaller (0.86 m grid at z13, <= 1 px to z16).
- Vector tiler: GDAL vs Planetiler within 3 % on size; Planetiler ~8x faster (decision 0002).
- Risk: WebP decode in MapLibre Native iOS is unverified; fallback JPEG (imagery) / PNG (slope) changes sizes by the
  ratios above.

## 6. Downloaded vs kept

Total downloaded in Phase 0: **12.6 GB** (guards: 20 GB per download, 100 GB total; neither reached).

| source | downloaded | kept in packs | notes |
| --- | ---: | ---: | --- |
| NAIP (Planetary Computer) | 8,136 MB | 0 (sizing) | /vsicurl windows; z16/17 sampled |
| USGS 3DEP 1/3" | 2,485 MB | 1,681 MB cached; ~390 MB of tiles | COG windows by land tile |
| OSM Geofabrik (FL, WY, ID, MT) | 991 MB | 74 MB after clip + tag filter | fixed extracts: waste 93 % |
| RIDB bulk export | 252 MB | 102 facilities | national zip only |
| NCEI CUDEM | 239 MB | 124 MB cached | incl. 76 MB comparison sample |
| USGS NHD | 160 MB | in inland-water | GeoJSON not gzipped by server |
| ENC cells + catalog | 32 MB | marine 31.6 MB | per-cell zips |
| fonts, MapLibre, pmtiles JS | 80 MB | 1.2 MB glyphs per pack | |
| agency REST (USFS, NPS, PAD-US, BLM, FWC, SFWMD, eHydro, NWIS) | ~140 MB | in land / inland | bbox queries |
| BlueTopo, 1 m lidar, SIM 2973 | 70 MB | 0 | comparisons |
