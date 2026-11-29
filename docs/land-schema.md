# Land layer schema (pack layer `land`)

Readers: the style author, the viewer / app inspect panel, QField users of `features/land.gpkg`, and anyone adding
a source. Producer: `gisnav.land` (config `src/gisnav/config/land.yaml`). Linked from docs/pack-format.md.

Files per pack: `tiles/land.pmtiles` (MVT, z4-13, overzoom above 13) and `features/land.gpkg` (one table per
source-layer, same attributes as the tiles). The laptop also keeps `data/work/<region>/land/land-full.gpkg` with
every parsed attribute plus `mz` (feature minzoom), `dup_ids` (merged duplicates), `area_m2`.

## Common attributes (every feature)

| attribute | type | meaning |
| --- | --- | --- |
| `id` | string | stable id, prefixed by `src`: `geofabrik-osm-n123` / `-w123` / `-r123` (OSM node/way/relation), `usfs-edw-rec-<site_cn>`, `usfs-edw-trl-<trail_cn>-<bmp>`, `usfs-edw-rd-<rte_cn>-<bmp>`, `nps-arcgis-poi-<GEOMETRYID>`, `nps-arcgis-yellbc-<FEATUREID>`, `blm-recreation-rec-<OBJECTID>`, `usgs-padus-<OBJECTID>`, `recreation-gov-ridb-fac-<FacilityID>` |
| `src` | string | source id = file name in docs/sources/ without `.md` |
| `src_date` | ISO date | source edition: OSM extract date; PAD-US `Src_Date` per feature; other agency services: the layer's last data edit date if the service publishes one, else the retrieval date |
| `class`, `subclass` | string | see per-layer tables |
| `name` | string | display name (may be empty) |

## Source-layers

| source-layer | geometry | `class` values | `subclass` | kind-specific attributes | sources |
| --- | --- | --- | --- | --- | --- |
| `transportation` | line | `motorway` `trunk` `primary` `secondary` `tertiary` `minor` `service` `track` `rail` | OSM `highway` / `railway` value; `nfs_road` for USFS roads not in OSM | `ref`, `surface`, `access` (`closed` = USFS maintenance level 1), `tracktype`, `fourwd` (1 = `4wd_only=yes` or very bad smoothness), `bridge`, `tunnel`, `layer`, `maint_level` (USFS 1-5), `mvum` (USFS MVUM symbol name), `seasonal`, `agency_id` | OSM; USFS EDW RoadBasic + MVUM |
| `trails` | line | `trail` | `path` `footway` `bridleway` `cycleway` `steps` `via_ferrata` | `ref`, `surface`, `access`, `sac_scale`, `difficulty` (1-6 from `sac_scale`: hiking .. difficult_alpine_hiking; empty = unknown), `mtb_scale`, `foot`/`horse`/`bicycle`/`motor` (1 allowed, 0 not, empty unknown), `trail_class` (USFS TC1-5 / NPS class), `trail_visibility`, `agency_id` | OSM; USFS EDW TrailNFSPublish; NPS Public Trails |
| `poi` | point | `peak` `pass` `viewpoint` `spring` `hot_spring` `geyser` `waterfall` `cave` `hut` `shelter` `trailhead` `ranger_station` `information` `water` `toilets` `picnic` `parking` `fuel` `lookout` `lodging` `ski` `store` `first_aid` `showers` `dump_station` | OSM tag value or agency type (lower case) | `ele_m`, `ele_ft`, `access`, `fee`, `operator`, `url`, `agency_id` | OSM; USFS rec sites; NPS POIs; BLM rec points |
| `campsites` | point | `campsite` | `campground` `group` `rv` `backcountry` `basic` `dispersed` `pitch` `cabin` | `fee`, `reservable`, `recgov_id`, `capacity`, `max_people`, `max_stock`, `travel` (YELL: foot / stock / boat), `fires`, `toilets`, `drinking_water`, `operator`, `season`, `url`, `site_code` (park site code, e.g. `4E3`), `agency_id` | OSM `tourism=camp_site/camp_pitch/caravan_site`; USFS rec sites; NPS POIs + Yellowstone backcountry campsites; BLM; Recreation.gov RIDB |
| `protected` | polygon | PAD-US manager type, lower case (`fed` `stat` `loc` `ngo` `pvt` `trib` `dist` `jnt` `unk`) | PAD-US designation type, lower case (`np`, `nf`, `wa`, `wsa`, `ira`, `srma` ...) | `owner`, `own_type`, `manager` (PAD-US `Mang_Name`: `USFS` `NPS` `BLM` `FWS` `SLB` ...), `mang_type`, `designation`, `access` (`OA` open, `RA` restricted, `XA` closed, `UK` unknown), `gap_status`, `feat_class` (`fee` `easement` `designation`) | USGS PAD-US 4.1 |
| `protected_label` | point | as `protected` | as `protected` | `manager`, `designation`, `feat_class`. Derived in merge: one point per named unit (name + manager) at the pole of inaccessibility of its largest part; more only for parts >= 5 % of the largest and >= 8 km from the others (decision 0016). Replaces per-polygon labels that repeated per part and per tile | derived from PAD-US |
| `boundaries` | line | `wilderness` `wsa` `park` `admin` | `wilderness`; NPS unit type; `state` / `county` | `agency` (`USFS` `NPS` `BLM`), `unit_code`, `admin_level` | USFS EDW Wilderness; NPS boundaries + legislated wilderness; BLM NLCS; OSM admin boundaries (levels 4, 6) |
| `landcover` | polygon | `forest` `scrub` `grass` `rock` `ice` `wetland` `sand` `farmland` `developed` | OSM `natural`/`landuse`/`wetland` value | (common only) | OSM |
| `places` | point | `place` | `city` `town` `village` `hamlet` `suburb` `locality` `island` `islet` | `population`, `rank` (1 city .. 7 islet) | OSM |

Not in `land` (inland workstream, layer `inland-water`): water areas, waterways, bridges as structures, locks, dams,
boat ramps, marinas, boat fuel, put-ins, gauges. USFS boating/fishing sites, NPS boat launches/docks and BLM boat
ramps are therefore skipped here.

Units: metres internally; `ele_ft` is display convenience (integer feet).

## Thinning and simplification

- Each feature has a minimum zoom (`mz`). Points and lines: by class (e.g. motorway 5, primary 7, track 11, named
  trail 10, unnamed path 11, footway 13, campground 10, backcountry site 11, pitch 14, peak 10, toilets 14;
  values above the tile max zoom are written at the max zoom and hidden by style `minzoom`).
  Polygons: by visual size, the first zoom at which the polygon covers 16 px² (protected, z4-12) or 64 px²
  (landcover, z7-13) at 512 px tiles.
- Tiles z4-13, overzoomed above 13. The z13 grid unit is 0.86 m at 44 N (0.67 m at 25 N): <= 1 px up to z16.
  Measured (greater-yellowstone): 35.4 MB for z4-13 vs 61.6 MB for z4-14, same features and attributes.
- GDAL writes each feature from its `mz` up (one input layer per `mz`, CONF `target_name`); simplification
  4 tile units (0.5 px at 512 px) below the max zoom, 1 unit at the max zoom. Land cover is also pre-simplified
  by 2 m for the tiles only.
- Tiles carry only the attributes in this table (`gisnav.land.common.TILE_ATTRS`).

## Clipping

- greater-yellowstone: features clipped to the region box.
- south-florida: features clipped to the region box, then to `mask.gpkg` layer `land_clip` (land of the four
  counties + 200 m seam). Protected areas over open water (Biscayne NP, Florida Bay) keep only their land part.
- `boundaries` lines are made from the agency polygons before clipping, so a clip edge never becomes a boundary.
  `protected` stays polygonal; its outline (style layer `land-protected-fee-line`) therefore follows the coast and
  the region box where a polygon was cut (known, cosmetic).
- Invalid source polygons (76 in PAD-US for south-florida) are repaired with `make_valid` (structure method,
  polygonal parts kept) before clipping.

## Dedupe (rule)

Points (`campsites`, `poi`), source priority: Yellowstone backcountry layer > USFS > NPS national > BLM > RIDB > OSM.
A lower-priority feature within 100 m of a kept one is the same object (and is dropped) when the kinds are compatible
(same `class` for POIs; for campsites `pitch` only matches `pitch`) and one of:
- the same Recreation.gov facility id (USFS `nrrs_id`, RIDB `FacilityID` / `LegacyFacilityID`);
- names match (normalised, generic words such as "campground" removed; equal, contained, or difflib ratio >= 0.6),
  unless both names contain numbers and the numbers differ ("Site 12" vs "Site 14");
- NPS national POI vs the park layer within 25 m;
- one name is empty and the distance is <= 50 m (not for natural POIs such as springs, thermal pools, peaks).
Never within one dataset, except OSM node vs OSM way/area of the same thing. The kept feature keeps its own
(authority) attributes and fills only empty ones from the dropped feature; `dup_ids` (full GeoPackage) lists the
merged ids.

Lines (`trails`, `transportation`): agency segments are sampled every 10 m; a segment with >= 70 % of its samples
within 20 m of OSM lines of the same source-layer is dropped, and the OSM line nearest to most of its samples gets
`agency_id` plus empty authority attributes (name, ref, trail class, allowed uses, USFS maintenance level, MVUM).
Partly covered agency segments are kept whole (possible short double lines).
