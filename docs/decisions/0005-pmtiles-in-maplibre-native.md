# 0005 PMTiles read directly by MapLibre Native iOS
Status: ACCEPTED (owner, 2026-11-28)
Date: 2026-11-28

## Context
Packs ship one PMTiles v3 archive per layer plus local glyphs and sprites (0001, docs/pack-format.md). The native
app must show them offline. 0001 kept MBTiles as the fallback in case MapLibre Native could not read PMTiles.

Checked 2026-11-28 against primary sources:
- Latest MapLibre Native iOS is 7.1.0 (2026-11-25), distributed as the Swift package
  `maplibre/maplibre-gl-native-distribution` tag 7.1.0 (binary MapLibre.dynamic.xcframework, checksum a1b648c7...).
  Releases: https://github.com/maplibre/maplibre-native/releases (GitHub API). 7.0.0 raised the minimum iOS to 15.5.
- PMTiles support arrived in iOS 6.10.0 (2025-01-09, PR #2882); later fixes in 6.14.0, 6.25.0, 6.27.0 (ambient
  cache for PMTiles), 6.28.0.
- The 7.1.0 docs (platform/ios/MapLibre.docc/PMTiles.md at tag ios-v7.1.0) list `pmtiles://file://` for "a file from
  the device filesystem", for vector, raster and raster-dem sources, in a style JSON or added in code.
- Source at ios-v7.1.0: `pmtiles_file_source.cpp` fetches header, directories and tiles as byte ranges through the
  resource loader; `local_file_source.cpp` percent-decodes `file://` URLs and passes the range to
  `requestLocalFile`, so archives are read by range, not loaded whole. Glyph URLs percent-encode the font stack
  (`resource.cpp`), which the file source decodes, so "Open Sans Regular" folders work. Sprites and styles also
  load from `file://`.

## Decision
Use the pack's PMTiles files directly. The app copies `styles/<palette>.json`, replaces `{PACK}` with the pack
folder's `file://` URL (percent-encoded, no trailing slash) and loads the result with `MLNMapView.styleURL`.
Sources become `pmtiles://file:///.../tiles/<layer>.pmtiles`; glyphs and sprites become `file:///.../assets/...`.
Pin MapLibre 7.1.0 exactly in ios/project.yml. No MBTiles conversion and no local tile server.

## Alternatives considered
- MBTiles via `mbtiles://`: supported for years, but needs a second pack format, a conversion step and extra disk.
  Kept as the fallback if PMTiles fails on the device.
- Small HTTP tile server inside the app serving the PMTiles: works with any MapLibre version, but adds code, a
  listening socket and background-lifecycle issues. Not needed.
- Convert to an MLNOfflineStorage database: MapLibre's own format, not shared with the web viewer.

## Consequences
One pack serves web viewer, LAN sync and the app unchanged. Unverified until the first device run: rendering of
every layer type from a real pack, raster-dem `encoding` from the style (docs say it must be set in the style JSON,
which our styles do), and performance on multi-GB archives. MapLibre 6.27+ writes PMTiles tiles to its ambient
cache (default size bounded); 7.1.0 adds `MLNSource.isVolatile` if that disk use needs to stop. If the device test
fails, switch to MBTiles via `mbtiles://` (pmtiles python package `pmtiles_to_mbtiles`, tested here on a small file).
