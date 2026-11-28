# Offline GIS + Marine Nav

Personal offline map platform for iPhone: land topo, hillshade, trails, campsites, land ownership, NOAA charts and depths, built from free public data. No paid SDKs, no subscriptions.

**Not for navigation.** Chart layers are for planning only.

## How it fits together

- **This laptop (Windows)** is the master data store. A Python pipeline builds one *region pack* per area into `packs/<region>/`.
- **Region pack** = PMTiles (vector + raster/terrain) + GeoPackage features + MapLibre `style.json` + `manifest.json`.
- **iPhone** receives packs over Wi-Fi from a local server on this laptop (no cloud).
- **iPhone app** (Swift + MapLibre Native) is built on GitHub's cloud Macs and installed with a free Apple ID via Sideloadly/SideStore. QField is the fallback viewer.

## Test regions

See `regions/regions.yaml`: `south-florida` (marine-heavy) and `greater-yellowstone` (land-only).

## Status

Phase 0 (prove the hard parts) not started. Start it with `docs/phase0-prompt.md`.
