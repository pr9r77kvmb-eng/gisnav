# Region pack format (contract)

Format version: **0.2.0** (0.1.0 packs still validate; 0.2.0 removed `not_for_navigation`, decision 0013). Readers: every pipeline workstream, the web viewer, the LAN server, the iOS app.
Machine-checkable part: `schemas/manifest.schema.json`. A change to this file bumps the format version.

## 1. Directory layout

```
packs/<region-id>/
  manifest.json                 # see section 4; validated by schemas/manifest.schema.json
  styles/day.json               # MapLibre style v8, day palette
  styles/night.json             # night palette (dimmed, no white backgrounds)
  tiles/<layer-id>.pmtiles      # one PMTiles v3 archive per layer (table below)
  features/<name>.gpkg          # GeoPackage per layer group (marine, land, inland-water), trimmed attributes for inspect / QField
  assets/glyphs/<fontstack>/<start>-<end>.pbf
  assets/sprites/sprite.json, sprite.png, sprite@2x.json, sprite@2x.png
  search/names.json             # optional offline name index (below); listed in files[] like any other file
  routing/trails.json           # optional route-planning network (below, decision 0018)
```

`search/names.json` (owner item O2, written by `gisnav.search` in the assemble step):
`{"version": 1, "kinds": [[id, label], ...], "names": [[name, kind index, lon, lat], ...]}`. Lines and areas add
their bbox: `[name, kind, lon, lat, w, s, e, n]`. One entry per name, kind and place: same-name points within 300 m
(places 3 km) and same-name lines or areas within 5 km are merged. It holds only named features of the pack (places,
peaks, lakes, rivers, sea areas, islands, protected areas, trails, trailheads, campsites, ramps and marinas, aids and
lights, dams, bridges, some OSM points); no addresses. A pack without it simply has no search.

`routing/trails.json` (owner item O5, decision 0018, written by `gisnav.routing` in the assemble step): a noded walking
network. `{"version": 1, "scale": 100000, "classes": ["trail", "track", "road", "connector", "major"], "names": [...],
"nodes": [lon0, lat0, lon1, lat1, ...], "edges": {...}, "stats": {...}}`. Coordinates are integers of 1/scale degree.
`edges` is columnar, one entry per edge in every array: `u`, `v` (node indices), `len` (metres), `cls` (index into
`classes`), `name` (index into `names`, -1 none), `diff` (0 unknown, 1-6 as the trails `difficulty`), `up`, `down`
(metres of ascent and descent from u to v), `geom` (flat dx, dy deltas from node u through each further vertex; the last
vertex is node v exactly) and `ele` (metres at each vertex including both ends, null where the DEM has no value).
A pack without it simply has no route network: the planner then joins points with straight lines.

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
  - Optional `gisnav:legend`: either swatches `[{"label": str, "color": "#rrggbb"}]` or one text note (str). The
    viewers show it under the layer's group while the group is on.
- Style-level `metadata`: `gisnav:palette` (`day` | `night`) and `gisnav:presets`: `[{"id", "name", "groups": [...]}]`,
  written by `compose()` from `src/gisnav/config/presets.yaml` (owner item O4). A preset turns on exactly the listed
  groups (all present in the style) and turns every other group off. Viewers that do not know the key ignore it, so
  older viewers keep working.
- Hazard layers (rocks, wrecks, obstructions) use `icon-allow-overlap` and `icon-ignore-placement` and no `maxzoom`.
- Fonts: Open Sans / Noto Sans glyph PBFs (OFL). Sprites generated from SVG in `src/gisnav/style/icons/`.

## 4. manifest.json

Required keys (schema is authoritative): `format_version`, `pack_id`, `pack_version` (semver; bump on any content
change), `created` (ISO datetime), `generator` (`name`, `version`, `git_commit`), `region` (`id`, `name`, `bbox`
[W,S,E,N], `sub_boxes`), `units`, `layers[]` (`id`, `file`, `kind`, `encoding`, `minzoom`, `maxzoom`, `bounds`,
`size_bytes`, `sha256`, `sources[]`), `sources[]` (`id`, `name`, `url`, `licence`, `edition`, `edition_date`,
`retrieved`; marine adds `cells[]` with `name`, `band`, `cscale`, `edition`, `update`, `issue_date`), `styles[]`,
`files[]` (every file in the pack except manifest.json: `path`, `size_bytes`, `sha256`), `total_bytes`. Format 0.1.0
also had `not_for_navigation: true`; readers ignore it.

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
