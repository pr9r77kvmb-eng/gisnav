# Region pack format (contract)

Format version: **0.2.3** (0.2.2, 0.2.1, 0.2.0 and 0.1.0 packs still validate; 0.2.0 removed `not_for_navigation`, decision 0013;
0.2.1 added the optional `routing` manifest key and `routing/depth.pmtiles`, 0.2.2 `routing/tides.json`, decision 0027;
0.2.3 the roads and line tiles in `search/names.json`, decision 0062). Readers: every pipeline workstream, the web viewer, the LAN server, the iOS app.
Machine-checkable part: `schemas/manifest.schema.json`. A change to this file bumps the format version.

## 1. Directory layout

```
packs/<region-id>/
  manifest.json                 # see section 4; validated by schemas/manifest.schema.json
  styles/day.json               # MapLibre style v8, day palette
  (styles/night.json            # night palette; not written since 2026-12-01, 0012; readers use the day style)
  tiles/<layer-id>.pmtiles      # one PMTiles v3 archive per layer (table below)
  features/<name>.gpkg          # GeoPackage per layer group (marine, land, inland-water), trimmed attributes for inspect / QField
  assets/glyphs/<fontstack>/<start>-<end>.pbf
  assets/sprites/sprite.json, sprite.png, sprite@2x.json, sprite@2x.png
  search/names.json             # optional offline name index (below); listed in files[] like any other file
  routing/trails.json           # optional route-planning network (below, decision 0018)
  routing/depth.pmtiles         # optional water-routing depth raster (below, decision 0027)
  routing/tides.json            # optional tide table for tracks (below, decision 0027)
```

`search/names.json` (owner item O2, written by `gisnav.search` in the assemble step):
`{"version": 1, "kinds": [[id, label], ...], "names": [[name, kind index, lon, lat], ...]}`. Lines and areas add
their bbox: `[name, kind, lon, lat, w, s, e, n]`. One entry per name, kind and place: same-name points within 300 m
(places 3 km) and same-name lines or areas within 5 km are merged. It holds only named features of the pack (places,
peaks, lakes, rivers, sea areas, islands, protected areas, trails, trailheads, campsites, ramps and marinas, aids and
lights, dams, bridges, some OSM points); no addresses. A pack without it simply has no search.

Since 0.2.3 (decision 0062, `gisnav.lineindex`) it also holds roads, highways and forest tracks, by name and by number, and
trails with their numbers: kinds `highway`, `road`, `track`, `trail`. Such a row has two more columns,
`[name, kind, lon, lat, w, s, e, n, [tiles], town]`, and the file two more keys. `tiles`: the z13 tiles any line runs
through, flat (`[x, y, x, y, ...]`); a row's `[tiles]` are positions in that list, delta coded (first position, then
differences). `towns`: names; a row's `town` is the position of the nearest city, town or village, -1 for none within
60 km. One row per line: which pieces belong together is `gisnav.linenames` (the same rules in `viewer/linenames.js`);
the viewer finds a row's pieces from the name it shows, so that name always leads back to the row's key. `lon`, `lat` is a
point on the line. The geometry is not here: the viewer reads it from `tiles/land.pmtiles`. Readers that do not know
the two columns still get name, kind, point and bbox. The presence of `tiles` says that the file has the roads.

A pack built before 0.2.3 gets the same rows from the viewer's site: `viewer/lines/<pack id>-<first 12 hex of the sha256
of tiles/land.pmtiles>.json`, `{"version": 1, "land": sha256, "kinds", "towns", "tiles", "names": [[name, kind, lon, lat,
[tiles], town], ...]}` (no bbox). `python -m gisnav.search --lines <region> ...` writes it from data/work and the pack's
manifest. The viewer keeps it on the device beside the pack (IndexedDB `kv`, key `lines:<file name>`). Its trails take the
place of the pack's own. Delete a file here once every version of the pack in use carries the rows itself.

`routing/trails.json` (owner item O5, decision 0018, written by `gisnav.routing` in the assemble step): a noded walking
network. `{"version": 1, "scale": 100000, "classes": ["trail", "track", "road", "connector", "major"], "names": [...],
"nodes": [lon0, lat0, lon1, lat1, ...], "edges": {...}, "stats": {...}}`. Coordinates are integers of 1/scale degree.
`edges` is columnar, one entry per edge in every array: `u`, `v` (node indices), `len` (metres), `cls` (index into
`classes`), `name` (index into `names`, -1 none), `diff` (0 unknown, 1-6 as the trails `difficulty`), `up`, `down`
(metres of ascent and descent from u to v), `geom` (flat dx, dy deltas from node u through each further vertex; the last
vertex is node v exactly) and `ele` (metres at each vertex including both ends, null where the DEM has no value).
A pack without it simply has no route network: the planner then joins points with straight lines.

`routing/depth.pmtiles` (owner item O7, decision 0027, built by the `marine.depth` step, `gisnav.waterroute`; copied in
by the assemble step): one raster for every minimum-depth value, from NOAA ENC depth objects of band 3 or finer
(finest band per location). PMTiles v3, tile type unknown, gzip; z14 (fine, 8.7 m cells at lat 25) and z11 (coarse).
Each tile is two 256 x 256 uint8 planes, row-major, north row first. Plane 0, depth: 0 = land, drying, UNSARE, no
DRVAL1 or a blocking hazard; 1-250 = ceil(charted ft x 3.048) decimetres, charted 0 ft water coded 1; 251 = deeper than
25.0 m; 255 = no depth coverage. A cell holds the shoalest value touching it (DEPARE/DRGARE DRVAL1, soundings,
hazards with a known VALSOU); hazards with unknown VALSOU or WATLEV 1, 2, 4, 5 block their cell and the 8 around it.
Plane 1, CATZOC: 1-6 = A1, A2, B, C, D, U; 0 = none. At z11 plane 0 is the deepest value of each 8 x 8 block of z14
cells (255 only where all are 255) and plane 1 is 0. A tile absent from the archive is all 255 / 0. The test for a
minimum of d feet: cell >= ceil(d x 3.048) and cell != 255. Charted feet come from NOAA's metres by its truncation to
0.1 m (12 ft is stored as 3.6 m). Depths are charted (MLLW for US cells); tide is never added. The manifest describes
it under `routing.depth`: `file`, `format` ("gisnav-depth-v1"), `fine_zoom`, `coarse_zoom`, `depth_unit`, `min_band`,
`sounding_datum` (cells per datum, e.g. {"MLLW": 120}) and `cells_not_mllw` (cell names). A pack without it has no
water routing.

`routing/tides.json` (decision 0027 item 4, built by the `marine.tides` step, `gisnav.tides`; copied in by the
assemble step): NOAA CO-OPS high/low tide predictions (MLLW, GMT) for every tide-prediction station inside the region
box and within 2 km of its marine area. `{"format": "gisnav-tides-v1", "datum": "MLLW", "time": "minutes since
1970-01-01 UTC", "height": "mm", "window": [first day, last day], "source", "retrieved", "stations": [...]}`. A station:
`id`, `name`, `lon`, `lat`, `kind` ("R" harmonic, "S" subordinate), `ref` (reference station id or null), `t0` (first
extreme, minutes), `dt` (minutes from the previous extreme, one fewer than extremes), `h` (heights in mm, one per
extreme) and `first` ("H" or "L"; extremes alternate). A station whose extremes do not alternate has `types`
("HLLH...") instead of `first`. Extremes run from a day before the window to a day after it. Readers interpolate
between extremes with a half cosine and give no tide outside the window. The manifest describes it under
`routing.tides`: `file`, `format`, `datum`, `window`, `stations` (count), `retrieved`. A pack without it records no
tide.

Optional key `bank` in `routing/tides.json` (decision 0057, `gisnav.banktide`): the tide on the inner bank. `station` is
the shifted station (Fresh Creek), `mean_mm` its mean level above MLLW, `grid` (`w`, `n`, `dx`, `dy`, `nx`, `ny`, and
`lag` minutes, `range` per cent, `weight` per cent, row-major from the north-west, read bilinearly between cell
centres) where and how it is shifted, `inner` (`w`, `n`, `d`, `nx`, `ny`, `rows` of start/length runs) the water more
than `from_deep_km` over water from the ocean's edge, where a reader says that the figure is the ocean-side tide.
Height at weight w: (1 - w) x nearest station + w x (mean + range x (station at t - lag - mean)). A reader that does not
know the key, or a table without it, reads as before. The manifest entry then carries `bank`: the id of its source.

`routing/map-rocks.json` (decision 0057, `gisnav.maprocks`; optional, manifest `routing.rocks`): `{source, near_m, rocks:
[[lon, lat], ...]}`, the points of the `map-rocks` layer. The router gives fine cells near one an extra cost, never a
closure (waterrouting.js ROCK). A pack without it routes as before.

`routing/depth-warnings.json` (decision 0061, `gisnav.depthwarn`; optional, manifest `routing.warnings`): `{format, z: 12, kinds:
[{id, note, tiles: {"x/y": [start, length, ...]}}]}`, the water of the `depth-warnings` layer as row-major runs of the 256 x 256
cells of each z12 tile. The router gives an open cell there whose depth is inferred the thin-margin cost and the yellow dashes, and
the route panel shows `note` with the distance; no depth changes and nothing closes. A pack without it routes as before.

Manifest `routing.prefer` (decision 0069, `gisnav.channels.prefer_entry`; optional, no file): `{lines: [{id, coords, unless: [start,
end]}]}`. A water route that passes within 520 m of both ends of a line follows the line between them, over water open at the
slider and with no more red than before; a trip between the two `unless` points (within 2 km) is left alone. A reader that
does not know the key routes as before.

Paths in the manifest and styles are relative to the pack root, forward slashes only.

## 2. Layers (PMTiles archives)

| layer id | kind | content | producer | regions |
| --- | --- | --- | --- | --- |
| `marine` | vector | S-57 chart features, best band per zoom | B | SF |
| `hillshade` | raster | land-only hillshade | C | both |
| `contours` | vector | land contours (SF 1 ft; GY 40 ft, 200 ft index) | C | both |
| `terrain-rgb` | raster-dem | Mapbox terrain-RGB, land | C | both (size measured; may be dropped) |
| `slope` | raster | slope bands 27-29, 30-34, 35-45, 46+ deg | C | GY |
| `topobathy` | raster-dem or raster | continuous land/sea surface | C | SF (biscayne-bay first) |
| `lake-bathy` | vector | lake depth areas + contours, same bands as marine | C | GY (where surveys exist) |
| `land` | vector | OSM outdoors + USFS/NPS/BLM/PAD-US/RIDB | D | both |
| `inland-water` | vector | NHD/OSM water, classification, bridges, locks, dams, ramps, gauges | D | both |
| `imagery-shallow` | raster | NAIP masked to 0-20 ft water, WebP with alpha (decision 0017) | E | SF |
| `imagery-lakes` | raster | NAIP masked to lakes and inland water bodies of at least 0.5 km2, WebP with alpha (0017) | E | GY |
| `marine-lights` | vector | lights, beacons and buoys the chart lacks: `lights_list` (decision 0057, `gisnav.marine.lightlist`) | B | bahamas |
| `deep-contours` | vector | contours 50-5,000 m off the banks, z4-10: `deep_contours` and label points `deep_labels`, `predicted` 0 or 1 (0057, `gisnav.deepcontours`) | B | bahamas |
| `map-rocks` | vector | unverified rocks of a military map: `map_rocks`, `year`, `map_depth_m` (0057, `gisnav.maprocks`) | B | bahamas |
| `depth-warnings` | vector | water where another source contradicts our satellite depths: `depth_warnings`, `kind`, `why`, `src` (0061, `gisnav.depthwarn`) | B | bahamas |
| `coral-heads` | vector | single coral heads found in Sentinel-2 pictures, z10-14: `coral_heads`, `radius_m`, `big` 0 or 1, `area` (0064, `gisnav.coralheads`); hard bottom for the router; `routing/depth.pmtiles` z14 plane 2: bits 0-2 cells to the nearest hard bottom, bits 5-7 = 1 + cells to the nearest marked head, 0 = none within 7 | B | bahamas |
| `imagery-<subbox>-z<N>` | raster | sizing builds only, not shipped by default | E | sub-boxes |

A layer may be absent from a pack; the manifest lists what is present. A layer over 1.9 GiB ships split into
`<id>-1`, `<id>-2`, ... (consecutive zoom bands; a single zoom over the limit is split into column ranges). Each part is
an ordinary layer with its own `minzoom`, `maxzoom` and `bounds`; the style draws one layer per part, higher zooms on
top. The imagery layers are `optional`: they ship when `GISNAV_OPTIONAL_LAYERS` names the base id. Vector tiles are MVT (gzip) in PMTiles v3 with the
`vector_layers` metadata filled. Raster tiles: encoding is recorded per layer (`png`, `webp`, `jpg`, `terrarium`/`mapbox` for DEM).

### Vector source-layer names and attributes

All vector features carry: `src` (source id = file name in docs/sources/ without `.md`), `src_date` (ISO date of the source edition).

- `marine`: source-layers named after the S-57 object class in lower case: `lndare`, `coalne`, `depare`, `drgare`, `depcnt`,
  `soundg`, `boylat`, `boycar`, `boysaw`, `boyspp`, `boyisd`, `bcnlat`, `bcncar`, `bcnspp`, `bcnisd`, `lights`, `wrecks`,
  `obstrn`, `uwtroc`, `resare`, `fairwy`, `dwrtcl`, `navlne`, `rectrc`, `cblsub`, `cblohd`, `pipsol`, `bridge`, `achare`,
  `m_qual` (CATZOC overlay), `m_covr` (cell coverage, with `cscale` for the overscale indicator). Producer may add more.
  Extra attributes on every marine feature: `cell` (e.g. `US5FL14M`), `band` (1-6 = 3rd char of the cell name), `cscale`
  (compilation scale of the cell). S-57 attribute acronyms are kept in lower case where the style or inspect panel uses them.
- `contours`, `lake-bathy` depth contours: `ele_m` / `depth_m` (float), `ele_ft` / `depth_ft` (integer), `index` (bool).
- `land`: source-layers `transportation`, `trails`, `poi`, `campsites`, `protected` (PAD-US/agency ownership and
  designation), `boundaries`, `landcover`, `places`. Common attributes: `id` (stable, prefixed by src), `class`,
  `subclass`, `name`, plus kind-specific ones documented in a table appended to this file by workstream D.
  The table lives in [land-schema.md](land-schema.md).
- `inland-water`: source-layers `water` (polygons, with `water_class` = `charted` | `surveyed` | `uncharted`),
  `waterway` (lines), `structures` (locks, dams, low-head dams, gates, weirs), `bridges` (`clearance_m`, `clearance_ft`),
  `access` (ramps, marinas, fuel, put-ins/take-outs, portages), `zones` (no-wake, manatee, closed, non-motorized),
  `gauges` (`site_no` = USGS station id), `hazards` (rapids, diversions).

### Units

Metres internally. Depth and elevation features carry metres and feet (`*_m`, `*_ft`). Display: feet for land
contours, feet for depths. The manifest `units` block records this.

### Depth bands

One config file: `src/gisnav/config/depth_bands.yaml`, edges in feet `[0, 3, 6, 12, 30]` (bands 0-3, 3-6, 6-12, 12-30, 30+).
Marine and lake bathymetry both read it. Darker/bluer = shallower.

## 3. Styles

- Styles are generated by `gisnav.style.compose()` from fragments in `src/gisnav/style/fragments/<group>.json`.
- Sources use the placeholder `{PACK}` for the pack root: `"url": "pmtiles://{PACK}/tiles/marine.pmtiles"`, glyphs
  `"{PACK}/assets/glyphs/{fontstack}/{range}.pbf"`, sprite `"{PACK}/assets/sprites/sprite"`. The viewer and the app replace
  `{PACK}` with an absolute URL (`https://<laptop>:8443/packs/<id>` or a local `file://` path) before loading.
- Fragment file: `{"group": str, "sources": {...}, "layers": [...], "night": {"<layer id>": {paint overrides}}}`,
  optionally `"parts": [source id, ...]`: sources that may ship split (section 2); `compose()` writes one source and one
  layer per part present, zoom range and bounds from the manifest.
- Every layer has `metadata`:
  - `gisnav:order`: z-order band. 100 base fills (background, depth areas, land area) · 200 imagery · 300 land cover and
    ownership fills · 400 hillshade, slope · 500 inland water · 600 contours · 700 roads and trails · 800 marine lines ·
    900 marine points (soundings, hazards, aids, lights) · 1000 labels and POIs · 1100 overlays (overscale, CATZOC).
  - `gisnav:group` (toggle group shown in the layer list), `gisnav:display` = `base` | `standard` | `full`.
    Hazards, aids and depths are always `base`.
  - Optional `gisnav:legend`: either swatches `[{"label": str, "color": "#rrggbb"}]` or one text note (str). The web
    viewer shows the legend of the inferred layers as the one callout under its switches; every other legend is on its
    Symbols page (`viewer/glossary.json`, built by `python -m gisnav.glossary` from the fragments, the same for every
    pack).
- Style-level `metadata`: `gisnav:palette` (`day` | `night`) and `gisnav:presets`: `[{"id", "name", "groups": [...]}]`,
  written by `compose()` from `src/gisnav/config/presets.yaml` (owner item O4). A preset turns on exactly the listed
  groups (all present in the style) and turns every other group off. Viewers that do not know the key ignore it, so
  older viewers keep working.
- Hazard layers (rocks, wrecks, obstructions) use `icon-allow-overlap` and `icon-ignore-placement` and no `maxzoom`.
- Style-level `gisnav:landuse` (only packs built with decision 0065): the table for the land-use card, `sources` (code -> name, date, end, url),
  `units` (offices), `notes`, `parking`, `cals` (every `u_mot` calendar in the tiles). Layers of group `land use` carry
  `gisnav:landuse-state` (`y` `l` `n` `?`, `*` = all) and ship with a filter that matches nothing: the viewer sets the filter for the
  day. A viewer that does not know the key draws none of them. Value grammar: docs/land-schema.md.
- Style-level `gisnav:landrules` (only packs with land rules, decision 0066): the table for the land card and the wildlife closures: `sources`, `units`
  (offices), `entries` (rows per kind of land), `overlays`, `closures` (words and calendar), `labels`, `also`. Layers of group `land rules`; those of
  `closures` carry `gisnav:closure-state` (`all` closed to everyone, `part` a limit) and ship with a filter that matches nothing until the viewer sets the
  day. A viewer that does not know the key draws the hatch and the district lines and no closure. Grammar: docs/land-schema.md "Land rules".
- Fonts: Open Sans / Noto Sans glyph PBFs (OFL). Sprites generated from SVG in `src/gisnav/style/icons/`.

## 4. manifest.json

Required keys (schema is authoritative): `format_version`, `pack_id`, `pack_version` (semver; bump on any content
change), `created` (ISO datetime), `generator` (`name`, `version`, `git_commit`), `region` (`id`, `name`, `bbox`
[W,S,E,N], `sub_boxes`), `units`, `layers[]` (`id`, `file`, `kind`, `encoding`, `minzoom`, `maxzoom`, `bounds`,
`size_bytes`, `sha256`, `sources[]`), `sources[]` (`id`, `name`, `url`, `licence`, `edition`, `edition_date`,
`retrieved`; marine adds `cells[]` with `name`, `band`, `cscale`, `edition`, `update`, `issue_date`), `styles[]`,
`files[]` (every file in the pack except manifest.json: `path`, `size_bytes`, `sha256`), `total_bytes`. Format 0.1.0
also had `not_for_navigation: true`; readers ignore it. A layer whose own terms restrict use carries `licence` (0034
decision 2: `imagery-composite`, CC BY-NC-SA 4.0); a pack without such a layer has no non-commercial term. Optional: `routing.depth` (0.2.1) and `routing.tides` (0.2.2), described with their files in section 1.

## 5. Delivery API (LAN server, read by the viewer and the app)

- `GET /packs` -> `{"format_version": "0.1.0", "packs": [{"id", "name", "pack_version", "created", "total_bytes",
  "manifest_sha256", "manifest_url"}]}`, built from the manifests on disk.
- `GET /packs/<id>/manifest.json`; `GET /packs/<id>/<path>` for any file listed in `files[]`. Byte-range requests
  (`Range`, 206, `Accept-Ranges: bytes`); `ETag` = `"<sha256>"`.
- Diff-sync: the client fetches the manifest, compares `files[].sha256` with its local copy, downloads only changed
  files to a temp folder, verifies hashes, then swaps the pack in atomically.
- `GET /` serves the web viewer. HTTPS on port 8443 (mkcert certificate); LAN interfaces only.

## 6. Pipeline conventions

- `python -m gisnav build --region <id> --layers all|<group,...>`; `python -m gisnav serve`.
- Raw downloads: `$GISNAV_DATA/raw/<source-id>/` (default `data/`). Intermediates: `$GISNAV_DATA/work/<region>/<group>/`.
  Packs: `$GISNAV_PACKS/<region>/` (default `packs/`).
- Each workstream module `gisnav.<group>` exposes `STEPS` (see `gisnav.pipeline.Step`). Finished steps write a done
  marker and are skipped on re-run unless `--force`.
- Masks (built first): `$GISNAV_DATA/work/<region>/mask/mask.gpkg`, EPSG:4326, layers `land`, `marine`, `inland_water`,
  `seam`, `land_clip` (land within the region's land rule + 200 m), `marine_clip` (marine water + 200 m). Land layers clip to
  `land_clip`, marine layers to `marine_clip`.
- Every download is logged via `gisnav.fetch` to `$GISNAV_DATA/work/download-log.jsonl` (bytes downloaded); every pack
  layer's kept bytes come from the manifest. The size report joins the two.
