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
| `boundaries` | line | `wilderness` `wsa` `park` `admin` `district` (outline of the forest ranger districts, only in packs with land rules) | `wilderness`; NPS unit type; `state` / `county` | `agency` (`USFS` `NPS` `BLM`), `unit_code`, `admin_level` | USFS EDW Wilderness; NPS boundaries + legislated wilderness; BLM NLCS; OSM admin boundaries (levels 4, 6) |
| `land_units` | polygon | `land`, `private` (nobody records it as public) | - | `k`, `unit`, `over`, `also`; see "Land rules". Only in packs with land rules | PAD-US, BIA, USFS districts and wilderness |
| `closures` | polygon | `closure` | who is kept out: `all`, or a limit (`offtrail` `trail` `camp` `day` ...) | `k`; see "Land rules" | park data, corners named in a written rule |
| `landcover` | polygon | `forest` `scrub` `grass` `rock` `ice` `wetland` `sand` `farmland` `developed` | OSM `natural`/`landuse`/`wetland` value | (common only) | OSM |
| `places` | point | `place` | `city` `town` `village` `hamlet` `suburb` `locality` `island` `islet` | `population`, `rank` (1 city .. 7 islet) | OSM |

Not in `land` (inland workstream, layer `inland-water`): water areas, waterways, bridges as structures, locks, dams,
boat ramps, marinas, boat fuel, put-ins, gauges. USFS boating/fishing sites, NPS boat launches/docks and BLM boat
ramps are therefore skipped here.

Units: metres internally; `ele_ft` is display convenience (integer feet).

## Land use: who may use a road or trail (decision 0065)

`transportation` and `trails` carry the answers of `gisnav.land.landuse`. An absent attribute means "not known"; it never means yes or no.

| Attribute | Meaning |
| --- | --- |
| `u_car` `u_ohv` `u_atv` `u_mc` | cars and trucks; side-by-sides and other off-highway vehicles over 50 in; ATVs; motorcycles (on a road for street-legal vehicles only: one with plates, `u_note` "plates") |
| `u_eb` `u_e2` | e-bikes; `u_e2` (class 2, with a throttle) only where it differs from `u_eb` (class 1) |
| `u_foot` `u_horse` `u_bike` `u_dog` | on foot; horses and pack stock; bicycles; dogs |
| `u_mot` | line colour, a calendar: `y` a car may drive, `l` only smaller vehicles may (or not known for cars), `n` closed to every class, `?` not known |
| `u_park` | roadside parking rule: `fs` forest road, `park` park road, `blm` road on BLM land |
| `u_unit` | office: ranger district code, park code, reservation, `blm-<field office>` |
| `u_note` | codes of extra lines, comma separated |

**Value**: `<calendar>@<source>[!<source>...]`. Calendar: comma-separated `letter[MMDD-MMDD]`; the first part that covers the day counts, a part without
dates is the rest of the year, both days are included, a range may run over New Year. Letters: `y` yes, `n` no, `l` yes on a leash, `?` not known.
A day no part covers is not known. The first source gives most of the answer; sources after `!` were read too and decide some days or say
something else. Example: `y0501-1130,n@mv!cl` = yes 1 May to 30 November, else no, by the vehicle map; the closed-road list differs.
`u_mot` has a source only when that source has an end date.

**Rules**
- Blank ("", "Unknown", "N/A", "<NA>") says nothing. A named list of uses that leaves out horses, bicycles or motors means no in a national park, where
  these need a designation (36 CFR 2.16, 4.10, 4.30). It never means no on foot.
- Two sources: the stricter counts, day by day. A park's written rule replaces the park's data (`mode: wins` in the rule file).
- OpenStreetMap may close a road or trail. It may not open one to motors on forest, BLM or park land.
- Forest road: walkers, riders and bicycles are "yes" unless an order says no (36 CFR 261.54). Trails need the agency's own trail record.
- Wilderness: no motors, no bicycles, from 25 m inside the boundary, so that a road on the edge is not caught.
- A line is cut where its answer changes; pieces under 60 m join their neighbour, except inside a wilderness. A cut line's later parts have ids `...~2`.
- BLM land: the BLM's list of routes for the public (`blm-gtlf`) opens a road or trail, inside BLM land only. A limit that cannot be read is "not known".
  A road the list lacks is not known, never closed (decision 0067).
- Data joins: `config/land.yaml` (layers), `config/landuse.yaml` (written rules, sources with dates and end dates, offices, texts). It holds the first
  region; another region's rules are in `config/landuse-<region>.yaml`, which adds to the rules without a place and never takes one of another place. There a rule's `unit` may also be a BLM office
  (`blm-<name>`) or a reservation (`LAR....`, not inside a park); `area` counts designations, with `fee: true` also owned land, and with `inset: true` leaves out roads along its border; `offroad_only` names the park
  sources whose "no" to motorcycles means off-road ones; an office with `nolist` has its own note for a road the BLM's list lacks, a district with `nomap` for a road the vehicle map data lacks.

The table of sources, offices, texts, parking rules and the list of all `u_mot` calendars is written to
`data/work/<region>/land/landuse.json` and shipped as style metadata `gisnav:landuse` (docs/pack-format.md section 3). The viewer
(`viewer/landuse.js`) works out the day; a source past its `end` turns its answers into "not known".

`protected` has two more `access` values: `ST` state trust land (PAD-US says open; the state has its own rules) and `TR` tribal land. `state` is the
PAD-US state. Reservations (`feat_class` `reservation`, source `bia-lar`) are in `protected` and, as an outline, in `boundaries` (`class` `reservation`).
`foot`/`horse`/`bicycle`/`motor` of `trails` follow the `u_*` answers: 1 allowed on some day, 0 never, empty not known.

## Land rules: whose land, what is closed for wildlife (decision 0066)

`gisnav.land.landrules` makes two source-layers and a table from `config/landrules.yaml`, for the region that file names, or from
the region's own `config/landrules-<region>.yaml` (which shares only sources, labels and three general entries with it). Another region gets neither, and its style has no group "land rules".

`land_units` covers the region's box once: no place twice, no gap.

| Attribute | Meaning |
| --- | --- |
| `k` | entry of the rules file: whose land, may one enter, camp, how long, fire, food, dogs, horses |
| `unit` | office: ranger district code, park code, `blm-<field office>`, or a name of the file's own |
| `over` | an area inside it that changes some rows: `wild15`, `wild20` (wilderness, by the largest group) |
| `also` | a second record names another manager (its entry), or `easement`: a conservation easement on land not recorded as public |

- Two records on one place: the stricter entry counts (the order of `match` in the rules file) and the other is named on the card. An overlap
  under 4 ha is a difference of drawing.
- `private` is what no record of PAD-US or of the reservations covers, without strips narrower than 40 m (cracks between two drawings).
- A region's file may bring its own `labels` for rows the first file does not have (Bicycles, Timber land, Also).
- On a coast (`dry: true` in the region's file) `private` counts only on dry land (layer `land` of the mask, without lakes of 25 ha and more) inside `land_clip`: water
  without a record has no unit, nor has land the pack leaves out (South Florida north of its four counties). Land beyond the border of the USA takes the entry named by `abroad`; the record of public land ends there.
- A forest unit the district data has no outline for (Lake Tahoe Basin): `no_district: {k, box}` gives its entry to forest land without a district inside the box.
- `closures` has one feature per entry of `closures` in the rules file. Its dates are in the table (`cal`, a calendar as above), never in the
  tile: the style draws it only on the days it holds. Outlines come from the parks' data, dates from the parks' written rules.
- Forest land: only fire closures have an outline, and only the one the Forest Service published for the order in force (0067, point 5;
  docs/sources/usfs-fire-closures.md). For winter and wildlife the card of the district gives the dates and the office's phone number.
- `once: true`: an order for one season. After its last day the closure is gone from the map. Without it, it comes back the next winter as "ask".
- `outline` is a list of: records of an agency layer (`layer`, `where`), land by name, corners (`ring`), or a shape of
  `config/landrules_outlines.geojson` (`drawn`), read off an office's own map or text where it publishes no data.
- A line rule `within: <closure>` (config/landuse-<region>.yaml) closes every road and trail inside the outline that lies on forest land or is in the
  Forest Service's own records. `inset: true` leaves out a line that runs along the edge. The build stops when the outline is missing from the data.
- Every row of the file names its sources; every source has a link and an end date or "none stated" (tests/test_landrules.py).

The table is written to `data/work/<region>/land/landrules.json` and shipped as style metadata `gisnav:landrules` (docs/pack-format.md section 3);
`viewer/landrules.js` picks the rows for the day and makes the cards. An order past its `end` answers nothing: the card says so and names the office.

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
