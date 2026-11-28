# Phase 0 brief: prove the hard parts

Read CLAUDE.md first; its rules apply throughout. The repo skeleton already exists (README.md, CLAUDE.md, .gitignore, regions/, docs/decisions/). Check it, complete it, and run git init if the folder isn't a repo yet.

## Goal
Prove, with measured results, for two test regions (south-florida, greater-yellowstone; see regions/regions.yaml):
1. Free public data can be fetched, clipped, processed and packaged into offline region packs.
2. NOAA S-57 nautical charts can be rendered with a usable chart style.
3. Packs display on the owner's iPhone, served from this laptop over Wi-Fi.
4. A bare native iPhone app (Swift + MapLibre Native) can be built in the cloud from this Windows laptop and installed with a free Apple ID.
Work autonomously and in parallel using subagents.

## Region rules (from regions.yaml)
- south-florida: W -83.15, S 24.35, E -79.95, N 26.35.
  - Marine layers cover the full box.
  - Land layers are clipped to the land of Collier, Broward, Miami-Dade and Monroe counties.
  - Hillshade plus 1 ft contours only; prioritise topobathy.
  - Sub-box biscayne-bay: W -80.45, S 25.25, E -80.10, N 25.80.
- greater-yellowstone: W -111.30, S 42.70, E -109.20, N 45.20. Land-only, crossing WY, ID and MT.
  - 40 ft contours with 200 ft index lines.
  - Slope bands 27-29, 30-34, 35-45, 46+ degrees.
  - Hydrography from the USGS National Hydrography Dataset.
  - Sub-box teton-jackson: W -110.90, S 43.40, E -110.55, N 43.90.
- Verify that every must_contain place lies inside its box. Report misses; don't silently change bounds.

## Download and size discipline (owner priority: smallest packs at full fidelity)
- Masks first:
  - Build one authoritative land/water mask per region before anything else (from ENC land areas and/or OSM land polygons; record which and why).
  - Land layers are clipped to land plus a small seam buffer (~200 m). Marine layers are clipped to water plus the same buffer, so the coastline never shows a gap.
  - Islands (the Keys, the Dry Tortugas) are land.
  - Inland water is a third class, not land and not marine: lakes, rivers and canals that NOAA charts don't cover. It gets its own layer set (see "Inland waterways" below). Where NOAA charts do cover inland water (Intracoastal Waterway, Miami River, charted Everglades routes), the chart data wins and the inland layers only add what the chart lacks.
  - Intertidal flats, mangroves and Florida Bay mudflats are seam zones: both layer sets may cover them. Document the rule.
- Download only what intersects the mask:
  - Prefer server-side filtering: bbox/polygon queries on ArcGIS REST and OGC services (USFS, NPS, BLM, PAD-US), only the ENC cells that intersect the water mask (not the whole state package if per-cell download exists), and only the 3DEP tiles that intersect land.
  - Read cloud-optimized GeoTIFFs (NAIP, BlueTopo, CUDEM, 3DEP COGs) with GDAL /vsicurl/ windowed reads, so only the needed byte ranges download.
  - Where only fixed extracts exist (Geofabrik OSM state files), download once, cache, clip immediately with osmium, and record the waste in the log.
  - Log bytes downloaded vs bytes kept per source; the size report includes this.
- Shrink the pack without losing what's visible:
  - Per-zoom simplification and feature thinning (visual-error tolerance, not fixed vertex counts).
  - Drop attributes the style or tap-to-inspect doesn't use (keep a full-attribute GeoPackage only on the laptop if useful).
  - Never thin hazards, aids or soundings in ways that hide isolated dangers (see the marine style rules).
  - No hillshade, contours or land imagery over open water. No bathymetry over land.
  - Imagery exception: satellite imagery over SHALLOW water (roughly 0-20 ft, from the depth data) is useful for reading sand bars, flats and channels in the Keys. Include it as its own layer, masked to shallow water, and measure its size separately so the owner can decide.
  - Compare tile encodings (PNG/WEBP/JPEG for rasters, terrain-RGB vs contours-only) and pick the smallest that looks the same at each zoom. Show before/after sizes.

## Inland waterways (both regions)
Goal: usable boating information on water that NOAA charts don't cover, with honest labelling where no depth data exists.
- Classify every water body in each region: charted (ENC covers it), surveyed but uncharted (lake bathymetry or channel surveys exist), or uncharted (shape only, no depths). Show the class in the style, e.g. a subtle "no depth data" pattern on uncharted water, so blank never looks like deep.
- South Florida:
  - The Intracoastal Waterway, inlets and major rivers come from the ENC.
  - Residential and drainage canals (Fort Lauderdale, Naples, Miami-Dade) are mostly uncharted: use OSM waterways plus USACE eHydro for federal channels.
  - Check South Florida Water Management District GIS for canals, locks, gates and water-control structures.
  - Check the Everglades Wilderness Waterway route and markers (NPS and/or ENC).
- Greater Yellowstone:
  - NHD for lake and river geometry.
  - Look for published lake bathymetry: USGS surveys of Yellowstone Lake; Jackson Lake, Lewis, Shoshone and Fremont/Green River Lakes if they exist. Convert to depth areas and contours using the same depth bands and style as marine.
  - Rivers (Snake, Green): no depths exist, so show river geometry plus hazards and access instead (rapids, dams, diversions, portages, put-ins/take-outs and boat ramps from OSM and agency data).
  - Record boating rules where agencies publish them as data (e.g. NPS non-motorized or closed zones on Yellowstone and Jackson Lakes).
- Both regions:
  - Bridges with vertical clearance (ENC bridge clearance attributes where charted, OSM height tags elsewhere), labelled in feet.
  - Locks, dams, low-head dams (hazard symbol), marinas, fuel, boat ramps, no-wake/manatee zones (Florida FWC data if available), and tap-to-inspect for all of them.
  - USGS stream gauge locations as points, with the station ID, so a later app version can show the last known flow or level when online.
- Record coverage per water body in docs/sources and the phase 0 report: what is charted, surveyed, or shape-only.

## Candidate sources (verify each; nothing is guaranteed current)
- Marine:
  - NOAA ENC S-57 (charts.noaa.gov/ENCs/ENCs.shtml; FL package ~62 MB, Nov 2026)
  - NOAA ENC Direct to GIS (reference only)
  - USACE eHydro
  - NOAA CO-OPS stations (metadata only)
  - NOAA BlueTopo and/or NCEI CUDEM topobathy
  - USCG Light List (note its format only)
- Land:
  - USGS 3DEP 1/3 arc-second (1 m lidar only in the sub-boxes)
  - OpenStreetMap via Geofabrik (Florida, Wyoming, Idaho, Montana)
  - USFS Enterprise Data Warehouse
  - NPS trails and boundaries
  - BLM recreation data
  - USGS PAD-US
  - Recreation.gov RIDB (check for a keyless bulk export)
  - USGS NHD
  - NAIP imagery COGs (Planetary Computer STAC or USGS), sub-boxes only
- Record per source: URL/endpoint, format, licence, key or account needed, coverage and size per region, how to detect a new edition, date checked.

## Tooling (Windows)
- Python via Miniforge/conda-forge: gdal, rasterio, geopandas, pyogrio, shapely, numpy, pyproj, fastapi/uvicorn. Pin versions in environment.yml.
- Tile tools that work natively on Windows: check that GDAL's MVT/PMTiles write support exists in the installed version; Planetiler (Java) for OSM; the go-pmtiles CLI (Windows binary); rio-rgbify or equivalent for terrain-RGB.
- Tippecanoe needs WSL2, which needs admin rights and a reboot: ask the owner before installing it, and prefer native tools if they're good enough.
- mkcert for local HTTPS.
- Record all versions.

## How to work
- You are the orchestrator. Plan, then fan out to subagents (Agent tool) in parallel. Code-writing agents get isolated git worktrees.
- Long downloads and builds run in the background.
- Keep a timestamped log in docs/phase0-log.md. Decide defaults yourself and record them.
- Stop and ask only for: accounts/keys, admin installs or reboots, budget-guard breaches, steps on the iPhone or on GitHub's website, or choices that are expensive to reverse.

Step 0 (you):
- a. Machine check: Windows version, CPU, RAM, free disk per drive, GPU. Log it.
- b. Write the pack contract first: docs/pack-format.md plus a JSON schema for manifest.json (region, bounds, layers, source editions and dates, units, file hashes, sizes, pack version). Commit it before fanning out.
- c. Install and verify the toolchain.

Workstreams:
- **A. Source scout** (research only). Write docs/sources/<source>.md and a summary table in docs/sources/README.md. Look for better free sources, especially topobathy for the Keys and the Dry Tortugas, and campsite data.
- **B. Marine spike** (south-florida).
  - Read the ENC S-57 cells with GDAL (open options for soundings with depths, split multipoints).
  - Usage band = 3rd character of the cell name (1-6). Show the best band per zoom range, with no double-drawing.
  - Layers: land, coastline, depth areas, depth contours, soundings, buoys and beacons, lights, wrecks, obstructions, rocks, restricted areas, channels/fairways.
  - Output PMTiles plus GeoPackage.
  - Simplified S-52-inspired MapLibre style following the marine style rules below, with "Not for navigation" on every chart view.
  - Chart edition/update dates per cell go in the manifest.
  - Marine style rules (owner decision, Nov 2026; not full S-52, no draft-dependent logic):
    - Fixed depth shading bands in feet, Navionics-like: 0-3, 3-6, 6-12, 12-30, 30+ (darker/bluer = shallower, paper-chart feel). Keep band edges in one config so they can be changed later. Depths stored in metres, displayed in feet.
    - Show depth contours and all soundings in one style; no safety-depth bolding.
    - Hazards are always visible: rocks, wrecks and obstructions (isolated dangers) at every zoom, never hidden by zoom limits or label collisions.
    - Overscale indicator: hatch or flag areas where the map is zoomed past the source cell's compilation scale.
    - Data-quality layer: CATZOC / survey-quality zones as a toggleable overlay.
    - Proper US lateral (red right returning) and cardinal buoy and beacon symbols; light labels in the standard form (e.g. Fl G 4s 16ft 5M); light sectors at close zooms.
    - Restricted areas, cables and pipelines shown, with tap-to-inspect attributes.
    - Day and night palettes (night: dimmed, no white backgrounds).
    - Base / standard / full display levels; hazards, aids and depths are always in base.
- **C. Terrain and depth** (both regions). Hillshade, contours per region, terrain-RGB, slope bands (greater-yellowstone), topobathy for biscayne-bay, land masks. Output PMTiles. Report the resolution chosen and why.
- **D. Land vectors** (both regions). OSM outdoors features, USFS / NPS / BLM, PAD-US ownership, NHD, RIDB if keyless. Common schema documented in pack-format.md, with source and source date on every feature. Output PMTiles plus GeoPackage.
- **E. Imagery sizing** (sub-boxes only). NAIP raster PMTiles at z14, z15, z16 and z17. Measure sizes and extrapolate to each full region. Do not build full-region imagery.
- **F. Web viewer and Wi-Fi delivery.**
  - MapLibre GL JS viewer via the pmtiles protocol: layer toggle and reorder, tap-to-inspect, a "Not for navigation" banner, a GPS dot.
  - Python LAN server with HTTP range requests and a /packs index built from the manifests (versions, hashes, sizes) for diff-sync.
  - HTTPS with mkcert, because iPhone Safari geolocation needs HTTPS. Write docs/iphone-setup.md with exact steps for the owner to install and trust the certificate profile.
  - Note the Windows firewall prompt and the sleep settings for serving.
  - Test whether the viewer saved to the home screen still shows cached tiles with Wi-Fi off (a stopgap finding only).
- **G. Native iOS spike via cloud build.**
  - Write ios/ sources: SwiftUI + MapLibre Native through Swift Package Manager. Generate the Xcode project from a spec (XcodeGen project.yml, or equivalent) so it can be built without a local Mac.
  - Check whether the current MapLibre Native iOS release reads PMTiles directly. If it doesn't, pick and document an alternative (MBTiles, or a local tile server inside the app).
  - App features: import a pack from the Files app, display it offline with the shared style.json, GPS dot, layer toggle, and a minimal "Sync from laptop" that reads the LAN server's /packs index and downloads a pack.
  - Write .github/workflows/ios-build.yml for a macOS runner with current Xcode. It builds an unsigned IPA (and runs unit tests on a simulator) and uploads the IPA as an artifact.
  - Do NOT create a GitHub account or repo, or push. Write docs/ios-build-and-install.md with the owner's exact steps:
    - create a private GitHub repo and push
    - run the workflow and download the IPA
    - install it on the iPhone with Sideloadly on Windows and a free Apple ID (Developer Mode on the iPhone, trust the profile)
    - set up SideStore for 7-day auto-refresh
  - Note the limits: 3 apps, 10 app IDs a week, and the risk of the app expiring on trips longer than 7 days without a refresh.
  - Research and record the current GitHub Actions macOS minute allowances and multipliers for private and public repos.
  - Check whether QField opens the pack's PMTiles and GeoPackage layers directly, and what conversion it needs if not.

- **H. NMEA over Wi-Fi (design + test tools; owner requirement).** The app must take position, heading, speed and AIS targets from the boat's GPS / chartplotter / NMEA Wi-Fi gateway.
  - Write docs/nmea-input.md covering:
    - NMEA 0183 over TCP and UDP (common ports, e.g. 10110)
    - sentences to support: RMC, GGA, GLL, VTG, HDG/HDT, plus AIS !AIVDM/!AIVDO decoding
    - how NMEA 2000 boats reach Wi-Fi (gateways that convert to 0183 or SignalK)
    - source priority and fallback: external NMEA > external Bluetooth GNSS > phone GPS
    - stale-fix detection
    - the iOS local-network permission requirement
  - Build a small Python NMEA simulator on the laptop: it replays a recorded or synthetic track (one in Biscayne Bay) plus a few AIS targets over UDP and TCP on the LAN, for testing the web viewer and the future app.
  - In the native spike (G), add an NMEA input setting (host/port, TCP/UDP) that drives the position dot from the simulator, if time allows. Otherwise leave a stub and record it as Phase 3 scope.

## Integration (you)
1. Assemble packs/south-florida/ and packs/greater-yellowstone/ against the contract; regenerate manifests and hashes.
2. docs/phase0-size-report.md: size per layer per region, totals with and without imagery at each zoom cap, and recommended caps (state the target and why).
3. CLI: `python -m gisnav build --region <id> --layers all` and `python -m gisnav serve`. Re-runs use the download cache and skip finished steps.
4. pytest:
   - PMTiles bounds sit inside the region
   - manifests validate against the schema
   - land layers stay off open water
   - no duplicate S-57 features at a zoom
   - contour intervals are correct
   - an end-to-end run on a tiny bbox inside biscayne-bay finishes in a few minutes
5. Headless screenshots of the web viewer (Playwright): both regions at three zooms each, plus Key West harbor and Biscayne Bay in the chart style. Save them to docs/screenshots/, review them yourself and fix obvious problems.

## Acceptance checks
- [ ] Source table complete and verified
- [ ] Both packs build from a clean cache with one command and validate against the schema
- [ ] Marine layers render with the chart style and the label; edition dates are in the manifest
- [ ] Terrain layers render for both regions per spec; slope bands for greater-yellowstone
- [ ] The web viewer works in a desktop browser over HTTPS from the LAN server
- [ ] docs/iphone-setup.md gives the owner a checklist to open the viewer on the iPhone with a working GPS dot
- [ ] ios/ sources, the workflow and docs/ios-build-and-install.md are ready for the owner to push and build
- [ ] Size report with recommended imagery caps
- [ ] Tests pass; screenshots saved and reviewed
- [ ] docs/phase0-report.md: go / no-go per goal, measured numbers, risks, proposed Phase 1 scope

## Decision records to draft (PROPOSED)
- pack format
- tile tooling on Windows
- S-57 band handling
- LAN delivery and sync
- PMTiles in MapLibre Native (or its alternative)
- cloud iOS build + Sideloadly/SideStore signing
- position source priority (NMEA over Wi-Fi, Bluetooth GNSS, phone GPS)
- imagery zoom caps

## Git
Commit at checkpoints: the skeleton, the contract, each workstream merge, integration, the reports. Never commit data/ or packs/. Never push.

## Report back (short)
- What was built
- Acceptance checks pass/fail
- Pack sizes
- Owner actions needed (accounts, keys, GitHub repo, iPhone steps, admin installs)
- Decision records drafted
- Next steps
