# 0024 Bahamas imagery compaction
Status: ACCEPTED (owner, 2026-11-30)
Date: 2026-11-30

## Context
SF and GY water imagery is WebP q90 at the source's native zoom (0017). Applied to the Bahamas hierarchy (0021),
z18-19 over all of P1-P3 inside the NOAA strips would make the high-res layer about 2.5x larger (bench option b).
The bench (docs/bahamas-compaction-bench.md) measured options a-h on two pilots: NOAA Dorian at Hope Town
(105 z15 blocks, 19,453 tiles) and Sentinel-2 over the northern Exumas (553 tiles). Pass criterion set before the
run: SSIM at least 0.98 against q90 inside P1/P2 for the recommended combination.

## Decision
- b: high-res z18-19 only in P1-P2 (P3 stops at z17): -59.6 % of the NOAA layer.
- d: tiles whose colour standard deviation is under 3 (0-255) and that are fully opaque become one flat colour,
  quantised to 4 levels, so identical tiles dedupe in PMTiles: a further -0.6 points.
- WebP q90 (method 6) for every class and both sources, as in SF and GY.
- Result: P1 SSIM 0.9992 mean / 0.9919 p5, P2 0.9951 / 0.9801. Criterion met.
- National estimate (docs/bahamas-imagery-hierarchy.md section 4): S2 149.7 MB + NOAA 552.9 MB (range 378-1,004)
  = 702.6 MB of imagery in one pack, plus 37.4 MB of S2 outside coverage (owner, 0020): 740.0 MB.
- Fallback if the pack must shrink, in this order: P3 high-res and S2 P3/P4 at q85 (about -33 % of those bytes,
  SSIM about 0.96-0.97); then option c (P3 q75, P4 q65); then no z19 (option h).

## Alternatives considered
- c, quality by class (P1-P2 q90, P3 q75, P4 q65): 0.55 GB instead of 0.70, but SSIM 0.94-0.96 in P3/P4 with p5
  down to 0.85. Not chosen while the pack fits.
- e, 512 px tiles: -2.4 % (NOAA) and -1.9 % (S2), P1 p5 0.972 (under the bar), and a tile-size change in style
  and viewer. Rejected.
- f, AVIF: not measured; Pillow in the env has no AVIF encoder, and MapLibre Native iOS decode is unverified.
- g, vector settings: production settings kept (6.32 MB; maxzoom 12 saves 1.4 MB and loses detail; all tags +17 %).
- h, no z19: high-res 553 -> 233 MB, z18 overzoomed (0.53 m/px). Owner kept z19 (2026-11-30).

## Consequences
- The pipeline needs per-class zoom limits for one layer (z18-19 masked to P1-P2) and the snap step before
  encoding; SF and GY are unchanged.
- The estimate rests on one pilot per source. Before the full build, a held-out bench on 5-10 random NOAA blocks in
  P2/P3 away from Hope Town checks the high-res density (about 150 MB of reads).
