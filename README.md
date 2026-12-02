# Offline GIS + Marine Nav

Personal offline map platform for iPhone: land topo, hillshade, trails, campsites, land ownership, NOAA charts and depths, built from free public data. No paid SDKs, no subscriptions.


## How it fits together

- **This laptop (Windows)** is the master data store. A Python pipeline builds one *region pack* per area into `packs/<region>/`.
- **Region pack** = PMTiles (vector + raster/terrain) + GeoPackage features + MapLibre `style.json` + `manifest.json`.
- **iPhone** receives packs over Wi-Fi from a local server on this laptop (no cloud).
- **Web viewer** (src/gisnav/viewer, GitHub Pages, packs stored on the phone) is the only supported app (decision 0025). The native iPhone app in `ios/` is frozen and unsupported. QField is the fallback viewer.

## Test regions

See `regions/regions.yaml`: `south-florida` (marine-heavy), `greater-yellowstone` (land-only), `bahamas`
(Phase 2; satellite-derived depths on branch `bahamas-sdb`, decision 0032, `docs/handoff-bahamas-sdb.md`), and the Phase 3 packs `canyon-country` and `sierra-tahoe` (template regions, decision 0028;
state in `docs/handoff-phase3.md`).

## Status

Phase 0 (prove the hard parts) done: see `docs/phase0-report.md` and `docs/phase0-size-report.md`.

Phase 1 in progress; the item table with every item's status is `docs/phase1-issues.md`. Done so far:
- web viewer works fully offline (packs stored on the phone, GitHub Pages origin; decision 0011), with tracking
  (0012), layer presets, an ownership legend and offline name search;
- disclaimers removed (0013);
- USGS-topo land style with trails on top (0015) and label de-duplication (0016);
- a duplicate-band test for chart aids and lines.

Open: the iPhone tests (`docs/iphone-setup.md` G and H), full packs with water imagery (0017), pack hosting on
GitHub Releases (0014), and the QGIS/QField gate.

Quick start (Windows, Git Bash): `. scripts/env.sh`, then `python -m gisnav build --region south-florida --layers all`
and `python -m gisnav serve` (HTTPS on the LAN; phone setup in `docs/iphone-setup.md`). Tests: `python -m pytest`
(`-m "not slow"` for the fast set).
