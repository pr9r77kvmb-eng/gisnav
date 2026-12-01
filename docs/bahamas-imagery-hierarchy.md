# Bahamas imagery hierarchy, packaging and size estimate (2026-11-30)

Reader: the owner, at the Phase 2 approval gate, deciding the Bahamas imagery plan and the pack layout.
Decisions: 0020 (coverage and classes), 0021 (hierarchy, 18 m cap), 0022 (free sources, licensing), 0023 (mask
without ENC), 0024 (compaction), all PROPOSED. Map: `bahamas-imagery-hierarchy.png`. Bench: `bahamas-compaction-bench.md`.

## 1. What SF takes from ENC, and the Bahamas replacement
| SF use of NOAA ENC | Where | Bahamas (no free ENC, 0023) |
|---|---|---|
| Land = LNDARE of the best band; marine = M_COVR CATCOV=1 | mask.py | OSM coastline rings (coastline.py, coastmask.py); marine = Geofabrik extract polygon minus land |
| Tidal seam: DEPARE DRVAL1 < 0, VEGATN mangrove, LNDRGN marsh, Florida Bay mud | mask.py | OSM tidal wetlands + 200 m coast band |
| Shallow-imagery mask: DEPARE/DRGARE DRVAL1 < 20 ft | imagery/shallow.py | `shallow`: GEBCO 2026 contoured at -18 m (depthmask.py, 0021) |
| Marine vector layer (depth areas, contours, soundings, aids, M_QUAL overscale) | marine/ | none in Phase 2; OSM seamarks are a later option |
| Inland classification (charted = inside DEPARE/DRGARE; bridges) | inland/enc.py | not needed (no inland navigation layer) |
| Terrain land clip (`land_clip`) | land/, terrain | `land_clip` = (land + inland water) + 200 m from OSM |
| Topobathy (NCEI CUDEM 1/9", BlueTopo considered) | terrain/topobathy.py | none: no free Bahamas topobathy at that scale; GEBCO 15" only drives the mask |
| Search names (SEAARE, FAIRWY, DRGARE, LNDARE islands, buoys and beacons) | search.py | OSM names plus the verified POI set (if the owner allows it in the pack) |

## 2. Classes (0020)
Imagery water = water at most 18 m (`shallow`) + tidal wetlands, inside coverage (land + 30 mi, route corridors, P1,
P2). Classes are exclusive; a place takes the best class covering it.

| class | what | km2 |
|---|---|---|
| P1 | harbours, marinas, anchorages, cuts: buffer 1 km (high/med confidence), 2 km (low) | 688.4 |
| P2 | dive and fishing spots not known deeper than 18 m (same buffers); flats as drawn | 10,067.3 |
| P3 | 5-mile coastal band; route corridors 3 km either side | 31,225.5 |
| P4 | all other imagery water in coverage | 52,643.0 |
| total | imagery water in coverage | 94,624.2 |
| outside | water at most 18 m outside coverage (owner question) | 24,598.6 |

Source: data/work/bahamas/priority/classes-stats.json, areas.json, outside-coverage.gpkg.

Outside coverage, by piece: south Great Bahama Bank 12,823 km2; west Great Bahama Bank (west of Andros, more than
30 mi from land) 10,619; bank east of Bimini 964 + 110; north-west Little Bahama Bank 76; slivers 6. Cay Sal Bank and
the west Andros flats are inside coverage.

## 3. Sources and quality per class (0021, 0022)
| class | z8-14 | z15-17 | z18-19 | quality (0024) |
|---|---|---|---|---|
| P1 | Sentinel-2 composite | NOAA Dorian where flown | NOAA Dorian where flown | WebP q90 |
| P2 | Sentinel-2 composite | NOAA Dorian where flown | NOAA Dorian where flown | WebP q90 |
| P3 | Sentinel-2 composite | NOAA Dorian where flown | none (overzoom) | WebP q90 |
| P4 | Sentinel-2 composite | none (overzoom) | none | WebP q90 |

NOAA Dorian (2019, post-storm, public domain) is the only free high-res source with useful coverage: Abaco and Grand
Bahama shores. Inside its footprint: P1 118.3 km2, P2 405.2, P3 1,603.9 (all in the north zone). Everywhere else
every class tops out at Sentinel-2 z14 (about 8.7 m/px at 24 N); MapLibre overzooms above.

Compaction (0024, `bahamas-compaction-bench.md`): z18-19 only in P1-P2, near-uniform tiles snapped and deduplicated,
WebP q90 for every class. Lower quality in P3/P4 is the first fallback if the pack must shrink.

## 4. Size estimate (imagery)
Method (`python -m gisnav.estimate_bahamas`, output data/work/bahamas/priority/estimate.json): for each layer, zoom z
and class c,

    MB(z) = sum over c of  area(c) x density(z, c) x (cos(lat_bench) / cos(lat_zone))^2 x dedup

- `area(c)`: class km2 per sub-pack zone (S2) or inside the NOAA footprint x 0.691 (high-res; 69.1 % of footprint
  water has NOAA pixels, measured on the 105 Hope Town blocks).
- `density(z, c)`: bench bytes per km2 of water drawn (sum of alpha x tile ground area), at q90. A class figure needs
  at least 20 tiles and 10 full tiles' worth of water at that zoom; otherwise the zoom-wide figure is used.
- Latitude factor: pixels per km2 grow as 1 / cos2(lat). Bench latitudes: S2 24.36 N, NOAA 26.52 N; zone latitudes
  north 26.25, central 24.22, south 22.80, Cay Sal 23.79.
- `dedup`: NOAA 0.9868 (option d / option b bytes); S2 1.0.
- Equivalent in tiles: tiles(z) = area / tile area / mean alpha; tile area at 24 N is 4.99 km2 at z14 and
  0.00488 km2 at z19. The density form folds the mean alpha and bytes per tile into one measured number.

Sentinel-2 (all classes, 94,624 km2; areas per zone in data/work/bahamas/priority/areas.json):

| z | tile km2 at 24 N | bytes per km2, P1 / P2 / P3 / P4 | MB |
|---|---|---|---|
| 8 | 20,451.6 | 3 / 3 / 3 / 3 | 0.3 |
| 9 | 5,112.9 | 7 / 7 / 7 / 7 | 0.7 |
| 10 | 1,278.2 | 19 / 19 / 19 / 19 | 1.8 |
| 11 | 319.6 | 54 / 54 / 54 / 54 | 5.1 |
| 12 | 79.9 | 155 / 155 / 155 / 155 | 14.7 |
| 13 | 19.97 | 752 / 434 / 289 / 341 | 32.0 |
| 14 | 4.99 | 2,095 / 1,393 / 932 / 956 | 95.1 |
| total | | | **149.7** |

NOAA high-res (north zone only; km2 drawn = footprint km2 x 0.691: P1 118.3, P2 405.2, P3 1,603.9 before the share):

| z | tile km2 at 24 N | bytes per km2, P1 / P2 / P3 | km2 drawn, P1 / P2 / P3 | MB |
|---|---|---|---|---|
| 15 | 1.248 | 6,213 / 5,230 / 4,255 | 81.7 / 280.0 / 1,108.3 | 6.6 |
| 16 | 0.312 | 25,770 / 21,666 / 19,223 | 81.7 / 280.0 / 1,108.3 | 28.9 |
| 17 | 0.0780 | 112,879 / 33,586 / 86,581 | 81.7 / 280.0 / 1,108.3 | 112.5 |
| 18 | 0.0195 | 485,491 / 165,534 / - | 81.7 / 280.0 / - | 84.5 |
| 19 | 0.00488 | 1,751,586 / 653,016 / - | 81.7 / 280.0 / - | 320.3 |
| total | | | | **552.9** |

(P2 at z15-16 has under 20 bench tiles, so the zoom-wide figure stands in.)

Totals, recommended compaction (MB):

| sub-pack | S2 | high-res | high-res without z19 | S2 outside coverage (owner: yes) | imagery total, before outside |
|---|---|---|---|---|---|
| north | 42.6 | 552.9 (378-1,004) | 232.6 | 3.3 | 595.5 |
| central | 67.4 | 0 | 0 | 13.2 | 67.4 |
| south | 32.4 | 0 | 0 | 16.0 | 32.4 |
| caysal | 7.3 | 0 | 0 | 4.9 | 7.3 |
| **one pack** | **149.7** | **552.9 (378-1,004)** | **232.6** | **37.4** | **702.6 (528-1,154)** |

- Range: the high-res figure is priced with each class's own Hope Town density. Low = every class at the P2 density
  (smoothest seen), high = every class at the P1 harbour density.
- Owner rulings 2026-11-30: S2 outside coverage yes, z19 kept, one pack. Imagery to build: 702.6 + 37.4 = **740.0 MB**
  (range 565-1,191). The S2 layer draws on P1-P4 plus the water outside coverage, i.e. all imagery water
  (`priority.s2_area`): 187.1 MB (estimate.json `s2_mb`).
- Without z19: 149.7 + 232.6 = 382.3 MB. With per-class quality (option c) instead: 545.2 MB.
- Not in these figures: vector and other layers (the OSM vector bench layer is 6.3 MB), styles, sprites, search.
- Held-out check (2026-11-30, `python -m gisnav.bench_raster heldout`; data/work/bahamas/bench/heldout-check.json):
  10 z15 blocks under area-weighted random points in footprint P2/P3 at least 5 km from the Hope Town box (seed 2026),
  57.4 MB read. Pass band set before the run: P2 z17-19 and P3 z17 between the estimate's low (Hope Town P2) and high
  (P1) density. All four pass (bytes/km2 at the Hope Town latitude): P2 z17 76,529, z18 274,895, z19 864,511; P3 z17
  106,697. Thin sample: 1.2 km2 of P2 and 3.3 km2 of P3 drawn, from 5 blocks.
- NOAA data share: only 5 of the 10 blocks have NOAA pixels; share 0.501 against the 0.691 measured at Hope Town
  (whose box was chosen where the flights are). North high-res re-priced with the held-out P2/P3 densities: 677.4 MB
  at share 0.691, 490.9 MB at 0.501 (estimate 552.9, range 378-1,004). Imagery total about 0.68-0.87 GB: one pack,
  one release volume, no fallback needed.
- Built 2026-11-30 (`gisnav.imagery.bahamas`; packs/bahamas/tiles): imagery-s2 **152.5 MB** (36,941 tiles, estimate
  187.1); imagery-noaa z15-17 **148.7 MB** (25,035 tiles) + imagery-noaa-detail z18-19 **697.5 MB** (89,187 tiles) =
  **846.2 MB** NOAA (estimate 552.9, range 378-1,004; above the held-out re-pricing 490.9-677.4).
  Imagery total **998.7 MB**, one release volume. Reads: S2 13.82 GB planned; NOAA store 2,479 z15 blocks, none
  failed, 1,116.9 km2 of the 2,127.4 km2 P1-P3 mask imaged (share 0.525).
- Why NOAA is above the re-pricing (store per zoom vs estimate.json north, MB): z15 7.8 / 6.7, z16 28.8 / 29.3,
  z17 112.1 / 114.0, z18 156.2 / 85.7, z19 542.0 / 324.6. z15-17 match; the whole excess is z18-19 in P1-P2. It is
  not the alpha edge tiles of the narrow mask (z19 with alpha 5.0 kB/tile, opaque 8.0 kB): opaque z19 water averages
  about 1.7 MB/km2, the top of the pilot spread (0.65-1.75), while the one P2 held-out site (Hope Town, 1.2 km2,
  3.7 kB/tile) sat at its bottom. Future high-res estimates should price P1-P2 at the top of the spread.

## 5. Packaging
Constraints: release assets under 1.9 GiB per volume (0014, `gisnav bundle`); a layer over 1.9 GiB is split by zoom
band (pack-format section 2); iPhone quota 41.23 GB (0017 amendment), so size on the phone is not the limit.

Recommendation: **one pack `bahamas`**, imagery in one file per source (0022):
- `imagery-s2` (z8-14, 152.5 MB built, all imagery water), `imagery-noaa` (z15-17, 148.7 MB, P1-P3) and
  `imagery-noaa-detail` (z18-19, 697.5 MB, P1-P2), Abaco and Grand Bahama; all optional layers like SF. NOAA is two
  files of one store so P3 overzooms z17 above z17 instead of showing Sentinel-2.
- The whole imagery set is 998.7 MB built, so one pack fits in one release volume. No layer needs splitting.

Why not sub-packs (north, central, south, caysal): 85 % of the imagery bytes are in the north zone (79 % are NOAA
high-res), so the other sub-packs would be 7-70 MB each. Splitting adds four manifests, routes that cross packs (the
research has 13 `crossing` features: 8 routes, 5 cuts) and search spread over packs, to save friends who skip the north about 0.6 GB.
Revisit if a second high-res source adds detail in the central or south groups.
