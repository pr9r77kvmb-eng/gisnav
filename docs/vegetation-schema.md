# Vegetation layer schema (pack layer `vegetation`)

Readers: the style author and the viewer inspect panel. Producer: `gisnav.vegetation` (config
`src/gisnav/config/vegetation.yaml`, decision 0030). Built for the US land packs listed under `nwi_states`.

File per pack: `tiles/vegetation.pmtiles` (MVT, z6-13, overzoom above 13). No GeoPackage is shipped; the laptop
keeps `data/work/<region>/vegetation/cover.gpkg` and `wetlands.gpkg`.

| source-layer | geometry | `class` | other attributes | source |
| --- | --- | --- | --- | --- |
| `cover` | polygon | `shrubland`, `woodland`, `woodland_closed` | none | `woodland`: Tree Canopy Cover >= 10 % outside developed land (LANDFIRE EVC 13-15, 22-24); `woodland_closed`: >= 50 %; `shrubland` (dense brush): LANDFIRE EVC shrub cover >= 40 %, outside woodland |
| `wetland` | polygon | `marsh`, `wooded_marsh`, `mangrove` | `submerged` (1 = water regime F, G, H, L, M, T or V) | NWI Cowardin code: EM/ML -> marsh; palustrine, lacustrine, riverine FO/SS -> wooded_marsh; estuarine FO/SS -> mangrove; a mixed code takes its first vegetated class |

Closed woodland lies inside woodland (the style draws it on top). Shrubland lies outside woodland. Inland water
areas of the pack (lakes, ponds, reservoirs, rivers) are cut out of every polygon except submerged marsh, which the
style draws translucent over the water.

Edges: each class mask (30 m pixels) is Gaussian-blurred (sigma 1 px) and the 0.5 contour is traced (interpolated, so
no stair steps); polygons and holes under 1 acre (4,047 m2) are dropped; simplified by 4 m. Water and snow/ice pixels
(LANDFIRE EVC 11, 12) are never vegetation. NWI wetlands keep their own outlines; same class and flag are dissolved.

Thinning: a polygon first appears at the zoom where it covers 64 screen pixels (as `landcover` in the land layer).

Where the pack has this layer, the style hides OSM `forest` and `scrub` land cover (style `overrides` in the
vegetation fragment). OSM `wetland` stays as a fallback where NWI has no polygon; other OSM land cover stays.
