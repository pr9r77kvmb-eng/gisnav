# 0007 Imagery zoom caps and encoding
Status: ACCEPTED (owner, 2026-11-28)
Date: 2026-11-28

## Context
Satellite imagery is the largest optional layer. The owner wants the smallest packs at full fidelity. Phase 0 built NAIP
raster PMTiles for two sub-boxes (teton-jackson, biscayne-bay) at max zoom 14, 15, 16 and 17 and measured them. All
numbers below are in `data/work/imagery-sizing.json` (machine readable) and were measured, except where marked as an
estimate. "Not for navigation" applies to every imagery view.

Source: NAIP via the Microsoft Planetary Computer STAC API and COGs (collection `naip`; anonymous SAS token endpoint, no
account, verified). Latest vintage per state: WY 2024 (0.6 m, 63 quads over teton-jackson), FL 2025 (0.3 m, 51 quads over
biscayne-bay). Public domain (USDA FSA).

What was and was not built (important for reading the numbers):
- z10-z15 are complete for each sub-box (read once at z15 resolution).
- z16 and z17 were built for a stratified random sample of z15 blocks (teton 144 blocks = 6.9 % of the box; biscayne 268
  blocks in the pool = 19.6 %), because a full-box read at those zooms would pull about 24 GB (teton) and 22 GB (biscayne)
  from the COGs (measured bytes divided by the sampled fraction). Full-box z16/z17 sizes are stratified estimates (95 % CI under 3 % of the estimate). The z16/z17
  archives in `packs/<region>/tiles/` therefore cover the sampled blocks only.
- Downloaded: teton-jackson 2.73 GB, biscayne-bay 5.22 GB (bytes = ranged-GET spans from curl traces of `/vsicurl/`
  reads; slight over-count). Total about 8.1 GB including small test runs. This exceeds the soft 5 GB target set in the
  workstream brief (hard guards were not reached). The shallow layer cost no extra download (derived from the same
  pixels).

## Measurements

Encoding (SSIM and PSNR of the encoded tile against the unencoded source tile, 24 random tiles per zoom, z14-z17):

| encoding | teton z14-17 SSIM | biscayne z14-17 SSIM | size vs JPEG q85 |
| --- | --- | --- | --- |
| JPEG q75 | 0.887-0.918 | 0.912-0.928 | 0.72 |
| JPEG q85 | 0.916-0.934 | 0.933-0.944 | 1.00 |
| WebP q75 | 0.904-0.913 | 0.927-0.937 | 0.61-0.62 |
| WebP q85 | 0.937-0.945 | 0.948-0.956 | 0.91-0.95 |
| PNG (z14 only) | 1.0 | 1.0 | 6.6 (teton) / 7.1 (biscayne) |

Rule used: the smallest encoding whose worst-zoom SSIM is within 0.005 of JPEG q85. Result: WebP q85 on both sub-boxes
(at least as good as JPEG q85 and 5-9 % smaller). WebP q75 is 34 % smaller than WebP q85 and misses the rule by 0.0002
(biscayne) to 0.007 (teton): side-by-side crops (`data/work/*/imagery/compare-*-z{14,17}.png`) show slightly softer
texture, no visible artefacts. Whether that is acceptable is an owner call.

Sub-box sizes, WebP q85 (MB; z16 and z17 are full-box estimates, cumulative over z10..cap):

| sub-box | km2 | z14 | z15 | z16 | z17 |
| --- | --- | --- | --- | --- | --- |
| teton-jackson (all land) | 1569 | 12 | 49 | 196 | 670 |
| biscayne-bay (land 955, water 1188) | 2144 | 7 | 27 | 115 | 439 |
| biscayne-bay shallow layer (0-20 ft, 1048 km2) | 1048 | 1.3 | 3.9 | 16 | 64 |

Per-km2 density (WebP q85, MB per km2 per zoom, z17 includes only that zoom): teton land 0.006 / 0.022 / 0.089 / 0.287
at z14 / z15 / z16 / z17; biscayne land 0.005 / 0.018 / 0.072 / 0.263; biscayne water 0.001 / 0.004 / 0.021 / 0.079;
shallow layer 0.001 / 0.004 / 0.017 / 0.070. Each zoom step costs about 4x (z15 to z16) and about 3.3x (z16 to z17).

## Extrapolation to full regions (WebP q85, GB, cumulative z10..cap)

| region and part | area basis (km2) | z14 | z15 | z16 | z17 |
| --- | --- | --- | --- | --- | --- |
| greater-yellowstone, whole box land | 46 820 (29.9x teton) | 0.36 | 1.37 | 5.6 | 19.0 |
| (range, lightest to heaviest quartile of teton tiles) | | 0.19-0.48 | 0.61-1.9 | 2.3-8.0 | 7.8-28 |
| south-florida land, four counties | 16 599 (17.4x biscayne land) | 0.10 | 0.39 | 1.6 | 6.0 |
| (range) | | 0.05-0.14 | 0.19-0.55 | 0.82-2.2 | 3.2-7.8 |
| south-florida shallow water with NAIP pixels | 6 653 of 13 301 | 0.01 | 0.04 | 0.15 | 0.62 |
| (range) | | 0.01-0.04 | 0.01-0.13 | 0.04-0.47 | 0.15-1.8 |
| south-florida imagery total | | 0.11 | 0.43 | 1.75 | 6.6 |

With WebP q75 the same rows are about 0.63x (GY z15 0.9 GB, z16 3.7, z17 12; SF total z15 0.30, z16 1.2, z17 4.5).

Assumptions (each can move a row by tens of percent):
- GY: the teton-jackson sub-box (valley, sage, conifer, alpine rock, a town) stands for the whole box. Yellowstone plateau
  forest and lakes, Wind River rock and Idaho/Montana farmland are not measured. The quartile range is the measured
  spread between the lightest and heaviest quarter of teton tiles. NAIP in ID and MT may be 1 m in some vintages
  (unverified), which would make those parts cheaper.
- SF land: biscayne land tiles (Miami urban and suburban, Key Biscayne, mangrove edge) stand for the four counties.
  Everglades marsh and Big Cypress are smoother than urban, so the mid value is probably high for them; the low column
  is the lightest quartile of biscayne land tiles. 2025 NAIP covers 81 % of the four-county land; the rest exists only in
  2023 or earlier vintages (all land has some vintage). Mixed vintages are acceptable for a planning layer.
- SF shallow: 0-20 ft = ENC depth areas with DRVAL1 below 6.096 m, best usage band per location, minus land, inside
  marine_clip (13 301 km2 over the full box; 1 048 km2 in biscayne-bay). Only 50 % of that area (6 653 km2) lies inside any
  NAIP footprint (any vintage; 47 % for 2025 only): NAIP quads are cut around land, so shelf water away from land (parts
  of the Gulf shelf off Collier and western Monroe, outer Atlantic shelf) has no NAIP. The Dry Tortugas themselves do
  have NAIP items (48 over all vintages). In biscayne-bay the data fraction inside the footprint is 100 % after treating NAIP
  black no-data fill as transparent. The size row applies biscayne's per-km2 density (turbid bay water, little texture)
  to the Keys and Florida Bay; clear reef-tract water has more bottom texture, so use the high row as the cautious figure.
- Densities use the sampled z16/z17 blocks; area-weighted ratio per class, not corrected for coast tiles (class by
  majority land fraction).

## Decision (recommended; final caps after the size report)
Target: the imagery part of a pack stays under about 1.5 GB at the default setting, so a region pack with vector, terrain
and imagery layers stays near 3-4 GB on the phone (the vector and terrain sizes come from the size report; the target is
the owner's call and is unverified against the phone's free space).

1. Encoding: WebP q85 for all imagery layers, unless the owner accepts the softer WebP q75 (saves another 34 %). JPEG q85
   only as a fallback if MapLibre Native on iOS cannot decode WebP (unverified; iOS 14+ decodes WebP in ImageIO, to be
   checked by the iOS workstream).
2. Land imagery: default cap z15 (about 4.8 m per pixel; GY 1.4 GB, SF four-county land 0.4 GB). z16 (GY 5.6 GB, SF 1.6 GB)
   as an optional separate layer per region, offered as an extra download. z17 not recommended (GY 19 GB, SF 6 GB).
   Beyond the cap MapLibre overzooms the last tile.
3. Shallow-water imagery (SF only, layer `imagery-shallow`): cap z17, masked with alpha (WebP), about 0.6 GB (range 0.15-1.8
   GB) because reading sand bars and channels in the Keys needs the detail; it is small because only 6 653 km2 has
   pixels and open shallow water compresses well. Needs WebP (or PNG) for the alpha channel; JPEG cannot carry the mask.
4. Imagery layers are `optional: true` in the manifest and off by default in the style.
5. Do not store empty tiles: tiles with no NAIP pixels (black no-data) or outside the shallow mask are absent.

## Alternatives considered
- No imagery: smallest, but loses the reason for the shallow layer in the Keys and the check on trail and shore
  conditions in GY.
- z16 or z17 for all land: 4x and 14x the z15 size for GY; fails the 1.5 GB target by a wide margin.
- JPEG q85: widely supported, about 5 % larger than WebP q85 and no alpha, so the shallow layer would need a second
  mask mechanism.
- PNG: 6.6x JPEG at z14; rejected.
- Download imagery per trip area (on demand, not in the pack): would keep packs small; deferred to Phase 1, needs a tile
  sub-region selector in the app.
- Free offshore shallow-water source for the 50 % of the shallow mask with no NAIP (for example a Sentinel-2 composite,
  10 m, roughly z14): not evaluated here; unverified.

## Consequences
- GY full-region z15 imagery is the largest single raster after hillshade; GY z16 is only reasonable as an opt-in.
- The shallow layer covers about half of the 0-20 ft mask in the real region; the other half stays blank. The style
  should say so (no imagery is not the same as no water).
- Sizes for z16/z17 rest on a 7-20 % block sample (CI under 3 %, but only for the measured land covers); re-measure on a
  second GY area (Yellowstone plateau) and an Everglades block if z16 is ever adopted.
- Mixed NAIP vintages (2025, 2023, older) appear within one region; edition dates are in the manifest source entry
  (latest only).

## Owner ruling (2026-11-28)
Accepted: land z15, shallow z17, WebP q85. Condition: build full-region imagery only after the native app shows
WebP raster tiles decoding on the iPhone (risk 2 in docs/phase0-report.md); if not, switch encodings before building.
Condition met 2026-11-29: WebP raster tiles (imagery-shallow, alpha) render in the native app on iPhone 17 Pro Max,
iOS 27.2.1. Full-region imagery can be built at these caps.
