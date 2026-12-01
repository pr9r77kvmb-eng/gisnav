# 0030 USGS-quad vegetation and wetland symbols for the US land packs
Status: PROPOSED
Date: 2026-12-01

## Context
On 2026-12-01 the owner asked for inland hiking maps "almost identical to the USGS maps", naming the missing
textures: trees, forest, vegetation density and marshes (handoff-phase4). The land packs drew only OSM land cover as
flat tints. OSM wood is patchy in western wilderness, so large forests drew as white. There was no marsh symbol.

References read on 2026-12-01 (docs/usgs-symbol-gaps.md):
- The USGS "Topographic Map Symbols" sheet (owner's copy): woodland is a flat green; shrubland is irregular green
  dots; orchard is a regular dot grid; vineyard is a fine square grid; mangrove is blue sprigs on green. Marsh or
  swamp is blue tufts and dashes on white. Submerged marsh has tufts on a blue tint, wooded marsh tufts on the
  green, submerged wooded marsh tufts on a blue-green.
- The 1996 1:24,000 quads Moran, WY and The Windows Section, UT (HTMC scans): printed woodland about #cdeda0. The
  Utah desert quad is almost all white: sparse desert shrub and most pinyon-juniper are not symbolised.
- The US Topo land-cover specification has woodland only (tree cover >= 20 %, 1 acre minimum).

The sources were checked by download (docs/sources/usfs-tcc.md, landfire-evc.md, fws-nwi.md, mrlc-nlcd.md,
usgs-htmc.md). All are keyless and US public domain. NWI and LANDFIRE licence wording was not found, so those two
are unverified.

## Options
- A. Ship the USGS quads themselves as a raster layer (HTMC scans or US Topo). Identical by construction, but they
  are dated (1950s-1990s), carry baked-in labels and collars, and have no night palette. They would also be heavy:
  about 10-15 MB per 1:24,000 quad before tiling, and a pack covers several hundred quads. Kept as the visual
  reference only.
- B. Build a vector `vegetation` layer from current national rasters and NWI, styled with USGS colours and pattern
  sprites. **Chosen.**
- C. OSM only, restyled with USGS patterns. Cheapest, but it keeps the white holes in wilderness forest and has no
  density.

## Decision
New pipeline group and pack layer `vegetation` (`tiles/vegetation.pmtiles`, z6-13, overzoom). Schema:
docs/vegetation-schema.md. Built for the regions listed under `nwi_states` in config/vegetation.yaml:
greater-yellowstone, canyon-country, sierra-tahoe and south-florida. Not bahamas. A new US region is config only.

Classes and sources:

| Symbol class | Rule | Source |
| --- | --- | --- |
| woodland | tree canopy >= 20 % (US Topo rule) | USFS NLCD Tree Canopy Cover 2025 (v2025.6), 30 m |
| woodland_closed | tree canopy >= 50 % (density tone; not a USGS class) | same |
| shrubland | shrub lifeform with cover >= 30 % ("dense brush") | LANDFIRE 2025 EVC, 30 m |
| marsh | NWI class EM or ML (PEM, L2EM, R2EM, E2EM ...) | USFWS NWI state geodatabases |
| wooded_marsh | NWI palustrine/lacustrine/riverine FO or SS | same |
| mangrove | NWI estuarine FO or SS (E2FO, E2SS) | same |
| submerged flag | NWI water regime F, G, H, K, L, M, N, T or V | same |
| orchard, vineyard | OSM landuse=orchard / vineyard (already in the land layer) | OSM |

Water and snow/ice pixels (LANDFIRE EVC 11, 12) are never vegetation.

Geometry:
- Cover masks are nested: closed woodland lies inside woodland, which lies inside shrubland-or-woodland. They are
  drawn bottom-up with opaque fills, so adjacent classes cannot leave slivers.
- Each mask is Gaussian-blurred (sigma 1 pixel = 30 m) and traced at 0.5 with gdal_contour. The interpolated edge
  has no 30 m stair steps.
- Polygons and holes under 1 acre are dropped. Polygons are simplified by 4 m.
- NWI polygons keep their own edges. Polygons of the same class and flag are dissolved.
- A polygon first appears at the zoom where it covers 64 screen pixels.

Style (fragment `vegetation.json`, group "land cover", so the existing toggle and presets include it):
- Order: 302 shrubland dots, 303 woodland, 304 closed woodland, 305 wetland tint, 306 wetland symbol, 307 orchard
  and vineyard patterns. That puts all of it under the ownership tints (310), hillshade (400), water lines (500),
  contours (600), roads (700) and trails (880-899, decision 0015).
- Day colours: woodland #cfe8ae, closed #bcdd95, chosen toward the printed quad green. This amends the 0015 forest
  tint #dcedcc, which stays for OSM forest outside vegetation packs. Shrub, orchard and vineyard marks #8fbf6a.
  Marsh tufts #3f86c8. Marsh tint #f3f8f7 (near white), submerged marsh #ddeef5, wooded marsh = woodland,
  submerged wooded #cbe5d8, mangrove #d4eac4.
- Night colours: woodland #1b2a1c (the 0015 forest night) and closed #1f3322. Marks #34482f at 60 %, tufts #3f6f94.
- Patterns are SVG sprites with a `-night` variant: veg-shrub, veg-orchard, veg-vineyard, veg-marsh, veg-mangrove.
  Shrub dots draw from z10 and wetland symbols from z11; tints draw at every zoom.
- Where a pack has the vegetation layer, the style hides OSM forest, scrub and wetland (a fragment `overrides` key
  applied by style.compose). Other OSM land cover stays.
- Attribution: Woodland: USDA Forest Service Tree Canopy Cover 2025; shrubland: LANDFIRE 2025 EVC; wetlands: USFWS
  National Wetlands Inventory.

Pass criteria (set after the pilot on three boxes: Tetons 43.6-44.0 N 110.9-110.4 W; Moab 38.55-38.85 N
109.75-109.40 W; Flamingo 25.10-25.35 N 81.05-80.75 W):
1. Woodland polygons vs TCC >= 20 % at 4,000 random points per pack: agreement >= 0.93. Closed woodland vs
   TCC >= 50 %: >= 0.93. Pilot: 0.948/0.949 (Tetons), 0.998/1.000 (Moab), 0.940/0.937 (Flamingo).
2. Wetlands: >= 99 % of random points inside NWI emergent, forested/shrub and estuarine woody polygons fall in a
   vegetation `wetland` polygon of the matching class (pipeline integrity).
3. Size: vegetation.pmtiles <= 80 MB per pack (target), hard cap 100 MB (owner budget). Pack total <= 2 GB.
   Pilot: 1.67 MB for 1,790 km2 (Tetons), 0.05 MB for 1,010 km2 (Moab), 1.15 MB for 840 km2 (Flamingo).
4. Style tests: every vegetation layer orders below 400; every fill-pattern name has an SVG; every vegetation layer
   has a night override.
5. Screenshots: 0 console errors. Trails and contour labels readable at z13 and z15.
6. Report only: agreement with the printed quad green. Pilot, Moran 1996: 80 % of quad green is mapped woodland;
   56 % of mapped woodland is green on the quad. Overall agreement 0.76, and the map has more woodland than the
   quad (41 % vs 29 % of points).
Near misses: agreement 0.90-0.93 ships with a note; under 0.90 the pack is investigated before shipping. A pack at
80-100 MB is rebuilt with area_px2 128 and 6 m simplification. Over 100 MB after that, stop and ask.

## Alternatives considered
- Annual NLCD 2024 Shrub/Scrub (class 52) for shrubland: tested and rejected. It covered 94 % of the Moab box (sparse
  desert shrub), which the quads leave white, and it has no cover threshold.
- LANDFIRE tree cover for pinyon-juniper woodland: in the Moab box only 1.6 % of pixels reach 20 % tree cover, and
  the Arches quad shows almost no green there. TCC alone matches the quads.
- NHD SwampMarsh (FType 466): coarse and not in the current NHD queries. NWI is finer and carries the water regime.
- NLCD wetland classes (90, 95): raster and less specific than NWI. Not used.
- RCMAP shrub cover: not offered by the MRLC WCS. LANDFIRE EVC covers shrub cover on the same grid.
- Rasterising the classes into the hillshade or a raster tint layer: no night recolouring, no tap-to-inspect.
  Rejected.

## Weakest points, and what would change the choice
- 30 m sources against a 1:24,000 look. Edges are smoothed but generalised: woodland edges can sit 15-30 m off
  photo edges, which shows at z15-16. If the owner finds this blocky or wrong at z15, the next step is NAIP-based
  canopy for the hiking zooms (a new heavy pipeline), or option A for selected quads.
- TCC under-reads open pinyon-juniper and some sparse conifer stands. That matches the quads, but a hiker may read
  white as "no trees". A lower threshold (for example 10 %) would be a one-line change.
- The shrub threshold of 30 % is a judgement. Dots mean dense brush, which is not the same as the USGS shrubland
  definition.
- NWI mapping dates vary by area (some 1980s). Marsh outlines can be out of date.
- The density tones (20-50 % and >= 50 %) are not a USGS convention. If the owner wants the quad look exactly, set
  both tones to one green.
- The south-florida pack in packs/ is manifest format 0.2.1, from the other session's water-routing branch. This
  branch writes 0.2.0 and does not know the `routing` key. Assembling south-florida here would drop the routing
  layer, so its vegetation layer is built but the pack is assembled only after the branches merge (handoff).

## Consequences
- Four packs grow by the vegetation layer (sizes in the build log and handoff). Downloads: TCC 3.6 GB, NWI state
  geodatabases about 6.9 GB, LANDFIRE exports about 0.1-0.3 GB per region, and Annual NLCD 1.4 GB (tested, unused).
- OSM forest, scrub and wetland no longer draw in these packs. OSM edits to them stop showing there.
- Tapping a forest lists up to three nested cover features in the inspect panel.
- A new US land region needs one `nwi_states` line.
