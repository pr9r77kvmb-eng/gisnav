# Phase 3: candidate region packs

Reader: the owner, for what each later phase builds. Current state, overwritten as phases move.

## Choice (owner, 2026-11-30)
- Phase 3: build option 1b (canyon-country) and option 4 (sierra-tahoe); decisions 0028 and 0029.
  Built 2026-12-01: canyon-country 0.1.5 (1,392 MB), sierra-tahoe 0.1.2 (1,498 MB); state and open issues in
  docs/archive/handoffs/handoff-phase3.md.
- Phase 4 (owner, 2026-12-01): no new region. USGS-topo vegetation and land-cover symbols for inland hiking (woodland
  tint, scrub, orchard, vineyard, marsh/swamp, wooded marsh, density); brief in docs/archive/handoffs/handoff-phase4.md.
  Done 2026-12-01 on branch `phase4` (decision 0030, PROPOSED): vegetation layer built for the four US land packs.
  Packs now: greater-yellowstone 0.1.14, canyon-country 0.1.10, sierra-tahoe 0.1.6, south-florida 0.1.23 (rebuilt
  2026-12-01 after the owner's UI and pipeline changes); see docs/archive/handoffs/handoff-phase5.md.
- Phase 5: option 3, salish-cascades (Puget Sound, San Juans, Olympic, North Cascades, Rainier). First land + marine
  mountain pack; needs a coastal mask for a US region (0023's osm-coastline mask is the starting point) and clipping of
  Canadian waters; NOAA ENC and tides as in SF.
- Phase 6: option 2, arrowhead-quetico (Boundary Waters, Quetico, Voyageurs, Isle Royale, Lake Superior north shore).
  First Canadian ground: NRCan HRDEM/CDEM, CPCAD, Ontario bathymetry lines, Sentinel-2 imagery on the Ontario side;
  lake imagery volume must be sized first (thousands of lakes); MN DNR bathymetry licence and BWCA coverage unchecked.
  Variant 2b (US side only) is the fallback if the Canadian sources do not hold up.

## Options as sized on 2026-11-30
Reference size: greater-yellowstone box 46,820 km2, pack 0.1.11
998 MB (380 MB without imagery-lakes). Box areas below are geodesic (pyproj, WGS84).

## What any new region needed first (done: decision 0028, template regions)
Region gating was hard-coded: terrain steps `{GY, SF}` (src/gisnav/terrain/__init__.py), imagery.water
regions set and ZMAX/params dict (src/gisnav/imagery/water.py), AGENCY_REGIONS/MASK_REGIONS
(src/gisnav/land/__init__.py), per-source `regions:`/`states:` lists (config/land.yaml, config/inland.yaml),
terrain.yaml per-region block. Step 0 of any Phase 3 build: drive these from regions.yaml (backward compatible;
SF, GY, Bahamas packs unchanged, verified by rebuilding nothing and diffing manifests' layer lists).

## Options

| # | Pack | Box (W,S,E,N) | km2 | x GY | Character vs GY | New coverage | Unattended risk |
| --- | --- | --- | ---: | ---: | --- | --- | --- |
| 1 | canyon-country (UT/AZ) | -112.3, 36.8, -109.4, 39.0 | 62,277 | 1.33 | desert, slickrock, BLM land | Lake Powell 2 m multibeam bathymetry (USGS/USBR 2017, CC0, doi:10.5066/P90BU2VS); slope bands on canyon walls | low: all sources already in the pipeline |
| 1b | variant + Zion, Grand Canyon N. Rim | -113.2, 36.2, -109.4, 38.9 | 100,613 | 2.15 | as 1 | + Colorado River miles and rapids (USGS GCMRC, doi:10.5066/P9IRL3GV, not opened) | low-medium (size) |
| 2 | arrowhead-quetico (MN/ON) | -93.5, 46.7, -88.4, 48.9 | 93,410 | 2.00 | lake-and-portage canoe country, low relief | Lake Superior NOAA ENC (MN 1:90k cells, MI cells around Isle Royale); MN DNR bathymetry (~1,900 lakes, BWCA coverage unverified, DNR copyright: personal use); first Canadian ground (Quetico) | high (Ontario sources new; imagery volume) |
| 2b | variant US side only | -93.5, 46.7, -89.4, 48.3 | 54,935 | 1.17 | as 2 | as 2 minus Quetico and Isle Royale | medium (imagery volume) |
| 3 | salish-cascades (WA) | -124.8, 46.7, -120.6, 49.0 | 80,356 | 1.72 | coast + glaciated volcanoes, rainforest | first land+marine mountain pack: NOAA ENC Puget Sound / Haro / Rosario 1:45k, tides; Olympic, North Cascades, Rainier, Baker | medium (mask for a coastal mountain region; Canadian waters clipped) |
| 4 | sierra-tahoe (CA/NV) | -120.3, 36.3, -118.0, 39.3 | 67,440 | 1.44 | high granite alpine (closest to GY) | Lake Tahoe NOAA ENC (4 cells, 1:45k): first chart on an inland lake; Yosemite, JMT, Sequoia-Kings, Mammoth | low |
| 5 | canadian-rockies (AB/BC) | -119.2, 50.6, -115.0, 53.3 | 86,710 | 1.86 | glaciers, icefields, avalanche terrain | all-Canadian stack: NRCan HRDEM/CDEM (STAC COG, OGL-Canada), CPCAD, Parks Canada Trails, Geofabrik AB+BC, Sentinel-2 only | high (5+ new source adapters; campsites gap) |

Also considered, not shortlisted: Adirondacks + Champlain (53,463 km2; Champlain ENC is only Burlington Harbor,
no published Adirondack lake bathymetry found); Glacier-Waterton-Bob Marshall (alpine, too like GY); Great Smokies
(about 33,000 km2 natural box, small).

## Evidence and what is unverified
- ENC cells: data/raw/noaa-enc/ENCProdCat.xml (2026-11-28), non-cancelled cells by name: Lake Tahoe US4CA2FR/FS/GR,
  US4NV1QA; Lake Mead 6 cells; Haro Strait US4WA1JH, Rosario US4WA1JI; MN north shore US4MN1*; no Lake Powell cell.
- NAIP newest at one point per state (Planetary Computer STAC): UT 2024 0.6 m, AZ 2025 0.6 m, MN 2025 0.6 m,
  WA 2023 0.6 m, CA 2024 0.6 m. Not checked state-wide.
- Canada: HRDEM/CDEM COGs on datacube.services.geo.ca STAC (OGL-Canada 2.0); HRDEM coverage of options 2 and 5 not
  checked. No Parks Canada campsite dataset found. Ontario imagery is WMS or order form, so Sentinel-2 baseline.
- American Whitewater data: terms forbid harvesting; not usable.
- Pack sizes are scaled from GY by area and are estimates, +-40 %.
