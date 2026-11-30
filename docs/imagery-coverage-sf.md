# South Florida imagery over water under 20 ft: which source covers where

Reader: whoever updates the SF imagery when a newer edition of a source appears (decision 0019, amendment 1).
Current state, overwritten on rebuild. Built 2026-11-30.

![Source by area](imagery-coverage-sf.png)

| Source | Edition | Read at | Area (km2) | Pack layer | Store (data/work/south-florida/imagery/) |
|---|---|---|---|---|---|
| NAIP 2025 (USDA FSA) | FL 2025, 0.3 m, flown to 2025-11-17 | 1.2 m overview, z17 | 6,277 | imagery-shallow | water-south-florida-q90.sqlite |
| NAIP 2021 (USDA FSA) | FL 2021, 0.6 m, Nov 2021 - Jan 2022 | 1.2 m overview, z17 | 314 | imagery-shallow | water-south-florida-naip2021-q90.sqlite |
| NOAA NGS 2019 Florida Keys mosaic (InPort 63292) | 0.3 m, Jan-May 2019 | 1.2 m overview, z17 | 1,528 | imagery-shallow | water-south-florida-noaa2019-q90.sqlite |
| Sentinel-2 L2A (Copernicus) | median of 5-6 scenes per MGRS tile, 2024-02-07 to 2026-08-17 | 10 m, z14 | 5,182 | imagery-shallow-s2 | water-south-florida-s2-q90.sqlite |

Areas are mask areas (EPSG:5070). Priority NAIP 2025 > NAIP 2021 > NOAA 2019 > Sentinel-2: each source covers only
what every higher one leaves. NAIP areas are quad footprints, not pixels; gapfill.holes counts water no store
covers: 0.1 km2 of 13,371 km2 at z14 on 2026-11-30 (68 tiles, mask-edge slivers). Masks: gapfill-masks.gpkg (layers gap0, naip2021, noaa2019, s2). Map and areas: gapfill.coverage_map.

## When a newer edition appears
- New NAIP for Florida: delete naip-footprints-south-florida.geojson, naip-items-south-florida.json and
  gapfill-masks.gpkg; rebuild the NAIP store (water.build_full, detached job, budget guard), then
  gapfill.build_masks, then every fill store and the Sentinel-2 plan/store (the masks shrink; stores built from
  old masks are refused by packaging).
- New NOAA Keys mosaic: change noaa_keys_items in water.py and the citation; rebuild the masks, the noaa2019 and s2
  stores.
- Newer Sentinel-2 scenes: delete s2-scenes-*.json and s2-plan-*.json, run s2.build.
- Then `GISNAV_OPTIONAL_LAYERS=imagery-shallow,imagery-shallow-s2 python -m gisnav build --region south-florida
  --layers imagery` (from src/), and regenerate this file's map with gapfill.coverage_map.
