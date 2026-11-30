# 0019 SF shallow-water imagery gap-fill: sources, order and how each area's source is shown
Status: ACCEPTED (owner, 2026-11-30)
Date: 2026-11-30

## Context
0017 (amended) builds SF shallow-water imagery (0-20 ft) at z17 from NAIP 2025. The newest NAIP quads miss
6,988 km2 of the 13,301 km2 shallow mask (D4): the Gulf shelf, most of Florida Bay, the outer Keys reef, the
Marquesas and the Dry Tortugas. The Phase 1 addendum (C) asks for a fill from free public sources (NOAA first, then
USGS, then a 10 m Sentinel-2 composite), the source and vintage recorded per area, and an owner go-ahead before any
download.

Checkpoint (2026-11-29, data/work/south-florida/imagery/gapfill-sources.md; tile indexes of 21 NOAA Digital Coast
sets intersected with the gap):
- NOAA NGS 2019 Florida Keys 4-band mosaic (InPort 63292), 0.3 m, Jan-May 2019: 1,699 km2 with real pixels (24 %;
  measured on each touching tile's smallest overview). Its metadata states no licence: "Access Constraints: None",
  cite as NGS. US federal work, read as public domain (17 U.S.C. 105); owner accepted with the citation (2026-11-30).
- NAIP 2021 Florida (0.6 m, Nov 2021 - Jan 2022), quads the 2025 flight dropped: +124 km2 after the Keys mosaic.
- Small CC0 NOAA strips (Marco Island 2016, Little Marco Pass 2022, Everglades 2014): +112 km2 together.
- NOAA Outer Reef 2016-17 and Western Florida Bay 2023 add nothing (inside the Keys mosaic, or inside NAIP).
- About 4,900 km2 (70 %) is left: only Sentinel-2 (10 m) covers it.
All NOAA sets checked are cloud-optimised GeoTIFFs with full overview pyramids.

Owner (2026-11-30): build the Keys mosaic, NAIP 2021 and Sentinel-2 (about 14 GB of reads, taking total imagery reads
to about 105 GB, past the 100 GB guard: approved).

## Decision
1. Sources, in priority order (a lower one fills only where every higher one has no pixels):
   NAIP 2025 (existing layer) > NAIP 2021 > NOAA NGS 2019 Florida Keys > Sentinel-2 L2A composite.
   The three small NOAA strips are not built (1.6 % of the gap, three more readers; Sentinel-2 covers them at 10 m).
   Order rationale: NAIP 2021 is the same sensor family and colour as the main layer; the Keys mosaic is 0.3 m but
   2019; Sentinel-2 is the coarse last resort.
2. Zoom and quality: NAIP 2021 and the Keys mosaic at z17 from their ~1.2 m overview (as the NAIP 2025 layer),
   WebP q90 with alpha. Sentinel-2 at z14 (9.5 m/px at 25 N; its native 10 m), WebP q90 with alpha; MapLibre
   overzooms above.
3. Sentinel-2 composite: per MGRS tile, the median of the clearest L2A true-colour (TCI) scenes since 2024
   (cloud < 3 %, up to 5 per tile), read only over the remaining gap. The median also damps sun glint and waves.
4. How the source is shown: one layer per source, no new manifest key. `imagery-shallow` (NAIP 2025),
   `imagery-shallow-naip2021`, `imagery-shallow-noaa2019`, `imagery-shallow-s2`; each has its own `sources`, `bounds`,
   `description` (source, GSD, dates, "fills where NAIP 2025 has no pixels") and `notes` (km2 covered). The
   manifest's `sources[]` gains `noaa-ngs-2019-keys` (with the requested citation) and `sentinel-2` (Copernicus
   attribution). The style draws them in reverse priority order inside the Imagery group (Sentinel-2 lowest), all
   off by default, titled by source and year so the layer list says which is which.
5. Masks: each fill's alpha mask is the shallow mask minus the pixel coverage of every higher-priority source, so
   no tile is stored twice.

## Alternatives considered
- A per-area coverage file (GeoJSON of source polygons) referenced from the layer by a new manifest key: exact per
  pixel, but a pack contract change that both apps must read; separate layers give the same answer at the layer
  list's granularity with no contract change. Can be added later if the owner wants a tap answer per pixel.
- One merged layer: simplest for the apps, but loses which source and year an area shows.
- Sentinel-2 only: covers the whole gap but at 10 m where 0.3 m exists for the Keys reef.
- Building the small NOAA strips: +1.6 % at 0.15-0.5 m for three extra source readers.

## Consequences
- About 14 GB of reads; pack growth about 0.3 GB (Keys about 0.25 GB, NAIP 2021 about 0.02 GB, Sentinel-2 about
  14 MB; estimated from the SF pilot density at z17 of 0.15 MB/km2).
- 96 % of the gap gets imagery; colour and sharpness change at the source edges (different sensors and years).
- Sentinel-2 attribution must ship: "Contains modified Copernicus Sentinel data 2024-2026". The legal notice was not
  read in this session; confirm before shipping.
- The water.py block renderer gains a source abstraction (NAIP year, NOAA COG list, Sentinel-2 median); the
  imagery.water step writes four layers for SF.

## Amendment 1 (owner, 2026-11-30): two layers instead of four (ACCEPTED with the record)
The owner asked for fewer layers, with the source of each area recorded in the documentation for later updates.
Replaces item 4 above:
- `imagery-shallow` (z10-17): NAIP 2025, NAIP 2021 and the NOAA 2019 Keys mosaic merged in priority order into one
  layer. Where several stores have a tile (mask edges, z10-14), the higher source keeps its coverage and the lower
  fills only what is left (gapfill.combine). The layer cites `naip` (both years in its edition) and
  `noaa-ngs-2019-keys`; its notes give km2 per source.
- `imagery-shallow-s2` (z10-14): Sentinel-2 stays separate. It stops at z14 and MapLibre overzooms a layer only
  above its own maxzoom; inside a z17 layer its area would be blank at z15-17 unless upsampled tiles were stored
  (very roughly 0.5-1 GB of blurred 10 m imagery, an estimate).
- Which source covers which area: docs/imagery-coverage-sf.md (map and table), generated from the masks in
  data/work/south-florida/imagery/gapfill-masks.gpkg.
Lost: the map no longer tells which aerial source and year a place shows (2019 NOAA or 2025 NAIP); the coverage
doc and the layer notes do. Item 4's per-area coverage file remains possible later.
