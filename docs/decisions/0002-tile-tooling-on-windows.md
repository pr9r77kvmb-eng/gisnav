# 0002 Vector tile tooling on Windows: GDAL PMTiles writer (Planetiler as the fast alternative)
Status: ACCEPTED (owner, 2026-11-28)
Date: 2026-11-28

## Context
Vector layers (land, inland water, contours, marine) must become MVT-in-PMTiles on the Windows laptop, without
admin installs. Candidates: GDAL's MVT/PMTiles writer (GDAL 3.13.3, in the conda env), Planetiler 0.10.2 (Java 21,
single jar, user-level), and Tippecanoe (the reference tool, but Linux/macOS only: on Windows it needs WSL2 = admin
rights + reboot, so it needs owner approval and was not installed). Requirements: per-feature min zoom (thinning),
visual-error simplification, no silent loss of point features (campsites, hazards), deterministic and re-runnable,
measured size.

## Measurement (greater-yellowstone land layer, identical input)
Input: the merged land layers (173k features: 41k road, 12k trail, 8.6k POI, 3.4k campsite, 1.6k PAD-US, 106k
land-cover polygons), trimmed attributes, per-feature `mz`; same tolerances (4 tile units = 0.25 px at 256 px below
max zoom, 1 unit at max zoom); no extra dropping. Laptop: 24 logical cores. Script: `python -m gisnav.land.bench
greater-yellowstone` (results in data/work/greater-yellowstone/land/bench/bench.json).

| run | z4-13 size | wall time | z4-14 size | wall time |
| --- | --- | --- | --- | --- |
| GDAL ogr2ogr -f PMTiles (CONF per-zoom input layers, target_name) | 35.45 MB | 66.8 s | 62.69 MB | 109.8 s |
| Planetiler generate-custom, same tolerances, min_size 0 | 34.58 MB (-2.5 %) | 8.5 s | 64.65 MB (+3.1 %) | 11.9 s |
| Planetiler defaults (0.1 px tolerance, 1 px min size) + merge_polygons on fills, no ids on land cover | 38.48 MB | 70.7 s | 66.87 MB | 57.2 s |

Per source-layer (z4-13, GDAL / Planetiler-equiv, MB): landcover 20.37 / 19.58, transportation 4.81 / 4.77,
trails 4.62 / 4.43, protected 3.30 / 3.41, poi 1.10 / 1.15, campsites 0.63 / 0.65, boundaries 0.54 / 0.53,
places 0.06 / 0.06. Tile counts per zoom are identical (1 / 1 / 2 / 6 / 12 / 24 / 77 / 260 / 1000 / 3879-3881),
so both honour the per-feature min zoom. GDAL's largest z13 tile: 79 KB (MAX_SIZE 500 KB never triggered).

## Decision
Use GDAL's PMTiles writer for Phase 0 vector layers: input split into one OGR layer per min zoom, mapped to one MVT
layer with the CONF `target_name`, `SIMPLIFICATION` / `SIMPLIFICATION_MAX_ZOOM` in tile units. It is already in
the environment and used the same way by the contours workstream, needs no second schema language, and the output
size is within 3 % of Planetiler. Keep Planetiler (already installed) as the drop-in alternative when build time
matters: it was 8-9x faster on the same input with the same sizes; `gisnav.land.bench` holds a working schema
generator. Do not install WSL2/Tippecanoe for Phase 0.

## Alternatives considered
- Planetiler for production: fastest (8.5 s vs 67 s) and marginally smaller at z13, but needs a YAML schema kept in
  sync with the Python attribute lists, and its defaults (min_size 1 px) drop small features silently unless set to
  0 per layer. Its per-tile merging (`merge_polygons`) did not shrink these tiles (they grew, because its default
  tolerance is finer). Revisit if packs grow to whole states (build time) or if OSM is read straight from the PBF.
- Tippecanoe in WSL2: not measured (not installed; needs admin + reboot). From its documentation it is the most
  capable size optimiser (--drop-densest-as-needed, --coalesce-densest-as-needed, shared-edge simplification), but
  those options drop or merge features by density, which would need per-layer exceptions for campsites and
  hazards. The measured GDAL/Planetiler sizes leave no clear gap for it to close on this data; owner approval for
  WSL2 is not requested.
- GDAL MBTiles then `pmtiles convert`: one extra step for the same tiles; the direct PMTiles writer works.

## Consequences
- Builds take about a minute per region for the land layer on this laptop; acceptable for Phase 0.
- Feature thinning lives in our own `mz` rules (gisnav.land), not in the tiler, so the tool can be swapped.
- The weakest point is GDAL's MAX_SIZE behaviour (it lowers precision or drops features in an over-full tile without
  an error); the size stats record the largest tile per zoom so a near-limit tile is visible.
- If the owner later approves WSL2, rerun the same input through Tippecanoe and compare with this table.

## Owner ruling (2026-11-28)
No WSL2/Tippecanoe. GeoPackages stay off the phone pack by default (GISNAV_SHIP_FEATURES=1 to include later).
