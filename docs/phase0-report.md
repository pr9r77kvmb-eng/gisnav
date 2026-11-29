# Phase 0 report: prove the hard parts

Reader: the owner, deciding whether to start Phase 1 and with what scope. Date 2026-11-28. Details and sources of every
number: docs/phase0-log.md (timeline, defaults), docs/phase0-size-report.md (sizes), docs/sources/ (data), docs/decisions/
(10 PROPOSED records). **Not for navigation**: every chart view carries the label.

## Go / no-go per goal

| goal | verdict | evidence |
| --- | --- | --- |
| 1. Free data fetched, clipped, processed, packaged | **GO** | Both packs built and schema-valid: south-florida 0.1.6, 104.8 MB, 6 layers; greater-yellowstone 0.1.3, 380.5 MB, 6 layers. 23 sources, all keyless for what is used. 12.6 GB downloaded in total. From an empty cache on D: with one command each: SF 19.6 min, GY 25.9 min, 4.2 GB downloaded; layer sizes identical to the working packs (within 2 kB from OSM/agency data fetched later). That run found and fixed two clean-cache bugs. |
| 2. NOAA S-57 rendered with a usable chart style | **GO** | 176 ENC cells (bands 1-5), best band per zoom, hazards always drawn, US lateral/cardinal symbols, light labels, overscale and CATZOC overlays, day/night. marine.pmtiles 31.6 MB. Screenshots: Key West harbor day/night, Biscayne Bay. Independent check from the raw cells: all 3316 finest-band hazards present at z4, z6, z8, z10, z12, z14 after one seam fix; now a permanent test. |
| 3. Packs display on the iPhone over Wi-Fi from this laptop | **GO on desktop, phone untested** | LAN server with Range/ETag, HTTPS (mkcert); real packs render in Chromium over HTTPS with no style errors; service worker keeps viewed tiles offline (desktop). The iPhone steps (trust the CA, GPS dot, Wi-Fi-off test) are owner steps in docs/iphone-setup.md. |
| 4. Native app built in the cloud, installed with a free Apple ID | **READY, not proven** | ios/ (SwiftUI + MapLibre Native 7.1.0, reads pmtiles://file:// per its source), XcodeGen spec, Actions workflow producing an unsigned IPA, install guide. Never compiled: the first workflow run is the compile check. |

## What was built

- `python -m gisnav build --region <id> --layers all` (mask, marine, terrain, land, inland, assemble; re-runs skip
  finished steps and reuse the download cache) and `python -m gisnav serve` (HTTPS on the LAN IP, /packs index,
  web viewer). `--layers imagery` runs the imagery sizing study.
- Pack contract 0.1.0: docs/pack-format.md + schemas/manifest.schema.json (per-cell ENC editions, units, hashes).
- Web viewer: layer toggle and reorder, base/standard/full levels, day/night, tap-to-inspect, GPS dot, boat NMEA
  position and AIS targets over a WebSocket bridge, "Not for navigation" banner.
- NMEA 0183/AIS codecs, LAN simulator (Biscayne Bay track + AIS targets), bridge; docs/nmea-input.md.
- Tests: full suite passes with one expected skip (GY has no marine layer), including a 59 s end-to-end run on a tiny
  Biscayne box and the raw-ENC hazard completeness test.

## Measured numbers that drive decisions

- Pack sizes without imagery: SF 104.8 MB, GY 380.5 MB (GY terrain is 317 MB of it: hillshade 134.9, contours 104.0,
  slope 78.1).
- Imagery (NAIP WebP q85, z10..cap): GY z15 1.4 GB (quartile range 0.61-1.9), SF land z15 0.39 GB, SF shallow z17
  0.62 GB. Recommended caps give SF 1.12 GB and GY 1.78 GB (target under 2 GB each; GY could reach 2.28 GB at the upper
  quartile).
- Encodings: hillshade WEBP 5-7x smaller than PNG; slope raster 3.3x smaller than vector; land max z13 43 % smaller
  than z14; GDAL and Planetiler within 3 % on size, Planetiler ~8x faster.
- Mask: SF land 16,122 km2 from ENC; independent OSM cross-check found no missing islands (differences are mangrove
  and tidal-flat classification, 94-184 km2).
- LAN server on loopback: 586 MB/s single HTTPS range read; 531 tile-sized requests/s. Wi-Fi throughput not measured.

## Risks (ranked)

1. **iOS app never compiled.** Swift written without a compiler; several APIs flagged as uncertain in the log (17:50).
   Mitigation: first workflow run; budget about 190 macOS minutes/month on a private repo.
2. **WebP on iPhone.** Hillshade, slope, imagery and the masked shallow layer are WebP; MapLibre Native iOS decoding
   (and raster-dem values through ImageIO) is unverified. Fallback: JPEG/PNG by config, sizes per the size report.
3. **Free Apple ID expiry.** The app stops opening after 7 days without a refresh, which needs internet. Trips longer
   than a week offline need a plan (refresh just before leaving; keep the web viewer as fallback).
4. **Chart safety details.** Labels can displace soundings of any depth (hazard, aid and light symbols never are);
   depth-in-feet snaps up to 0.17 ft deeper to recover charted feet; SF land contours are NAVD88, chart depths MLLW.
   Shallow imagery, when switched on, covers the depth shading. All documented; planning only.
5. **Imagery extrapolation** comes from one sub-box per region; GY at z15 could exceed 2 GB.
6. **Data gaps:** lake depths only for Yellowstone Lake (Palisades 2022 survey needs a manual browser download);
   no lake motor-zone GIS; half of the SF shallow mask has no NAIP coverage.
7. **Service-worker offline mode** is desktop-only evidence; iPhone Safari home-screen behaviour is untested.

## Proposed Phase 1 scope

1. Owner: push to a private GitHub repo, run the iOS workflow, fix compile errors until an IPA installs via Sideloadly.
2. On the phone: render one real pack offline in the native app (checks PMTiles + WebP), GPS dot, sync from laptop.
3. Decide the caps (size report section 4) and build full-region imagery at the chosen caps (land z15 first).
4. A duplicate-band test from raw ENC for lines and aids (hazards are covered; the LNAM test cannot see one object
   charted in two bands).
5. Robustness: all-water tiny bbox in terrain, Planetiler for OSM land tiles (8x faster), per-region style tuning
   (POI clutter, duplicated peak elevations from NPS labels).
6. NMEA in the native app against the simulator; Bluetooth GNSS later.

## Owner actions

- Accept or change the PROPOSED decisions 0001-0010 (docs/decisions/INDEX.md).
- Desktop HTTPS trust: run `mkcert -install` (CAROOT=data/certs/ca), and allow python.exe on Private networks at the
  firewall prompt the first time `python -m gisnav serve` binds the LAN IP.
- iPhone: follow docs/iphone-setup.md (install and trust the CA profile, test GPS dot and Wi-Fi-off).
- GitHub: create a free account if needed and a private repo, push, run the workflow (docs/ios-build-and-install.md);
  then Sideloadly and SideStore steps.
- Choose: imagery caps and WebP q85 vs q75; whether GeoPackages ship to the phone; WSL2/Tippecanoe (recommended: no).
- Optional: download the Palisades Reservoir 2022 survey from usbr.gov in a browser.
