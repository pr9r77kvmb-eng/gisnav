# USGS topographic map symbols: what the land packs draw, and the gaps

Reader: the owner, choosing what to build after Phase 4. Packs compared: greater-yellowstone, canyon-country,
sierra-tahoe, south-florida (land style, 2026-12-01, branch phase3).

## References read (2026-12-01)
- USGS "Topographic Map Symbols" sheet (classic 7.5-minute quads), owner's copy
  data/raw/usgs-symbols/topomapsymbols.pdf, all four pages, read at 8x render. The symbol colours below were sampled
  from that render. The sheet prints green and blue as pale screen tints; a printed quad is stronger.
- USGS 1:24,000 quad Moran, WY, 1996 (HTMC GeoTIFF, data/raw/usgs-htmc/), used for the real printed colours:
  woodland about #cdeda0 on paper #f8f8e8, water and marsh symbols blue.
- US Topo land-cover specification (usgs.gov): one land-cover feature only, Woodland, RGB 168/212/131 at 70 %
  transparency, no outline (read by a subagent and in 0015; not re-read here).
- 25K Recreational OnDemand specification: wetland entries keyed to NWI. Partly read; colours not confirmed.

## Vegetation, wetland and surface symbols (Phase 4 scope)

| Sheet symbol | How the sheet draws it | Packs today | Source that can supply it |
| --- | --- | --- | --- |
| Woodland | flat green tint, no outline | OSM wood/forest, flat #dcedcc; western wilderness forest is mostly missing (OSM gaps) | Tree Canopy Cover >= 10 % (USFS/NLCD; decision 0030), NLCD 41/42/43 |
| Shrubland | irregular green dots on white | OSM scrub, flat #e6f1da; sage flats missing | NLCD 52 Shrub/Scrub |
| Orchard | regular grid of green dots | folded into farmland, flat | OSM landuse=orchard (NLCD has no orchard class) |
| Vineyard | fine grid of green squares | folded into farmland, flat | OSM landuse=vineyard |
| Mangrove | blue vine pattern on green tint | OSM wetland=mangrove, flat wetland fill | NWI estuarine/marine forested and scrub-shrub (E2FO, E2SS) in Florida; OSM wetland=mangrove |
| Marsh or swamp | blue tufts and short dashes on white | OSM wetland, faint green-grey fill at z11+; no tufts | NWI palustrine emergent (PEM), estuarine emergent (E2EM); NLCD 95 |
| Submerged marsh or swamp | tufts on a blue tint | not drawn | NWI emergent with a permanently or semi-permanently flooded water regime (F, G, H) |
| Wooded marsh or swamp | tufts on the woodland green | not drawn | NWI palustrine forested and scrub-shrub (PFO, PSS); NLCD 90 |
| Submerged wooded marsh or swamp | tufts on a blue-green tint | not drawn | NWI PFO/PSS with water regime F, G, H |
| Land subject to inundation | blue dashed hatch with outline | not drawn | NHD Inundation Area (FType 403); rare in these packs |
| Sand or mud | brown stipple | OSM sand/beach, flat #f4efdc | OSM natural=sand/beach; NLCD 31 Barren (mixed with rock) |
| Gravel beach or glacial moraine | sparse brown stipple | OSM scree/shingle folded into rock, flat | OSM natural=scree/shingle |
| Disturbed surface | pale tan tint | not drawn | OSM landuse=quarry/landfill (not parsed today) |
| Glaciers and permanent snowfields | blue contours and formlines on white | OSM glacier, flat #f2f8fb | NHD Ice Mass (FType 378), OSM natural=glacier |

Vegetation density: the sheet has none. Woodland is either there (green) or not.

## Other gaps against the sheet (not built in Phase 4; for the owner to choose)

| Sheet group | Packs today | Gap | Possible source |
| --- | --- | --- | --- |
| Contours | index and intermediate, index labels in feet | no depression ticks, no supplementary contours | 3DEP (derive depressions from closed contours) |
| Control data | peaks with elevation | no bench marks or spot elevations other than peaks | NGS datasheets (survey marks), 3DEP spot heights |
| Land surveys (PLSS) | none | township, range and section lines and numbers (red on quads) | BLM PLSS CadNSDI (public domain) |
| Buildings | none | building squares, built-up tint (OSM developed is drawn flat) | OSM buildings; Microsoft building footprints (ODbL) |
| Mines and caves | caves (OSM) | quarries, pits, mine shafts, adits, prospects, tailings | USGS MRDS / USMIN mine features; OSM |
| Roads | US Topo colours (0015) | quad classes differ (light duty, unimproved, 4WD as double dashed) | style only |
| Railroads | single line | ticks, tunnels, yards | style only |
| Transmission lines and pipelines | none | power lines with towers | OSM power=line/tower; HIFLD |
| Rivers and lakes | NHD and OSM water; intermittent streams dashed | intermittent and dry lakes (stipple), wide washes, springs as blue dot (springs are POIs today) | NHD Waterbody FType 361 playa, OSM |
| Boundaries | wilderness, park, state, county | civil township, forest ranger district, land-status tints | USFS EDW ranger districts; PAD-US (already used for land status) |
| Coastal features | marine group (ENC) | owned by the marine style, not compared | — |
| Projection and grids | none | UTM grid and ticks | computed |

Not read or not confirmed: the US Topo 25K OnDemand wetland colours; whether quads keyed marsh symbols to a dataset
(the NWI link is an inference from the OnDemand page, unverified).
