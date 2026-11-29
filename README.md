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

Phase 0 (prove the hard parts) done: see `docs/phase0-report.md` (verdicts, risks, owner actions) and
`docs/phase0-size-report.md`.

Quick start (Windows, Git Bash): `. scripts/env.sh`, then `python -m gisnav build --region south-florida --layers all`
and `python -m gisnav serve` (HTTPS on the LAN; phone setup in `docs/iphone-setup.md`). Tests: `python -m pytest`
(`-m "not slow"` for the fast set).
