# Bahamas compaction bench (2026-11-30)

Reader: the owner, choosing how the Bahamas imagery is compacted (decision 0024, PROPOSED). Code:
`src/gisnav/bench_raster.py` (raster, options a-f, h), `src/gisnav/bench_bahamas.py` (vector, option g),
`src/gisnav/imagery/compact.py`. Outputs (not committed): `data/work/bahamas/bench/rows-{noaa,s2}.jsonl`,
`bench-report.json`, `vector.json`.

## Pilots and method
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

## Results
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

## Recommendation (0024)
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

## Limits
- One pilot per source. Hope Town is a harbour (boats, docks, reef), so its P1 density is high. P2 there is small
  (1.7 km2 drawn at z19), and P2 densities come from it. The size estimate gives a range for this reason.
- 69.1 % of footprint water in the Hope Town blocks has NOAA pixels (strips fill the 1.5' tile boxes only in part);
  the estimate uses that share for the whole footprint.
- Bench pyramids (z15-17 from z19, z8-13 from z14) use the production 2x2 alpha-weighted mean.
