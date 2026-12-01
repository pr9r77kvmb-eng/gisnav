# 0030 USGS-quad vegetation and wetland symbols for the US land packs
Status: ACCEPTED (owner, 2026-12-01)
Date: 2026-12-01

## Context
On 2026-12-01 the owner asked for inland hiking maps "almost identical to the USGS maps". The textures named as
missing were trees and forest, vegetation density, and marshes (handoff-phase4). The land packs drew only OSM land
cover as flat tints. OSM wood is patchy in western wilderness, so large forests drew as white, and there was no marsh
symbol.

References read on 2026-12-01 (docs/usgs-symbol-gaps.md):
- The USGS "Topographic Map Symbols" sheet (the owner's copy). Woodland is a flat green; shrubland is irregular
  green dots; orchard is a regular dot grid; vineyard a fine square grid; mangrove is blue sprigs on green. Marsh or
  swamp is blue tufts and dashes on white. The submerged and wooded variants put the tufts on blue, green or
  blue-green tints.
- Three 1:24,000 line quads (HTMC scans), used as the ground truth for the look:
  - Moran, WY, 1996: sage flats are white; the forest is green, printed about #cdeda0.
  - The Windows Section, UT, 1996: almost all white; desert shrub and pinyon-juniper are not symbolised.
  - El Portal, CA, 2004: green over forest and over dense chaparral. Older quads printed "woods or brushwood" in
    one green.
- Flamingo, FL (1973) turned out to be an orthophotoquad (photo base), so no line quad was compared for the
  Everglades.
- The US Topo land-cover specification has woodland only: tree cover >= 20 %, 1 acre minimum.

Sources were checked by download (docs/sources/usfs-tcc.md, landfire-evc.md, fws-nwi.md, mrlc-nlcd.md,
usgs-htmc.md). All are keyless US federal data. TCC states public domain. The licence wording for NWI and LANDFIRE
was not found, so those two are unverified.

## Options
- A. Ship the USGS quads themselves as a raster layer (HTMC or US Topo). Identical by construction, but:
  - dated (1950s-2000s), with labels and collars baked in, and no night palette;
  - heavy: 10-15 MB per 1:24,000 quad before tiling, and several hundred quads per pack;
  - Flamingo shows that some quads are photo bases.

  Kept as the visual reference only.
- B. Build a vector `vegetation` layer from current national rasters and NWI, styled with USGS colours and pattern
  sprites. **Chosen.**
- C. OSM only, restyled with USGS patterns. Cheapest, but it keeps the white holes in wilderness forest and has no
  density.

## Decision
A new pipeline group and pack layer `vegetation`:
- File `tiles/vegetation.pmtiles`, z6-13 with overzoom; schema in docs/vegetation-schema.md.
- Built for the regions listed under `nwi_states` in config/vegetation.yaml: greater-yellowstone, canyon-country,
  sierra-tahoe and south-florida. Not bahamas. A new US region needs only that config line.
- The group runs after `inland`, because it reads the inland water areas.

Classes and sources:

| Symbol class | Rule | Source |
| --- | --- | --- |
| woodland | tree canopy >= 10 % (fitted to the quads; US Topo uses 20 %), not in developed land (LANDFIRE EVC 13-15, 22-24) | USFS NLCD Tree Canopy Cover 2025 (v2025.6), 30 m |
| woodland_closed | canopy >= 50 % (density tone; not a USGS class) | same |
| shrubland ("dense brush") | shrub lifeform with cover >= 40 %, outside woodland | LANDFIRE 2025 EVC, 30 m |
| marsh | NWI class EM or ML (PEM, L2EM, R2EM, E2EM ...); a mixed code takes its first vegetated class | USFWS NWI state geodatabases |
| wooded_marsh | NWI palustrine, lacustrine or riverine FO or SS | same |
| mangrove | NWI estuarine FO or SS (E2FO, E2SS) | same |
| submerged flag | NWI water regime F, G, H, L, M, T or V | same |
| orchard, vineyard | OSM landuse=orchard or vineyard, already in the land layer | OSM |

Excluded:
- Water and snow/ice pixels (EVC 11, 12) are never vegetation.
- LANDFIRE no-data blocks only shrubland; woodland follows the canopy raster alone.
- Inland water areas (the pack's own lakes, ponds, reservoirs and rivers) are cut out of every class except
  submerged marsh. That marsh draws translucent, so a lake fringe shows tufts on blue, as on the sheet.

Geometry:
- Each class mask (30 m) is Gaussian-blurred (sigma 1 pixel) and traced at 0.5 with gdal_contour, which gives an
  interpolated edge with no 30 m stair steps.
- Polygons and holes under 1 acre are dropped; polygons are simplified by 4 m.
- Closed woodland lies inside woodland. Shrubland is cut against woodland: on a shared edge the two 0.5 contours
  coincide, and only the 4 m simplification can separate them.
- NWI polygons keep their own edges; same class and flag are dissolved.
- A polygon first appears at the zoom where it covers 64 screen pixels.

Style (fragment `vegetation.json`, group "land cover", so the existing toggle and presets include it):
- Order:

| Order | Layers |
| --- | --- |
| 302 | dense-brush tint and dots |
| 303 | woodland |
| 304 | closed woodland |
| 305 | wetland tint |
| 306 | wetland symbol |
| 307 | orchard and vineyard patterns |

  All of it sits under the ownership tints (310), hillshade (400), water lines (500), contours (600), roads (700)
  and trails (880-899, decision 0015).
- Day colours:

| Feature | Colour |
| --- | --- |
| Woodland | #cfe8ae |
| Closed woodland | #bcdd95 |
| Dense-brush tint | #e2efcf |
| Dots, orchard and vineyard marks | #8fbf6a |
| Marsh tufts | #3f86c8 |
| Marsh tint | #f3f8f7 (near white) |
| Submerged marsh | #8fbde6 at 35 % |
| Wooded marsh | the woodland green |
| Submerged wooded marsh | #cbe5d8 |
| Mangrove | #d4eac4 |

  The woodland greens were moved toward the printed quad green, which amends the 0015 forest tint #dcedcc. #dcedcc
  stays for OSM forest in packs without this layer. US Topo's own tint is paler, about #e5f2da.
- Night colours: woodland #1b2a1c (the 0015 forest night), closed #1f3322, brush tint #182219. Dots are #34482f at
  60 % and tufts #3f6f94.
- Patterns are SVG sprites, each with a `-night` variant: veg-shrub, veg-orchard, veg-vineyard, veg-marsh,
  veg-mangrove. Dots draw from z10 and wetland symbols from z11; tints draw at every zoom.
- Where a pack has the vegetation layer, the style hides OSM forest and scrub through a fragment `overrides` key that
  style.compose applies. OSM wetland stays as a fallback where NWI has no polygon (NWI draws on top). Other OSM land
  cover stays.
- Attribution: "Woodland: USDA Forest Service NLCD Tree Canopy Cover v2025-6; dense brush: LANDFIRE 2025 EVC;
  wetlands: USFWS National Wetlands Inventory".

## Pass criteria
Set after the pilot on three boxes:
- Tetons: 43.6-44.0 N, 110.9-110.4 W.
- Moab: 38.55-38.85 N, 109.75-109.40 W.
- Flamingo: 25.10-25.35 N, 81.05-80.75 W.

Revised after the red-team review (below).

1. **Likeness to the quads.** This is the criterion that matters. At 5,000 random points per line quad, printed green
   is read from a 9 x 9 pixel window, comparing green with paper pixels so contour ink does not count. Georeferencing
   uses NAD27 to WGS 84 (EPSG:1175, 7 m).
   - On a forested quad, recall of quad green >= 0.70 and precision >= 0.75.
   - On the desert quad, mapped woodland <= 2 % of points.
   - Dense-brush dots on the Moran sage flats <= 2 % of points.

   Pilot at TCC >= 20 % (the US Topo rule), before the full build:

| Quad | Precision | Recall | Other |
| --- | --- | --- | --- |
| Moran | 0.77 | 0.80 | dots 0.3 % at 40 % shrub cover, against 30 % at 30 % |
| El Portal | 0.96 | 0.70 | |
| Windows | | | 0 % woodland, 0 % dots |

   The fourth quad, Jacob Lake, AZ 1988 (Kaibab Plateau), was added during the canyon-country build. At 20 % it
   failed: recall 0.60 against a quad that is 98 % green. That miss was beyond the near-miss band, so by the rule
   below the threshold was revisited before the other packs were built. Threshold sweep (F1, raw canopy raster):

| Quad | 8 % | 10 % | 12 % | 15 % | 20 % |
| --- | --- | --- | --- | --- | --- |
| Moran | 0.78 | 0.78 | 0.78 | 0.78 | 0.78 |
| El Portal | 0.89 | 0.89 | 0.88 | 0.86 | 0.81 |
| Jacob Lake | 0.87 | 0.87 | 0.85 | 0.81 | 0.75 |

   On the Windows desert quad, mapped woodland is 0.3 % of points at 10 %.

   Chosen: 10 %. Older quads print open forest and brushwood green. Recall at 10 %: Jacob Lake 0.77, El Portal 0.85,
   Moran 0.83; Moran precision 0.74, inside the near-miss band. The criterion itself was not changed.
2. **Fidelity to the source.** Woodland polygons vs TCC >= 10 %, and closed woodland vs TCC >= 50 %, at 4,000
   random points per pack: agreement >= 0.93. This checks the pipeline (blur, MMU, clipping), not the look.
   - Pilot at 20 %: Tetons 0.948/0.948, Flamingo 0.939/0.935. Results at 10 % are in the handoff.
   - Moab is uninformative (no woodland).
3. **Wetlands.**
   - >= 99 % of random points inside NWI polygons of a mapped class fall in a vegetation `wetland` polygon of that
     class, outside water.
   - Report the share of the submerged flag and the area by water regime. The submerged list was narrowed after
     review: Flamingo went from 253 submerged polygons to 3.
4. **Size.** vegetation.pmtiles <= 80 MB per pack (target), hard cap 100 MB (owner budget); pack total <= 2 GB.
   - Pilot: Tetons 1.23 MB per 1,790 km2, Flamingo 1.16 MB per 840 km2, Moab 0.03 MB per 1,010 km2.
   - A full canyon-country build is the extrapolation test.
5. **Style tests.**
   - Every vegetation layer orders below 310 and below hillshade, water lines, contours, roads and trails.
   - Every fill-pattern has an SVG and a `-night` SVG.
   - Every vegetation layer has a night override.
6. **Screenshots.** 0 console errors; trails and contour labels readable at z13 and z15.

Near misses:
- Criterion 1 within 0.05 of a limit ships with a note.
- Further off: change the threshold before building the other packs.
- Criterion 2 at 0.90-0.93 ships with a note; under 0.90, investigate first.
- A pack at 80-100 MB is rebuilt with area_px2 128 and 6 m simplification. Over 100 MB after that, stop and ask.

## Red-team review (2026-12-01) and what changed
A red-team-reviewer subagent read the pilot decision and code. Changes made:

| Finding | Change |
| --- | --- |
| The criteria were circular: the pipeline was checked against its own input | Criterion 1 is now likeness to three line quads. The earlier "precision 0.56" came from contour ink being read as not green; the ink-robust window gives 0.77 |
| Shrub dots at 30 % would cover sage flats the quads leave white | Raised to 40 %, measured on the quads |
| Fills drew over small ponds and lake fringes | Water cut out |
| Woodland drew over towns | Developed EVC classes excluded |
| The NWI submerged list was too broad (K, N) | Narrowed |
| Mixed codes with the vegetated class second were dropped | Handled |
| Split subclasses lost their water regime | Fixed earlier, with a test |
| Zoom thinning broke the nesting of shrubland and woodland | Shrubland no longer nested |
| OSM wetland was hidden even where NWI has nothing | Kept as a fallback |
| Legend swatch did not match the drawn colour | Fixed |
| Attribution claimed "public domain" for unverified licences | Removed; the requested TCC citation used |
| EVC no-data deleted woodland | It no longer does |

Not changed:
- The datum concern: GDAL applies EPSG:1175 (7 m), not a ballpark shift.
- The 0015 colour amendment remains the owner's call (below).

## Independent verification (2026-12-01) and the tiling fix
An independent-verifier subagent checked all four layers against the sources with its own code. It did not read the
pipeline.

Results that passed:

| Check | Result |
| --- | --- |
| Interior points (5 x 5 pixel blocks of one class) | 99.98-100 % agreement |
| Woodland pixel IoU against blur + threshold | 0.977-0.990 |
| NWI to tile wetland, exact class and submerged flag | 98.9-100 % |
| Tile wetland to NWI | 98.3-100 % |
| Cover over inland water | 0 % |
| Woodland on interior developed pixels | 0 % |

It also found a real defect: woodland patches of up to 684 ha, and Florida wetlands of up to 291 ha, missing from
the tiles while present in the built polygons. The cause was GDAL's MVT writer:
- It lost parts of polygons whose exterior ring is clockwise.
- With its default tile buffer (80 units), it dropped whole parts of some clipped polygons. The same polygon tiled
  correctly with BUFFER 0 or >= 200.

Fix:
- Tile input is oriented OGC-style (exterior counter-clockwise).
- The vegetation tile buffer is 0 (fills only).
- Regression test test_tile_input_is_ogc_oriented_and_unbuffered.

After the fix, random points inside the built polygons are covered by the decoded z13 tiles as follows, and every
missed point lies within 2 m of a tile polygon (quantisation):

| Region | Woodland | Wetland |
| --- | --- | --- |
| greater-yellowstone | 99.98 % | 99.30 % |
| canyon-country | 99.95 % | 99.37 % |
| sierra-tahoe | 99.95 % | 99.60 % |
| south-florida | 99.88 % | 100 % |

The land layer goes through the same GDAL writer with the default buffer, so OSM land cover may have the same loss
(follow-up, not checked).

Other verifier notes:
- Wetlands are sparse below z10 (minzoom by area). This is intended thinning, but marsh shows late in dry regions.
- Closed woodland shrinks at low zoom for the same reason.
- Window seams every 30,720 m are continuous and invisible with unoutlined fills.

## Alternatives considered
- Annual NLCD 2024 Shrub/Scrub (class 52) for shrubland: it covered 94 % of the Moab box, which the quads leave white,
  and it has no cover threshold.
- Shrub cover >= 30 %: it dots 30 % of the Moran quad area (sage), where the quad is white.
- LANDFIRE tree cover for pinyon-juniper: in the Moab box, 1.6 % of pixels reach 20 % tree cover, and the Arches
  quad shows almost no green. TCC alone matches.
- NHD SwampMarsh (FType 466): coarse and not queried today. NWI is finer and carries the water regime.
- NLCD wetland classes (90, 95): raster, and less specific than NWI.
- RCMAP shrub cover: not offered by the MRLC WCS. LANDFIRE EVC covers it on the same grid.
- US Topo's own woodland (GeoPDF layer): GDAL here has no PDF driver; not tried.
- Rasterising the classes into the hillshade: no night recolouring and no tap-to-inspect.

## Weakest points, and what would change the choice
- 30 m sources behind a 1:24,000 look. Smoothed edges can sit 15-30 m off the photo edge, which shows at z15-16. The
  blur also drops strips narrower than about 60 m (riparian and aspen stringers). If the owner finds this wrong at
  z15, the next step is NAIP-based canopy for the hiking zooms (a new, heavy pipeline), or option A for chosen quads.
- The quad comparison rests on three line quads and one rule for reading the scan colours. No line quad was compared
  for the Everglades.
- The canopy threshold, 10 %, is fitted to four quads from 1988-2004. It departs from the current US Topo rule
  (20 %), and it greens some open pinyon-juniper and ponderosa that a hiker may not call forest. Going back is a
  one-line change in config/vegetation.yaml.
- The 40 % shrub threshold is a judgement, set on two quads. Dots mean dense brush, which is not the same as the USGS
  shrubland definition.
- NWI mapping dates vary by area (some 1980s), so marsh outlines can be out of date.
- The density tones (10-50 % and >= 50 %) are not a USGS convention. If the owner wants the quad look exactly, set
  both tones to one green.
- The south-florida pack in packs/ is manifest format 0.2.1, from the other session's water-routing branch. This
  branch writes 0.2.0 and does not know the `routing` key, so assembling south-florida here would drop the routing
  layer. Its vegetation layer is built, but the pack is assembled only after the branches merge (handoff).

## Consequences
- Four packs grow by the vegetation layer (sizes in the handoff).
- Downloads:

| Source | Size |
| --- | --- |
| TCC | 3.6 GB |
| NWI state geodatabases | about 7.9 GB |
| LANDFIRE exports | 17-98 MB per region |
| Annual NLCD (tested, unused) | 1.4 GB |

- OSM forest and scrub no longer draw in these packs.
- A new US land region needs one `nwi_states` line and a built inland group.

## Owner rulings (2026-12-01)
- Accepted as built: canopy threshold 10 %, two woodland density tones, woodland green #cfe8ae (amends the 0015
  tint #dcedcc), dense-brush dots at shrub cover >= 40 %.
- The marine "Overscale" hatch (south-florida, zoom 13+) is drawn on water only, so land shows the vegetation and
  wetland symbols cleanly. Applies to every pack with a marine layer.
