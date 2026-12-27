# Offline GIS + Marine Nav

Personal offline map platform for iPhone: land topo, hillshade, trails, campsites, land ownership, NOAA charts and depths, built from free public data. No paid SDKs, no subscriptions.

Viewer: https://pr9r77kvmb-eng.github.io/gisnav/ (add it to the Home Screen; it works fully offline).

<a href="https://pr9r77kvmb-eng.github.io/gisnav/demo/"><img src="docs/demo/poster-play.jpg" width="220" alt="Watch the 2-minute demo"></a>

Demo video (2:30): https://pr9r77kvmb-eng.github.io/gisnav/demo/ shows the install, pack download, offline use, a trail route and track near Jackson Hole, a sea route in the Bahamas, GPS speed and course, and the compass rose.

## How it fits together

- **This laptop (Windows)** is the master data store. A Python pipeline builds one *region pack* per area into `packs/<region>/`.
- **Region pack** = PMTiles (vector + raster/terrain) + GeoPackage features + MapLibre `style.json` + `manifest.json`.
- **Pack hosting**: bundles go to GitHub Releases (decision 0014) and download through a free Cloudflare Worker
  (0031); steps in `docs/release-packs.md`. In the viewer: Menu > Storage > Get packs online.
- **Web viewer** (src/gisnav/viewer, GitHub Pages, packs stored on the phone) is the only supported app (decision 0025).
  Menu > Storage > Check for app update updates the Home Screen app in place and keeps the packs; Update all packs
  fetches newer pack versions (0042). The native iPhone app in `ios/` is frozen and unsupported. QField is the
  fallback viewer.

## Packs (release data-2026.12)

| Region | Version | Size |
| --- | --- | --- |
| South Florida (marked channels; water routes prefer them; readable charted depths; Haulover Inlet - Bimini and - West End passages with magnetic courses) | 0.1.26 | 1,204 MB |
| Bahamas (satellite-derived depths, composite imagery to 800 m past the bank edge, coral-avoiding routes; routes use the satellite depth less 1 ft, flagged within 1.5 ft; owner channels; inferred depths where no charted reading within 250 m; the router uses inferred and GEBCO deep-water depths where the chart is no help (0051); the Haulover passages; the Bimini - Chub Cay line on the owner's red line; the Bimini - Morgan's Bluff and Bimini - Andros crossing owner lines; GEBCO deep water bridged along the owner's lines; bank connectors for the whole Bahamas; routes on the channel network traced from imagery over the whole bank, kept inside the reef where the Allen Coral Atlas maps one, round drying banks; the owner's South Bight lines across Andros; depths trained on two outside depth sets as well; marked coral heads with 1 ft more water at the router; yellow warnings where another source contradicts our depths; lights, beacons and unverified rocks; deep contours) | 0.1.27 | 1,478 MB |
| Greater Yellowstone | 0.1.14 | 1,031 MB |
| Canyon Country | 0.1.10 | 1,409 MB |
| Sierra Nevada and Lake Tahoe | 0.1.6 | 1,525 MB |
| Salish Sea and Cascades (Puget Sound, San Juan Islands, Olympic, North Cascades, Mount Rainier, Mount Baker; aerial imagery over coastal water under 20 ft (US side) and lakes; marked channels, water routes prefer them; built by the shared marine and land pipelines, decision 0056; known limit: the trail network is 85 % one piece) | 0.1.9 | 1,806 MB |

Regions are defined in `regions/regions.yaml`. Phase 5 (`salish-cascades`, Washington: Salish Sea, Olympics and
North Cascades) is built under decision 0040 and released as 0.1.7; lessons from Phases 1-4 are in `docs/phase5-lessons.md`.

## Status

Current state, open items and the owner queue: `docs/STATE.md`. Decisions: `docs/decisions/INDEX.md`.

Quick start (Windows, Git Bash): `. scripts/env.sh`, then `python -m gisnav build --region south-florida --layers all`.
Tests: `python -m pytest` (`-m "not slow"` for the fast set).
