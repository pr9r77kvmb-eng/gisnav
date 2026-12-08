# Phase 5 lessons checklist: salish-cascades

Reader: the session that builds the salish-cascades pack, and the owner reviewing it. Each row is a rule learned in
phases 0-4 or the Bahamas work, with its source and how salish-cascades meets it.

Choices that are new are in decision 0040 (PROPOSED). Before the build is called done, every row must read done or
explained.

Status column:
- **T**: inherited through the greater-yellowstone template or the marine group; nothing to do.
- **C**: needs Phase 5 code or config (listed in 0040 Consequences).
- **P**: checked in the pilot (sub-boxes haro-pilot, hoh-pilot, cascade-pass-pilot).
- **O**: owner question in 0040.

## Process

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| Options with "use an existing tool" before building; a pilot before pass criteria; red team before the build; independent verifier before relying on the result | root CLAUDE.md; 0030 | 0040 options M1-M4, V1-V4; provisional criteria fixed after the pilot; red-team record in 0040 | C |
| Decisions PROPOSED only; listed in INDEX | CLAUDE.md | 0040 PROPOSED | done |
| Free only; no accounts or keys | CLAUDE.md | every source is free and keyless. CHS ENC is sold, so out. NONNA is held (licence) | done |
| No disclaimers; keep attribution | 0013 | NONNA rejected because its licence demands a navigation notice; new attributions for WorldCover, the boundary and MRDEM | O1 |
| Budget guard: 20 GB a file, 150 GB free disk, 100 GB in total (CLAUDE.md scopes the total to Phase 0; the runner applies it per task) | CLAUDE.md; runner rules | 3.2 GB of long jobs; <= 69 GB including build reads; 420 GB free | done |
| Template regions; which steps a region runs | 0028, 0056 | regions.yaml `pipelines:` (marine / land lists or `default`; config/pipelines.yaml); `python -m gisnav.pipelines plan --region <id>` lists what runs and what is skipped; vegetation also needs a nwi_states entry | done |
| "A new US region is config only" holds for land-only regions | 0028 | false for a coast: mask dispatch, terrain land_clip and land clip now follow rules.mask (Region.coastal_mask) | done |
| Builds are long jobs released by a session or the owner | 0037 | download jobs released; no build job until the code and the pilot exist | done |
| Sizes and sources cited; unverified items marked | root CLAUDE.md | docs/sources/esa-worldcover.md, noaa-maritime-boundaries.md, nrcan-mrdem.md, chs-nonna.md | done |

## Pack format and size

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| Format 0.2.2, one PMTiles per layer, manifest with sha256, day style only | 0001; 0012 ruling | assemble as is | T |
| Every feature has `src` and `src_date`; each source has docs/sources/<id>.md | pack-format.md | four new notes | C |
| Pack <= 2 GB; ladder: q85, then z17 cap, then no imagery | 0028; 0030 crit 4 | estimate 1.4-1.9 GB +-40 %; 0040 D9 puts "drop shallow imagery" first | P |
| Release volumes < 1.9 GiB; layer split over 1.9 GiB | 0014; pack-format.md | bundle as is | T |
| Largest tile under the 500 KB cap; watch GDAL silently dropping features | 0002; 0003 | criterion 10 | P |
| Imagery layers optional, named in GISNAV_OPTIONAL_LAYERS | 0007; 0017 | imagery-lakes (+ imagery-shallow if kept) | T |

## Masks and coastline

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| Mask first; land layers clip to land_clip, marine to marine_clip, 200 m seam | 0008; masks.md | OSM land polygons; marine = US side of the NOAA line; Canadian salt water is a `nochart` layer (0040 D2; gisnav.landpolymask) | done |
| A template region without `rules.mask` silently gets the box-only mask | mask.py:276-284 | `rules.mask: osm-land-polygons` set; mask.py dispatches to gisnav.landpolymask | done |
| Tiny-bbox (pilot) runs read the full-region mask.gpkg | mask.py:114; terrain/masks.py:14; marine/__init__.py:61 | pilot step 0 builds the full mask and asserts its method | P |
| Without ENC land in the tiles nothing separates land from water: the base fill is paper; Bahamas needed the coast layer | coast.py:1-9; style/__init__.py:92-99 | mask.coast for rules.mask regions; water classes `marine`, `inland`; `nochart` its own source-layer (0040 Implementation) | done |
| Terrain clip exists only for south-florida | terrain/build.py:44-52 | follows rules.mask; criterion 4 checks no contours or hillshade on water | done / P |
| OSM coastline rings work only where every coast closes inside the extract (Bahamas islands); open chains are dropped, so a mainland would become sea. Check land against a published figure; OSM runs about 14 % high where swamp counts as land | 0023; coastline.py:3-5 | land polygons (osmcoastline-closed) instead; criterion 1: every must_contain point in land, San Juan, Kitsap and Whatcom land against TIGER | P |
| Keep a neighbour's data out with a polygon cut | 0023; 0026 | NOAA maritime boundary split of the box; US side fixed by named points (tested on the file); IBC line in the pilot (criterion 3) | done / P |
| ENC land left out of the tiles where OSM draws the shore | 0026; 0028 | marine_tile_exclude [LNDARE, COALNE]; criterion 2 measures the shore mismatch | P |
| must_contain geocodes with countrycodes=us | mask.py:305 | 15 US places only, including Point Roberts | done |
| Local equal-area CRS for buffers | 0023 | Albers lat 47 / 48.7, lon_0 -122.7 (rules.metric_crs) | done |

## Marine (NOAA ENC)

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| Best band per zoom (band 1 z0-6 ... band 5 z12-14), disjoint by M_COVR | 0003 | bbox selection: 218 cells, 35.4 MB | T |
| Hazards from the finest band at every zoom; slow test 100 % at z4-14 | 0003 | tests/test_marine.py parametrized for salish-cascades (criterion 5, slow) | done / P |
| Overscale hatch on water only | 0030 owner ruling | already cut by ENC land in marine/build.py:246-247 whatever tile_exclude says | T |
| CATZOC overlay; shoal-first soundings; feet with metres kept | 0003; 0027 | as is; feet-snap bug left as in other packs | O5 |
| RESARE seams across cell edges (Tahoe) | handoff-phase3; STATE item 6 | many RESAREs in Puget Sound; check screenshots; the dissolve fix stays an owner item | P |
| Per-region attribution and survey note | 0026 | rules.attribution coast / marine / vegetation, boundary line credited | done |
| OSM hazards (marine.osm) only where ENC is absent | 0038 | not needed: ENC covers US waters | done |

## Tides and water routing

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| CO-OPS stations in box within 2 km of marine_clip; MLLW; to 2031-12-31; 1-2 year requests | 0027 item 4; noaa-coops.md | as SF; in tides.REGIONS | done |
| Harmonic stations hourly + Catmull-Rom; subordinate hi/lo + half-cosine | 0027 rulings 2026-12-01 | as SF; criterion 8 at Seattle and Friday Harbor (larger range than SF) | P |
| Currents: no rule exists | (none) | not in v1 | O3 |
| Routing: minimum charted depth, no tide added, band 3+, hazards block cell + 8 neighbours | 0027 | as SF; in waterroute.REGIONS; dashed no-chart legs may cross Canadian land | done |
| Red least-shallow fallback; dashed leg without chart coverage | 0027 am. 1 | Canadian water is 255, so dashed legs there | T |
| depth.pmtiles < 10 MB; 95 % of legs < 3 s; independent 3,000-point check | 0027; water-routing-pilot.md | criterion 9; check that narrow passes (Deception, Pole, Mosquito) stay open at the default 4 ft | P |
| Sounding datum per cell in the manifest | 0027 step 7 | US Pacific cells are MLLW; listed anyway | T |

## Terrain

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| 3DEP 1/3" windows, EPSG:3857 zoom grids, true ground spacing | 0009 | 15 tiles, <= 5.63 GB of reads | T |
| Contours 40 ft / 200 ft index; slope bands 27-29/30-34/35-45/46+; hillshade z8-14 WebP q80 | 0009; 0028 | template; contour density on Rainier measured in cascade-pass-pilot | P |
| terrain-rgb is built, not listed; the first thing dropped for size | 0009 | template | T |
| Canadian land has no 3DEP (unverified) | 0040 D5 | check n49w124 / n49w125; MRDEM 30 m for Canada if missing | P |
| Glaciers drawn as a flat OSM tint (symbol gap) | usgs-symbol-gaps.md | accepted for v1; noted | done |

## Imagery

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| Water only: lakes >= 0.5 km2 at z18, coastal water < 20 ft at z17, WebP q90; no land imagery | 0017 | lakes by template; shallow coastal water only if the size fits | P / O4 |
| Never Google, Esri or Bing as a source or a check | 0038 | not used | done |
| NAIP via Planetary Computer, anonymous token; reads logged; up to 60 GB | 0007; 0028 | WA 2023 0.6 m checked state-wide in the pilot | P |
| No empty tiles, no tile stored twice, NAIP black = transparent | 0007; 0019 | template code | T |
| Non-commercial layers separate and off by default | 0022; 0034 | none planned | done |
| Compaction only where rules.compaction is set | 0024; 0041 | not set (one layer) | done |
| The playa filter is open (Sevier) | STATE item 5 | few playas; check the lake list for tidal flats counted as lakes | P |

## Land layers, POIs, style

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| OSM Geofabrik + US agency layers; z4-13 overzoom; thinning rules | land-schema.md | land.yaml states [washington, british-columbia], BC URL in `base_urls`; agencies through the template | done |
| Tiling loss in the GDAL MVT writer (clockwise rings, default buffer): coverage check on every fill layer | 0030 verifier; STATE item 1 | run on salish land before the build; apply the fix if it loses parts (criterion 7) | P |
| Point dedupe 100 m; peaks 300 m; protected labels 8 km | 0016 | template config | T |
| Trails own z-order 880-899; US Topo colours | 0015 | template | T |
| Presets Boating and Hiking | presets.yaml | both groups present | T |
| Inland recipe is is_like(GY) or SF | inland/build.py:673-690 | GY recipe (NHD REST + OSM); salish in inland.yaml lists | done |
| State agency access points are a follow-up | 0028 | WDFW / State Parks deferred | done |
| Routing network: trails, tracks, roads near trails; costs; 2 m simplification | 0018 | template; salish in test_routing (pack test); ferries not in the network | done |

## Vegetation

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| TCC >= 10 % woodland, >= 50 % closed, LANDFIRE shrub >= 40 %, NWI wetlands | 0030 + rulings | `nwi_states: salish-cascades: [WA]` (516.6 MB) | done |
| Blur sigma 1 px, 0.5 contour, 1-acre sieve, 4 m simplify, inland water cut, runs after inland | 0030 | as is | T |
| Sources stop at the border; the OSM forest override is pack-wide | handoff-phase5; TCC read 2026-12-03 | WorldCover class 10 (30 m share >= 0.5; built-up share >= 0.2 excluded) where TCC has no data; preview F1 0.957, area -5.9 %; the pilot's calibration counts (0040 D6) | done / P |
| E2FO/E2SS would draw as mangrove | handoff-phase5 | wooded_marsh outside south-florida (`mangrove_regions`); criterion 6: 0 mangrove | done |
| Quad check: recall >= 0.70, precision >= 0.75 on line quads | 0030 crit 1 | one Olympic (hoh-pilot) and one North Cascades (cascade-pass-pilot) HTMC quad | P |
| vegetation.pmtiles <= 80 MB, hard cap 100 MB | 0030 crit 4 | criterion 6 | P |
| 10 % fitted to 1988-2004 quads outside the rainforest | 0030 weak points | the pilot quads test it; a threshold change is one config line | P |

## Hosting and viewer

| Rule | Source | salish-cascades | St |
| --- | --- | --- | --- |
| Bundle, release-index with a new tag, owner uploads, packs.json committed, push on the owner's word | 0014; 0031; release-packs.md | next data release | T |
| Viewer updates in place; never touch OPFS | 0042 | no viewer change planned | done |
| Screenshots with 0 console errors | 0030 crit 6 | views: region z8, Rainier relief, Puget Sound boat view, San Juans with the border, Hoh forest, a marsh | P |
| iPhone storage quota 41.23 GB, 80 % rule | 0017 | well inside | done |

## Full build on the box (sized 2026-12-05)

Reader: whoever releases the salish jobs in docs/status/long_jobs.yaml. Box limits while the CFD solve runs (to
about 2026-12-07): about 8 free threads, about 9 GB free RAM. Free disk on /data: 589 GB.

Inputs on the box, checked 2026-12-05: every fetch job's file is present at its HEAD size (Geofabrik WA
366,558,905 B and BC 1,248,896,642 B; land polygons 931,969,400 B; NWI WA 516,550,167 B; WorldCover N48W123 and
N48W126; boundary 2,381,537 B); the zips test clean, the BC extract reads. 218 of 218 ENC cells have their zip. No
fetch is missing. Build-time reads not yet made: 3DEP windows (<= 5.6 GB), MRDEM outside the haro window, NAIP.

Measured (box, scratch copy of the data, under a cgroup memory cap, CFD running): mask.build 21 min, peak 2.6 GB,
areas equal to the pilot mask. sierra-tahoe slope with 6 workers: 85 s, peak 5.35 GB (cgroup figure, page cache
included). Contour generalise on sierra-tahoe z14 (227 M traced vertices): 9 GB projected in one read, 3.6 GB in
chunks of 1,000 lines.

| Job | Steps | Peak memory | Wall (box) | Disk written | Basis | Fits 8 thr / 9 GB |
| --- | --- | --- | --- | --- | --- | --- |
| salish-mask | mask.build, must_contain, coast | 3 GB | 25 min | 0.4 GB | measured (mask.build) | yes |
| salish-marine | cells (cached), prepare, tiles, manifest, depth, tides | 2-4 GB | 30-60 min | 1 GB | SF 8 min on the laptop; depth works per tile | yes |
| salish-land | osm, agency, merge, tiles | 3-5 GB | 1-1.5 h | 1 GB | sierra-tahoe 60 min (CA extract, similar size) | yes |
| salish-inland | fetch, osm, build, tiles | 2-4 GB | 20-40 min | 1 GB | sierra-tahoe 13 min | yes |
| salish-vegetation | cover, wetlands, tiles | 3-5 GB | 15-30 min | 1 GB | sierra-tahoe 7 min, GY wetlands 6 min | yes |
| salish-imagery-store | NAIP lakes >= 0.5 km2, z18 | 2-3 GB | 3-4 h | 1 GB (reads about 36 GB) | sierra-tahoe 3,510 blocks, 52.1 GB of reads, 3.7 h; pilot 786 km2 of water, about 2,400 blocks | yes |
| salish-terrain | dem, hillshade, contours, slope, terrain_rgb | **about 9 GB** | 1-2 h | 25 GB | grid 1.64 x sierra-tahoe; slope 5.35 GB x 1.64; contours chunked 5-8 GB; tahoe terrain 27 min on the laptop | **no: held** |
| salish-pack | imagery.water, assemble | 2-3 GB | 10 min | 2 GB | sierra-tahoe assemble 3 min | yes |
| salish-bundle | bundle | < 1 GB | 5 min | 2 GB | copy of the pack | yes |

Total disk about 35 GB; NAIP reads are streamed, not stored. Run order is the jobs' order; terrain waits last
because it is the only job over the limit, and the pack needs it.

Box fixes made while sizing (each with a test): the laptop's cells.json holds C:\ paths, which broke marine.depth
(cell datums) and silently emptied the inland ENC list on Linux, so `marine.catalog.base_path` falls back to the
box's cell copy; `inland.osm.osmium_exe` appended `.exe` on Linux; contour generalise reads in chunks; terrain
strip workers follow GISNAV_WORKERS; slope no longer holds the strips and the full array at once.

Weak points: the land, inland and vegetation peaks are estimates from code and other regions' times, not
measured; the imagery block count depends on the inland water mask (salt water counted as inland would inflate
it, so the job plans first and stops over 6,300 blocks; 0028 amendment 1); terrain's 9 GB counts page cache, so it may fit with
less, but a kill mid-step costs more than the wait.
