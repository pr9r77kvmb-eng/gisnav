# Bahamas compaction bench

Reader: the owner, deciding whether the Bahamas pack ships compacted (decision 0041, PROPOSED). The second part
is the earlier imagery bench behind decision 0024 (2026-11-30).

## 0041: the same detail in fewer bytes (2026-12-03, pack 0.1.13)

Code: `scripts/compaction_measure.py` (bytes per layer and zoom), `scripts/compaction_raster_pilot.py` (raster
options on real tiles), `scripts/compaction_vector_pilot.py` (vector rebuilds), `src/gisnav/imagery/compaction.py`
(the settings and the step), settings in `regions/regions.yaml` (bahamas `rules.compaction`). Outputs (not
committed): `out/compaction/`.

### Before: where the 1,704 MB are
| layer | MB | zooms: MB |
|---|---|---|
| imagery-noaa-detail | 532.0 | z18 121.3, z19 410.5 |
| imagery-composite | 396.2 | z15 396.0 |
| imagery-orbview3 | 204.1 | z15 8.1, z16 37.8, z17 158.2 |
| imagery-s2 | 152.5 | z8-12 17.3, z13 34.5, z14 100.6 |
| imagery-noaa | 148.2 | z15 7.8, z16 28.8, z17 111.6 |
| depth-sdb-hd | 125.3 | z10 5.6, z11 13.3, z12 18.4, z13 26.6, z14 61.4 |
| depth-sdb | 37.3 | z10 3.1, z11 6.8, z12 10.0, z13 17.4 |
| bottom-hard | 28.6 | z11 4.1, z12 5.6, z13 8.2, z14 10.7 |
| coast, marine, land | 17.9 | |
| other files (styles, assets, search, routing) | 62.0 | |

Imagery is 1,433 MB (84 %). Exact duplicate tiles are already stored once by the PMTiles writer (it saves 1.9 MB
of imagery here, 3.8 MB of vectors). The SDB layers' low zooms are heavy for what they show: 70 KB per z10 tile in
depth-sdb-hd, because every polygon traced at 10 m goes into every zoom, simplified by only 4/4096 of a tile.

### Pass criteria (set after the pilot, before the run that counts; `out/compaction/criterion.json`)
- Raster: per layer, a fresh sample of 300 tiles (seed 1; the pilot was seed 0), drawn with probability
  proportional to stored bytes: mean SSIM >= 0.97 and no tile below 0.90, against the decode of the tile shipped
  now (SSIM over RGB after compositing on grey, `imagery.compact.ssim_rgba`). The brief's default bar, unchanged.
  Quality chosen per layer before the confirmation: the lowest whose pilot mean is >= 0.975 (a 0.005 margin for
  sampling). Near miss (mean 0.965-0.97 or minimum 0.88-0.90): that layer goes up one quality step, the bar stays.
- Vector: the max-zoom tiles byte-identical to the shipped ones (so the same features and vertices where the map
  is most detailed, and above it, where it overzooms); lower zooms lose under 0.1 % of features; the tolerance at
  most 0.5 CSS px at the tile's own zoom. (I first took 8 of 4096 units as 0.5 px; the red-team review showed the
  vector sources use MapLibre's default 512 px tiles, so 8 units is 1 px. See V1.)
- Hidden tiles: exact by construction (a tile is left out only where layers drawn above it are opaque over it at
  its zoom and at every higher zoom up to theirs).
- Added after the red-team review, before running it: 1,000 tiles per layer drawn uniformly without replacement
  (small, near-flat tiles count as much as large ones), at the chosen quality: no tile under 0.90.

### Options and results
| option | what | result | verdict |
|---|---|---|---|
| V1 | vector simplification below the max zoom, 4 -> 8 units (s16 also run) | full rebuilds from the work GeoPackages: depth-sdb-hd -8.9 % (s16 -14.1 %), depth-sdb -9.8 % (-15.6 %), bottom-hard -13.2 % (-20.2 %); max-zoom tiles byte-identical in all three; features lost below the max zoom 0.00-0.06 % | **fail**: 8 units is 1 CSS px on the 512 px vector tiles (2 px just before the next zoom), twice the 0.5 px bar; not set. The mechanism stays (`rules.compaction.simplification`) if the owner accepts 1 px for 18.6 MB |
| R1 | leave out tiles hidden under opaque tiles of layers drawn above (same group; same zoom and every higher zoom up to theirs) | composite: 399 z15 tiles under opaque OrbView-3 / NOAA (4.9 MB); OrbView-3: 143 z16-17 tiles under opaque NOAA (3.3 MB) | **pass** (exact); the viewer switches the Imagery group as one and draws it in pack order (`viewer/app.js`), checked against the composed style by a test |
| R2 | WebP quality, re-encoding the shipped q90 tiles | below | **pass** at q86-q87 |
| R3 | lossy alpha (`alpha_quality` 90/80/60) | +0.3 % to -1.2 % on tiles with alpha; nothing overall | reject: no gain |
| R4 | drop a zoom (the map overzooms the parent) | SSIM of each tile against its parent quarter upsampled: S2 z14 0.943 mean (p5 0.886), NOAA z17 0.874, NOAA z19 0.872 (p5 0.710), OrbView-3 z17 0.690 | reject: every zoom carries detail the parent lacks (no zoom is beyond its source's resolution) |
| R5 | NOAA / OrbView-3 z15 given up to the composite (same zoom, it covers all water) | SSIM against the composite's tile: NOAA 0.54 mean, OrbView-3 0.90 (the composite takes Sentinel-2's colour); the composite's alpha covers theirs in 12 of 21 / 9 of 15 tiles | reject: different pixels; 16 MB at most |
| R6 | snap near-uniform tiles (0024 d) on OrbView-3, the one imagery layer without it | 0 of 300 sampled tiles flat enough | reject: nothing to gain |
| R7 | AVIF | no AVIF encoder in the gisnav Pillow (13.0); decoding by Safari through MapLibre GL JS and the pmtiles protocol is not verified on the iPhone | not measured; owner item if more is needed |
| V2 | drop duplicate attributes (depth_m beside depth_ft) | the styles sort labels by depth_m (`sdb.style`); MVT stores each value once per tile | not done: small, needs a style change |

WebP quality (R2), bytes against the shipped file and SSIM against the shipped decode. Confirmation sample (seed 1),
300 tiles per layer; the pilot (seed 0) is within 0.001 of these means and 0.006 of these byte ratios.

| layer | q90 again | q89 | q88 | q87 | q86 | q85 | chosen |
|---|---|---|---|---|---|---|---|
| composite | x0.933; 0.990 / 0.971 | x0.892; 0.985 / 0.961 | x0.836; 0.980 / 0.957 | **x0.781; 0.976 / 0.949** | x0.727; 0.971 / 0.939 | x0.680; 0.968 / 0.925 | q87 |
| s2 | x0.945; 0.990 / 0.975 | x0.904; 0.986 / 0.969 | x0.857; 0.982 / 0.958 | **x0.808; 0.978 / 0.951** | x0.759; 0.974 / 0.937 | x0.715; 0.971 / 0.932 | q87 |
| noaa | x0.957; 0.993 / 0.983 | x0.920; 0.990 / 0.979 | x0.877; 0.985 / 0.970 | x0.828; 0.981 / 0.963 | **x0.781; 0.976 / 0.955** | x0.734; 0.971 / 0.945 | q86 |
| noaa-detail | x0.964; 0.994 / 0.985 | x0.930; 0.990 / 0.977 | x0.888; 0.986 / 0.970 | x0.841; 0.981 / 0.964 | **x0.794; 0.976 / 0.957** | x0.748; 0.971 / 0.947 | q86 |
| orbview3 | x0.959; 0.992 / 0.968 | x0.923; 0.988 / 0.959 | x0.882; 0.984 / 0.946 | **x0.841; 0.980 / 0.938** | x0.801; 0.975 / 0.926 | x0.762; 0.971 / 0.917 | q87 |

Cells: bytes ratio; mean SSIM / lowest tile. Every chosen quality passes on the fresh sample. q85 would pass the
bar on four layers too, but by under 0.002 (composite fails at 0.968), inside sampling noise.

Uniform check at the chosen quality (seed 2, 1,000 tiles per layer, without replacement; `raster-uniform.json`):
| layer | q | mean | 1st percentile | lowest | under 0.90 |
|---|---|---|---|---|---|
| composite | 87 | 0.980 | 0.956 | 0.945 | 0 |
| s2 | 87 | 0.983 | 0.956 | 0.946 | 0 |
| noaa | 86 | 0.983 | 0.960 | 0.954 | 0 |
| noaa-detail | 86 | 0.981 | 0.963 | 0.955 | 0 |
| orbview3 | 87 | 0.982 | 0.954 | 0.931 | 0 |

None of 5,000 under 0.90: the share of failing tiles is under 0.3 % per layer (95 % confidence).

### After (estimate; the build has not been run)
| layer | before MB | after MB | change | how |
|---|---|---|---|---|
| imagery-noaa-detail | 532.0 | 422.6 | -20.6 % | q86 |
| imagery-composite | 396.2 | 305.6 | -22.9 % | hidden tiles, q87 |
| imagery-orbview3 | 204.1 | 168.9 | -17.2 % | hidden tiles, q87 |
| imagery-s2 | 152.5 | 123.2 | -19.2 % | q87 |
| imagery-noaa | 148.2 | 115.7 | -21.9 % | q86 |
| depth-sdb-hd, depth-sdb, bottom-hard | 191.3 | 191.3 | 0 | (V1 not set; it would be -18.6 MB) |
| coast, marine, land | 17.9 | 17.9 | 0 | |
| other files | 62.0 | 62.0 | 0 | |
| **pack** | **1,704.1** | **about 1,407** | **-17.4 %** | |

Raster after = (bytes - hidden tiles) x the confirmation sample's byte ratio. End-to-end check on a copy of
OrbView-3 and NOAA (`out/compaction/e2e_run.py`, `e2e_check.py`): the step wrote 168.0 MB (estimate 168.9) in
179 s on 22 processes; it left out exactly the 143 hidden tiles; 300 tiles of its output drawn afresh (seed 7)
score SSIM 0.981 mean, 0.936 lowest against the shipped tiles; a second run skipped the file.

### Build (the long job; not run here)
From the main checkout, Git Bash:

    . scripts/env.sh
    python -m gisnav.imagery.compaction bahamas --dry-run   # what it will do (seconds)
    python -m gisnav.imagery.compaction bahamas             # about 243,000 tiles, about 1 h on 22 processes
    GISNAV_OPTIONAL_LAYERS=imagery-s2,imagery-noaa,imagery-noaa-detail,imagery-orbview3,imagery-composite       python -m gisnav build --region bahamas --layers assemble

The compaction step runs only when called; assemble never rewrites tiles, it only verifies (each layer with
left-out tiles must ship together with the layers that hide them, and those must still cover them, or assemble
stops). The step rewrites the pack's imagery files in place and records what it did in each file's PMTiles metadata
(`gisnav_compaction`), so a second run skips them. Before it first rewrites a file it copies the build's original
to `data/work/bahamas/compaction/original/` (1.43 GB); `python -m gisnav.imagery.compaction bahamas --restore` puts
the originals back. A rebuilt layer (fresh q90, no record) is compacted by the next run of the step. Timing from
the end-to-end run: OrbView-3, 11,204 tiles (the largest), 179 s.

### Limits
- SSIM is against what ships now (q90), not against the source: it measures what compaction loses, not absolute
  quality. Mean SSIM 0.976 is the level the 0024 bench measured for P3 at about q85 from source; 0024 held q85 in P3
  as its first fallback.
- Re-encoding is a second generation. A later composite rebuild reads the NOAA and OrbView-3 z15 tiles from the pack
  (`composite.read_pack_z15`), so after compaction it would read q86/q87 inputs; rebuild the composite before
  compacting those two, or accept it.
- Red-team review (a fresh agent, 2026-12-03) found: the step was first run inside every assemble and overwrote
  the pack with no copy (now run on purpose, originals kept, `--restore`); the vector tolerance was 2x what I
  stated (V1 now fails); hidden tiles were checked against files, not against layers that ship (now checked in
  assemble), and only at the same zoom (now every higher zoom); the 300-tile samples were drawn with replacement and
  weighted by bytes (uniform check added). Not tested: the display on the iPhone.
- A layer drawn above a hidden tile must keep covering it. Every assemble checks each left-out tile against the
  layers above and stops with a message if one is bare (restore or rebuild the lower layer). NOAA and OrbView-3 z15
  tiles, which the composite build reads, are never left out.
- One sample of 300 tiles per layer per seed; byte ratios agree between seeds within 0.006.
- The viewer's display was not looked at on the iPhone. The vector layers are unchanged; the raster change is within
  the SSIM bars above.

## 0024: imagery compaction bench (2026-11-30)

Reader: the owner, choosing how the Bahamas imagery is compacted (decision 0024, PROPOSED). Code:
`src/gisnav/bench_raster.py` (raster, options a-f, h), `src/gisnav/bench_bahamas.py` (vector, option g),
`src/gisnav/imagery/compact.py`. Outputs (not committed): `data/work/bahamas/bench/rows-{noaa,s2}.jsonl`,
`bench-report.json`, `vector.json`.

### Pilots and method
- High-res: NOAA NGS Dorian 2019 over the Hope Town pilot (Abaco), 105 z15 blocks warped to z19, z15-19 tiles.
  19,453 tiles in the base layer: P1 6,017, P2 543, P3 12,893 by best class; no P4 here (the 5-mile coast band covers
  the whole box). 32 min on 20 processes.
- Sentinel-2: our composite over the northern Exumas pilot (all water, q90 store), z8-14, 553 tiles (P1 120, P2 69,
  P3 208, P4 156). 8 min.
- Production encoder: WebP method 6, alpha dropped when a tile is fully opaque (imagery/water.encode). Every byte
  count is a real encode of the real tile.
- Base = all imagery water (shallow + tidal seam) at q90, every zoom. SSIM: mean over RGB after compositing on grey,
  of each tile's encode against the q90 decode of the same pixels (so it measures what the option loses, not the
  source quality). "p5" = 5th percentile over tiles.
- Each tile takes the best class it touches. Exact dedup (identical bytes stored once) is what the PMTiles writer
  already does (pmtiles Writer, hash per tile).
- A probe run exposed a wrong base: the first base mask was `shallow` alone, smaller than the classes (they include
  tidal wetlands). The base is now shallow plus the classes; both benches were rerun.

### Results
Change against the base of the same source. SSIM per class: mean / p5; 1 = pixels unchanged.

| option | what | NOAA high-res (127.0 MB base) | S2 (3.14 MB base) | SSIM P1 | SSIM P2 | notes |
|---|---|---|---|---|---|---|
| a | imagery only in P1-P3 (high-res) / P1-P4 (S2) | 0.0 % | 0.0 % | 1 | 1 | pilots lie inside P1-P3 / coverage; nationally the cut is set by 0020-0021 (no high-res in P4, nothing outside coverage) |
| b | z18-19 only in P1-P2 (high-res) | **-59.6 %** | n/a | 1 | 1 | P3 stops at z17 |
| c | quality by class: P1-P2 q90, P3 q75, P4 q65 | -61.9 % (b + c) | -32.3 % | 1 | 1 | P3 SSIM 0.945 / 0.852 (NOAA), 0.961 / 0.923 (S2); P4 0.939 / 0.885 (S2) |
| d | snap near-uniform tiles (std < 3) + dedup | -60.2 % (b + d) | 0.0 % | 0.9992 / 0.9919 | 0.9951 / 0.9801 | 284 of 7,386 NOAA tiles merge; no S2 tile is flat enough |
| e | 512 px tiles | x 0.976 (-2.4 %) | x 0.981 (-1.9 %) | 0.984 / 0.972 | 0.994 / 0.9795 | NOAA P1 and P2 p5 under 0.98; S2 P1 0.988 / 0.978 |
| f | AVIF | not measured | | | | Pillow in the gisnav env has no AVIF encoder; AVIF decode in MapLibre Native iOS is unverified |
| g | vector (OSM land layers, 6.32 MB) | | | | | all tags +17.0 %; simplification 8 -4.5 %, 16 -9.0 %; maxzoom 12 -22.4 %, 14 +31.7 %; landcover 5 m -1.8 % |
| h | no z19 (optional, owner choice) | -86.4 % (b + h); -66 % against b | n/a | n/a | n/a | z18 overzoomed (0.53 m/px at 26.5 N, against 0.27 at z19); detail loss not measured by SSIM |

Quality curve (bytes against q90; SSIM mean / p5), curve sample of every 5th tile:

| class | q85 | q80 | q75 | q70 | q65 | q60 |
|---|---|---|---|---|---|---|
| NOAA P1 (1,206 tiles) | 0.68; 0.964 / 0.936 | 0.51; 0.950 / 0.907 | 0.39; 0.939 / 0.882 | 0.35; 0.935 / 0.873 | 0.33; 0.931 / 0.864 | 0.30; 0.926 / 0.852 |
| NOAA P3 (2,577) | 0.67; 0.969 / 0.936 | 0.49; 0.958 / 0.906 | 0.37; 0.949 / 0.882 | 0.34; 0.946 / 0.875 | 0.31; 0.943 / 0.865 | 0.29; 0.939 / 0.855 |
| S2 P3 (43) | 0.68; 0.973 / 0.947 | 0.52; 0.967 / 0.930 | 0.42; 0.963 / 0.923 | 0.39; 0.962 / 0.922 | 0.36; 0.960 / 0.915 | 0.34; 0.958 / 0.911 |
| S2 P4 (30) | 0.67; 0.961 / 0.938 | 0.50; 0.952 / 0.922 | 0.39; 0.946 / 0.913 | 0.36; 0.944 / 0.907 | 0.33; 0.941 / 0.900 | 0.31; 0.938 / 0.895 |

Every step down from q90 costs SSIM fast (q85 already loses about 0.03-0.04), and the steepest saving is q90 -> q85.

### Recommendation (0024)
- b + d at WebP q90 everywhere. NOAA: -60.2 % against the base. Acceptance check (set before the run): SSIM at
  least 0.98 against q90 inside P1/P2 for the recommended combination. Met: P1 0.9992 mean / 0.9919 p5, P2 0.9951 /
  0.9801.
- Not recommended:
  - c: on the national estimate it saves 84 MB of high-res and 74 MB of S2 (0.70 -> 0.55 GB) for SSIM 0.94-0.96 in P3/P4
    with p5 down to 0.85. Hold it as the first fallback if the pack must shrink (P3 to q85 first).
  - e: 2 % for a P1 p5 below the bar, and a tile-size change in the style and viewer.
  - g: keep the production vector settings (the vector layer is a few MB; maxzoom 12 would lose detail for 1.4 MB).
- h (no z19) is the owner's call: it cuts high-res from 553 to 233 MB nationally (section 4 of
  `bahamas-imagery-hierarchy.md`). The pack fits without it, so the default is to keep z19.

### Limits
- One pilot per source. Hope Town is a harbour (boats, docks, reef), so its P1 density is high. P2 there is small
  (1.7 km2 drawn at z19), and P2 densities come from it. The size estimate gives a range for this reason.
- 69.1 % of footprint water in the Hope Town blocks has NOAA pixels (strips fill the 1.5' tile boxes only in part);
  the estimate uses that share for the whole footprint.
- Bench pyramids (z15-17 from z19, z8-13 from z14) use the production 2x2 alpha-weighted mean.
