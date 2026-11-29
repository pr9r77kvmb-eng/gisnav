# 0001 Region pack format: PMTiles + GeoPackage + MapLibre style + manifest
Status: ACCEPTED (owner, 2026-11-28)
Date: 2026-11-28

## Context
One region pack must work in a desktop browser, in iPhone Safari over Wi-Fi, in a native MapLibre app offline,
and (as a fallback) in QField. Packs must be small, diff-syncable over the LAN and self-describing (editions, units).

## Decision
Format 0.1.0 as specified in docs/pack-format.md: one PMTiles v3 archive per layer (MVT vector, PNG/WEBP/JPEG or
terrain-RGB raster), GeoPackage per feature group for full attributes, day and night MapLibre styles with a `{PACK}`
placeholder, local glyphs and sprites, and a manifest.json validated by schemas/manifest.schema.json that lists every
file with size and SHA-256. Sync compares hashes file by file.

## Alternatives considered
- MBTiles (SQLite): mature, read by every MapLibre build, but not range-readable over HTTP, so the web viewer would need a
  tile server. Kept as the fallback if MapLibre Native cannot read PMTiles (see the native PMTiles record).
- One combined PMTiles per pack: fewer files, but any change re-downloads everything and layers cannot be dropped.
- Raw GeoJSON/GeoPackage only: no tiling, too slow on a phone for region-sized data.

## Consequences
Per-layer files make the size report and diff-sync simple. Styles must be rewritten at load time to replace `{PACK}`.
A format change bumps format_version and the schema `$id`.
