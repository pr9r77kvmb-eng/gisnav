# 0028 Phase 3 packs: canyon-country and sierra-tahoe as template regions
Status: ACCEPTED (owner, 2026-12-01)
Date: 2026-11-30

## Context
On 2026-11-30 the owner chose two new packs from docs/phase3-options.md: option 1b (canyon country, Moab to Zion and
the Grand Canyon) and option 4 (Sierra Nevada and Lake Tahoe). Option 3 (Salish Sea) is queued as Phase 4 and option 2
(Boundary Waters / Quetico) as Phase 5 (both moved down one on 2026-12-01: Phase 4 became USGS-topo vegetation
symbols, so Salish is Phase 5 and Boundary Waters Phase 6). The packs were to be built overnight without the owner, using the methods
already decided. The pipeline gated every step by hard-coded region ids, so a fourth or fifth region needed code.

## Decision
- A region may name a `template:` region in regions.yaml. It runs the template's steps and falls back to the
  template's per-region settings (terrain.yaml, water imagery ZMAX/BUILDS) unless it has its own. Steps that only make
  sense for one region are `exact` (imagery.download/measure sizing study, imagery.shallow, terrain.topobathy).
  `rules.enable_groups` adds a whole group (sierra-tahoe: marine) except its `exact` steps (marine.depth and
  marine.tides, decision 0027, run only for the regions they list). Existing regions gate exactly as before.
- Both packs use template greater-yellowstone: 3DEP terrain (hillshade z8-14, 40 ft contours with 200 ft index,
  slope bands 27-29/30-34/35-45/46+, terrain-rgb optional), NHD + OSM inland water, OSM + USFS/NPS/BLM/PAD-US/RIDB land
  layers, routing, search, NAIP imagery over lakes >= 0.5 km2 to the source's native zoom, WebP q90 (0017).
- canyon-country box W -113.20, S 36.00, E -109.40, N 38.90 (108,206 km2, 2.3x GY). The options note had S 36.20;
  moved to 36.00 so both Grand Canyon rims (Grand Canyon Village 36.05 N) and the river corridor are inside.
  must_contain: Moab, Springdale, Kanab, Page, Escalante, Torrey, Hanksville, Tropic, Jacob Lake, Tusayan.
- sierra-tahoe box W -120.30, S 36.30, E -118.00, N 39.30 (67,440 km2, 1.44x GY). must_contain: Yosemite Village,
  Mammoth Lakes, South Lake Tahoe, Tahoe City, Bishop, Lone Pine, Lee Vining, Three Rivers (Truckee is just outside).
  Marine group: the four Lake Tahoe NOAA ENC cells US4CA2FR, US4CA2FS, US4CA2GR, US4NV1QA (band 4, 1:45,000) as a
  fixed cell list (as 0026); ENC LNDARE/COALNE left out of the tiles because the land layers draw the shore.
- Lake Powell depths: decision 0029.
- Pre-approved limits for the unattended build (taken as the default; the owner did not answer): NAIP reads up to
  60 GB per pack, pack at most 2 GB. Over 2 GB: imagery at q85 (0017 fallback), then z17 cap; still over: ship without
  imagery and say why.

## Alternatives considered
- Copy-paste the GY branches for each new region id: more code per region, and Phase 4-5 would repeat it.
- A plugin per region: more structure than two packs need.

## Consequences
- A new US land region is now config only (regions.yaml, Geofabrik states, source region lists).
- The packs inherit GY's cartography. Desert canyon walls make the 40 ft contours dense; the size is measured, not
  assumed.
- Not built for these regions: state agency access points (WGFD/IDFG are Wyoming/Idaho only); the Utah, Arizona,
  California and Nevada equivalents are open follow-ups.
