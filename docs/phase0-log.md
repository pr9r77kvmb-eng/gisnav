# Phase 0 log

Times are local (Windows laptop clock), taken from the matching commit times. Defaults chosen by Claude Code are marked DEFAULT.

## 2026-11-28

- 17:02 Machine check. Windows 11 Home 10.0.26300 (build 26300). CPU Intel Core Ultra 9 275HX, 24 cores / 24 threads. RAM 63.4 GB (51.2 GB free). GPUs: NVIDIA GeForce RTX 5090 Laptop (driver 32.0.16.2114), Intel Graphics (32.0.101.8860). Disk free: C: 422.2 GB, D: 864.3 GB. Present: git 2.56.0, Python 3.12 (python.org), winget, wsl.exe stub (WSL2 not set up). Missing: conda, Java, Node, gh, mkcert, pmtiles, GDAL.
- 17:04 `git init -b main`; skeleton committed. Added `.claude/worktrees/` to .gitignore (agent worktrees live there).
- 17:05 DEFAULT: data and packs stay under the repo (`data/`, `packs/` on C:, 422 GB free, above the 150 GB guard). The pipeline reads `GISNAV_DATA` / `GISNAV_PACKS` env vars so a later move to D: needs no code change, and so agent worktrees share one download cache.
- 17:05 DEFAULT: toolchain installs are user-level only (no admin): Miniforge in `%USERPROFILE%\miniforge3`, single binaries in `%USERPROFILE%\gisnav-tools`.
- 17:05 Workstream A (source scout) launched.
- 17:09 Toolchain (user-level, no admin). Miniforge conda 26.9.4; env `gisnav` from environment.yml: Python 3.12, GDAL 3.13.3
  (PMTiles, MVT, S57 with SPLIT_MULTIPOINT, GPKG, COG create: all YES), rasterio 1.5.2, geopandas 1.2.0, shapely 2.2.0,
  pyogrio 0.13.0, pyproj 3.8.0, numpy 2.5.5, scipy 1.18.1, fastapi 0.165.0, uvicorn 0.55.0, osmium-tool 1.19.1,
  pyosmium 4.3.2, OpenJDK 21.0.13 (Zulu), rio-rgbify 0.4.0, pmtiles (py) 3.8.1, mercantile 1.2.1, CairoSVG 2.9.1,
  Pillow 13.0.0, playwright 1.65.2, pytest 9.2.0. Binaries in %USERPROFILE%\gisnav-tools: go-pmtiles 1.31.2,
  mkcert 1.4.4, Planetiler 0.10.2 (jar), spreet 0.14.0 (sprites). Activation: `. scripts/env.sh` (bash) or
  `. .\scripts\env.ps1`.
- 17:09 DEFAULT: Tippecanoe not installed (needs WSL2 = admin + reboot). Native path: GDAL MVT/PMTiles writer and
  Planetiler for OSM; revisit only if the size report shows GDAL tiles are materially larger.
- 17:09 Pack contract written: docs/pack-format.md, schemas/manifest.schema.json, package skeleton (pipeline step registry,
  cached fetch with byte log, manifest writer/validator, style composer), contract tests (4 pass).
- 17:13 Owner edited the brief: Workstream H (NMEA over Wi-Fi) and a position-source decision record added. Launched H; asked F (server/viewer) and G (iOS) to add NMEA hooks. Message format for the bridge set in H's brief.
- 17:20 H merged. NMEA codecs + AIS (types 1/2/3/5/18/19/24), simulator (UDP/TCP, LAN-only), bridge /nmea/ws; 20 tests pass.
  Defaults: stale after 5 s; return to higher-priority source after 10 s valid; UDP port 10110. pynmea2 1.19.0 and pyais
  3.3.1 installed as test oracles (dev only). Unverified: iOS UDP broadcast receive on a free Apple ID (design is TCP client /
  UDP unicast first); gateway default ports from search snippets only.
- 17:22 A (source scout) done: 23 sources in docs/sources/, all keyless for what is used (RIDB bulk CSV export is keyless;
  only the RIDB REST API needs a key). SF ENC: 176 cells (band 1:1, 2:2, 3:8, 4:55, 5:110, 6:0), per-cell zips. Topobathy:
  BlueTopo covers Keys + Dry Tortugas at 4 m; CUDEM stops at 24.5 N (misses Tortugas); 3DEP 1 m Keys topobathy 2019.
  Lake bathymetry: only Yellowstone Lake (USGS SIM 2973, survey 1999-2002). Blocked to scripts: navcen.uscg.gov,
  sciencebase.gov, PAD-US download page, gis1.usgs.gov. Not found: FWC boat ramps (OSM slipways used), Everglades Wilderness
  Waterway route as data, lake motor-zone data.
- 17:30 F merged. Server: LAN IP (192.168.1.154 today) + 127.0.0.1, private-range clients only, manifest-listed files only,
  Range/ETag/304. Localhost Range throughput 100 MB file: single request 821 MB/s HTTP, 586 MB/s HTTPS; 1 MB ranges
  258/180 MB/s; tile-sized random ranges 730/531 req/s. Service worker: after one warm visit, viewed tiles, styles, glyphs
  render with the server stopped; unviewed zooms blank (headless Chromium, HTTP 127.0.0.1 because Chromium will not
  register a SW over an untrusted cert). MapLibre GL JS 6.18.0, pmtiles JS 4.5.0 vendored. Glyphs: Open Sans is
  Apache-2.0 (brief said OFL). mkcert CA in data/certs (not installed in the Windows trust store: owner action).
  Assemble now calls build_assets and adds the glyph source entry.
- 17:50 G merged (not compiled; first Actions run is the compile check). MapLibre Native iOS 7.1.0 (2026-11-25) reads
  pmtiles://file:// directly (since 6.10.0); local glyphs/sprites OK. Runner macos-26, Xcode 26.6. Private repo: about
  190 macOS minutes/month on Free ($12 included, $0.062/min); public repo free. Free Apple ID: 3 apps (SideStore counts),
  10 app IDs/7 days, 7-day expiry, refresh needs internet. NMEA in app: TCP or UDP unicast (broadcast needs the multicast
  entitlement, TN3179). QField opens the GeoPackages; raster PMTiles not readable (GDAL 3.13.3), vector PMTiles not in
  QGIS 4.4: convert with pmtiles_to_mbtiles. Defaults: bundle id local.gisnav.offline, iOS 16 minimum, ZIPFoundation 0.9.21.
- 17:50 D2 merged. Water classes SF: charted 454 polys 61.9 km2, surveyed 3 (0.05 km2), uncharted 11,320 (385.9 km2);
  GY: surveyed 1 (Yellowstone Lake 341.7 km2), uncharted 20,790 (651.9 km2). Tiles SF 6.09 MB, GY 26.4 MB (waterway lines
  dominate). Downloads 166 MB (160 MB NHD). Defaults: charted = inside ENC DEPARE/DRGARE bands 3-6; clearance only from ENC
  VERCLR/VERCCL or OSM seamark clearance (road maxheight is deck height, not used); low-head dams always-visible hazards;
  ephemeral streams not tiled. Corrections: FWC boat ramps exist (259 in SF box, keyless; fwc-boating.md updated); pack
  feature file named features/inland-water.gpkg (pack-format.md wording relaxed). Open: ENC bridges in both marine and
  inland layers (dedupe at integration); NHD DamWeir lines near Wilson may be levees (unverified); NPS lake boating zones
  only as PDFs (Everglades zones exist as GIS).
- 17:51 B merged. Masks: SF land from ENC LNDARE (best band per location; bands 3-5 cover the whole box) because it lines
  up with the chart seam; land 16,122 km2, marine 55,094, inland water 147 (first pass), land_clip 16,598, marine_clip
  55,936. Cross-check: ENC land in the 4 counties 15,511 km2 vs Census TIGER county land area 15,755 (-1.6 %; ~+2.4 %
  like-for-like after removing Collier north of the box). GY mask = whole box. must_contain: all 11 places inside (OSM
  Nominatim; Green River Lakes 43.31 N, -109.86). Marine: 176 per-cell zips (21 MB) + catalog 10.5 MB; editions match DSID
  for all cells. marine.pmtiles 29.9 MB z3-14 (z14 16.1 MB, z13 8.0 MB); full build 1.6 min. Defaults: band/zoom 1:z0-6,
  2:z7-8, 3:z9-10, 4:z11-12, 5:z13-14, finer-band fallback; hazards from the finest band at every zoom; soundings unthinned
  (shoaler placed first); m->ft snaps to whole ft within 0.17 ft (NOAA 9.1 m = 30 ft); depth shading by DRVAL1. Marine
  features keep ENC LNDARE as base fill (covers box land outside the 4 counties). Follow-up sent: band 5 from z12, lean
  marine.gpkg (full copy was 100.8 MB). Test-only packages: mapbox-vector-tile 2.2.0, protobuf, pyclipper.
- 17:56 B follow-up merged: band 5 from z12 (z12 3.83 -> 5.20 MB; marine total 31.6 MB). Lean marine.gpkg 81 MB (full 101 MB in data/work). DEFAULT: GeoPackages (features/) are not listed in the phone pack manifest (QField/laptop companion); GISNAV_SHIP_FEATURES=1 includes them. Owner to decide.
- 18:04 Independent check of the SF mask (verifier agent, did not see the mask code; OSM coastline polygonised from the
  Florida extract, TIGERweb counties). No break found: areas match to 0.1 km2; land/marine overlap 0.0 km2; box fully
  covered. Mask land vs OSM land: 184 km2 OSM-only, 94 km2 mask-only (land only); 108/24 km2 after removing features
  < 100 m wide; disagreements are mangrove / tidal-flat classification in Florida Bay (largest -80.559, 25.227, 12.7 km2),
  not missing islands. marine_clip has ~59 km2 > 1 km inside the OSM coastline: Fort Lauderdale and Miami tidal canals,
  mangrove channels (charted water; expected). land_clip outside counties +200 m: 0.81 km2 of < 5 m slivers.
- 18:28 C merged. GY: hillshade 134.9 MB (z14 92.7), contours 104.0, slope 78.1, terrain-RGB 48.3 (optional), lake-bathy
  0.46 -> 365.8 MB (317.4 without terrain-RGB; capping hillshade/slope/contours at z13 gives 164.8 MB but z14+ is
  visibly softer). SF: hillshade 11.5, contours 23.0, terrain-RGB 5.2, topobathy (biscayne) 7.6 -> 47.4 MB. Downloads:
  3DEP 2,485 MB transferred / 1,681 kept; CUDEM 164 / 124; 1 m lidar test 36 MB. Defaults (decision 0009): z14 grid cubic
  from 1/3", lower zooms 2x averages; hillshade WEBP q80 (5-7x smaller than PNG); slope WEBP lossless (vector 3.3x
  bigger); 1 m lidar not used (only helps z15+); topobathy = CUDEM 1/9" (BlueTopo has values on only 22 % of land).
  Lake bathymetry: only Yellowstone Lake (NPS DataStore 1021256, 10 m interval, metadata 1987); Palisades has a 2022 USBR
  survey (445 MB) that usbr.gov blocks to scripts (owner browser download if wanted). Style order checked: topobathy
  relief (100) sits above depth areas and below ENC land fill (103), so land relief comes only from the land hillshade.
  Open: WEBP decode in MapLibre Native iOS unverified (fallback JPEG/PNG by config).
- 18:31 E merged. NAIP WY 2024 0.6 m, FL 2025 0.3 m (Planetary Computer STAC + anonymous SAS, no account). Downloads
  8.1 GB (over the ~5 GB soft target I set; under the 20 GB / 100 GB guards; accepted, recorded here). z10-15 built in
  full; z16/z17 sized from stratified block samples (CI < 3 %). WebP q85 chosen (5-9 % smaller than JPEG q85, better
  SSIM); WebP q75 is 34 % smaller, misses the 0.005 SSIM rule by 0.0002-0.007 (owner call). Extrapolated, cumulative
  z10..cap, GB: GY z14 0.36 / z15 1.4 / z16 5.6 / z17 19; SF land 0.10 / 0.39 / 1.6 / 6.0; SF shallow 0.01 / 0.04 /
  0.15 / 0.62. Shallow (< 20 ft) mask 13,301 km2, only ~50 % inside any NAIP footprint. NAIP no-data (0,0,0) treated as
  transparent.
- 18:31 DEFAULT: optional layers (imagery-*, terrain-rgb) are not shipped unless named in GISNAV_OPTIONAL_LAYERS; sizing
  archives in packs/<region>/tiles are never listed; manifest sources limited to those the shipped layers use.
- 18:37 D1 merged. land.pmtiles z4-13 (overzoom above): GY 35.2 MB (landcover 20.4), SF 23.4 MB (transportation 15.4:
  Miami street grid, 394k segments). Downloads: OSM state files GY 329 MB -> 40.5 clipped -> 31.1 kept; SF 662 -> 108 ->
  43; agency REST GY ~68 MB, SF ~34 MB; RIDB bulk zip 252 MB (keyless). Tooling: GDAL vs Planetiler on the same GY input
  and tolerances, z4-13: 35.45 MB / 66.8 s vs 34.58 MB / 8.5 s; z4-14: 62.69 / 109.8 s vs 64.65 / 11.9 s. Sizes equal
  within 3 %, Planetiler ~8x faster. Tippecanoe not measured (needs WSL2; recommend not installing). Defaults: max z13
  (43 % smaller than z14); dedupe priority Yellowstone backcountry > USFS > NPS > BLM > RIDB > OSM within 100 m;
  agency lines dropped where 70 % within 20 m of OSM. features/land.gpkg GY 171 MB, SF 199 MB (not shipped by default).
- 18:37 DEFAULT: `--layers all` excludes the imagery sizing study; run `--layers imagery` explicitly.
- 18:45 Tiny-bbox end-to-end test (tests/test_e2e.py, Coconut Grove shore -80.25,25.70,-80.20,25.75, all groups, --force): passes in 59 s. Gap found: an all-water tiny bbox fails in terrain.dem ('no 3DEP tiles intersect') instead of skipping; queued. Assemble skips in tiny mode.
- 18:46 HTTPS acceptance (loopback, mkcert cert): /packs lists both packs (GY 0.1.3 380.5 MB, SF 0.1.4 104.8 MB); Range 0-126 on marine.pmtiles -> 206 with ETag; unlisted features/marine.gpkg -> 404; real GY pack renders in Chromium over HTTPS with no console errors (docs/screenshots/https-desktop-old-faithful.png; CA not in the Windows store, so ignore_https_errors). Git Bash curl needs --ssl-no-revoke with schannel. LAN-IP bind not exercised (would raise the firewall prompt): owner step.
- 18:53 Red-team review of the results (fresh agent). Fixed: drying heights now placed before ordinary soundings
  (were below them in placement order); 0003 wording corrected; pack tests now verify sha256; ENC per-cell editions
  were missing from the SF manifest (source-merge bug, fixed, test added). Checked and not a defect: area/line hazards do
  carry a representative point that the always-visible hazard symbol layers draw. Open from the review: LNAM-based
  no-duplicate test cannot catch the same object in two bands (independent raw-ENC hazard completeness check running);
  shallow imagery, when switched on, covers depth shading (it is off by default); 1 ft SF land contours use NAVD88 while
  chart depths use MLLW (labelled differently: contours "ft" elevation, soundings bare numbers).
- 18:55 Full suite: 166 passed, 1 skipped (GY has no marine layer: expected), 107 s, with both packs present.
- 19:05 Clean-cache build (GISNAV_DATA/PACKS on D:) found two real bugs, both fixed: inland read an ENC cell list that
  only existed in the development cache (now reads marine.cells output); a network error during a 3DEP window read left
  a partial GeoTIFF that was cached as complete (exceptions now on, every window checksum-decoded before the atomic
  rename). The resumed SF build then finished (pack 104.8 MB, same size as the main pack). A fresh run into an empty
  D:\gisnav-clean2 started 19:05 for the acceptance check.
- 19:11 Independent hazard completeness check (raw ENC, own code): 3316 finest-band hazards. Present at z10-14: 3315
  (1 WRECKS missing at -80.1444, 25.65, US4FL2AI). Missing at z8: 1017; z6: 2828; z4: 2948. This breaks the owner rule
  "hazards visible at every zoom": the earlier test was circular. A fix agent is working on it. Also 321 hazards exist
  only in a coarser band inside finer coverage where the finer cell shows none within 100 m (dropped by design).
- 19:26 Hazard finding resolved. The low-zoom losses were a checker error: its script decoded tile y linearly in latitude
  inside Mercator tiles (chk.py line 59), off by ~160 m mid-tile at z8 and km at z4-6. Re-checked with Mercator
  decoding by the fix agent and by me (3 example wrecks present z4-z14, within one tile unit). The one real miss was a
  wreck on the seam between two band-5 cells that do not chart it (-80.1444, 25.65, US4FL2AI); fixed
  (bands.seam_hazards), +429 bytes. New slow test reads hazards from the raw .000 cells and requires 100 % presence at
  z4/6/8/10/12/14: passes. SF pack 0.1.6, 104.8 MB. The 321 coarse-only hazards stay dropped (finer cell authoritative,
  as in ECDIS; documented in 0003).
- 19:47 Acceptance: fresh clean-cache build into empty D:\gisnav-clean2, one command per region: SF exit 0 in 1178 s,
  GY exit 0 in 1556 s; 4.16 GB downloaded; manifests validate; layer sizes match the working packs (SF identical except
  the later 429-byte marine seam fix; GY inland/land within 2 kB from later OSM/agency fetches).
- 19:50 Full suite: 170 passed, 1 expected skip (GY has no marine layer), 124 s. Phase 0 report finalised.

## 2026-11-28 / 29: owner actions (chat session with the owner)

- 22:30 Decisions 0001-0010 ACCEPTED by the owner (0004 kept as is after discussion; rulings appended to 0002, 0003,
  0006, 0007). Repo is public: github.com/pr9r77kvmb-eng/gisnav. Pushed 769 objects (10.1 MiB); safety check: no
  *.pem, *.key, data/ or packs/ tracked.
- 22:36 `mkcert -install` (CAROOT=data/certs/ca): CA in the Windows trust store. keytool error for the conda JDK
  trust store is harmless (only Java clients use it). Server bound 192.168.1.154; Chrome loaded /packs over HTTPS
  with no warning.
- 22:40 iPhone 17 Pro Max, iOS 27.2.1: CA profile installed and fully trusted; web viewer opened over HTTPS with no
  warning, banner shown, GPS dot shown (owner: accuracy "pretty good", number not recorded). Wi-Fi-off test (Home
  Screen app, Airplane Mode): previously viewed areas/zooms render from cache; unviewed zooms blank (as expected).
- 22:37 First iOS CI run (#1, workflow_dispatch; push to a new branch did not trigger the paths filter): success in
  3 min 48 s, unit tests on simulator pass, IPA 3.52 MB, sha256 c22596d0...b19a. Risk 1 (never compiled) closed.
- 2026-11-29 16:57 Installed with Sideloadly 0.72 (needed a reboot for the Apple Mobile Device USB driver; Bonjour
  mdnsNSP.dll blocked by LSA protection, harmless). Bundle id local.gisnav.offline. SideStore not yet set up: the
  app expires 7 days after signing.
- 17:08 Wi-Fi sync to the native app works (laptop on the iPhone hotspot, 172.20.10.10; cert re-issued for the new
  IP from the same CA, no prompt). south-florida renders from local PMTiles: chart soundings in ft, US lateral
  marks, light labels, BNP boundary, land layers, GPS dot, "Not for navigation" banner.
- 17:11 imagery-shallow (Biscayne Bay demo, WebP with alpha, z15) shipped via GISNAV_OPTIONAL_LAYERS and renders on
  the iPhone: **WebP decoding in MapLibre Native iOS confirmed** (risk 2 closed). Observed for Phase 1: banner
  overlaps the scale bar; duplicate POI labels (Cutler Wetlands x3, Mangrove Preserve x2); dense run of lateral
  marks on the Goulds Canal channel to check against SEAiq for band duplicates; a rectangular no-imagery block
  south of Cutler Bay (likely NAIP footprint gap, unverified).
