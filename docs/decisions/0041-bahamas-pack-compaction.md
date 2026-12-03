# 0041 Bahamas pack: the same detail in fewer bytes (compaction settings per region)
Status: PROPOSED
Date: 2026-12-03
Uses: 0024 (imagery compaction b + d), 0036 (composite), 0032 (satellite-derived depths), 0035 (hard bottom).

## Context
The owner wants the Bahamas pack (0.1.13, 1,704 MB, 11 layers) at its current detail but smaller. Imagery is 84 %
of it; the satellite-derived depth layers carry every polygon traced at 10 m into their lowest zooms (70 KB per z10
tile). Bench, options and numbers: `docs/bahamas-compaction-bench.md` (0041 section).

## Decision
A region may set `rules.compaction` in `regions/regions.yaml`; only the Bahamas does. Code:
`gisnav.imagery.compaction`.
1. Hidden tiles: an imagery tile is left out when layers drawn above it in the Imagery group are opaque over it, at
   its zoom and at every higher zoom up to theirs (composite under OrbView-3 / NOAA, OrbView-3 under NOAA). The map
   never shows those tiles, so nothing changes on screen. -8.2 MB.
2. WebP quality: the shipped q90 tiles are re-encoded once, at q87 (composite, Sentinel-2, OrbView-3) and q86
   (NOAA, NOAA detail). That is the lowest quality per layer with mean SSIM >= 0.975 on the pilot. It was confirmed
   against the tiles shipped now, on a fresh 300-tile sample (mean SSIM >= 0.97, no tile under 0.90) and on 1,000
   uniformly drawn tiles per layer (none under 0.90, lowest 0.931). About -289 MB.
3. The step runs only on purpose (`python -m gisnav.imagery.compaction bahamas`). It rewrites the pack's imagery
   files in place, keeping the build's originals in `data/work/bahamas/compaction/original/` (`--restore` puts them
   back). Assemble never rewrites tiles. It only checks that each layer with left-out tiles ships with the layers
   that hide them, and that they still cover them.

Together, about 1,704 -> 1,407 MB (-17.4 %), estimated: the build has not been run.

## Alternatives considered
- Vector simplification below the max zoom (depth-sdb, depth-sdb-hd, bottom-hard, 4 -> 8 units of 4096): -18.6 MB
  measured on full rebuilds, with the max-zoom tiles byte-identical. Not set: on the 512 px vector tiles, 8 units is
  1 CSS px (2 px just before the next zoom), over the 0.5 px bar. The setting exists
  (`rules.compaction.simplification`); the owner may accept it. 16 units: -15 % more, at 2-4 px.
- WebP q85: about -10 % more imagery than item 2. It passes the bar on four layers by under 0.002 and fails on the
  composite (0.968): inside sampling noise.
- Lossy alpha, near-uniform snapping on OrbView-3, giving NOAA / OrbView-3 z15 up to the composite: nothing or
  almost nothing to gain, or different pixels.
- Dropping a zoom (NOAA z19, OrbView-3 z17, Sentinel-2 z14): each zoom holds detail its parent lacks (SSIM of the
  overzoomed parent 0.69-0.94).
- AVIF: no encoder in the environment, and Safari decoding through the viewer is unverified on the iPhone. The next
  option if the pack must shrink further.
- Rebuilding imagery from source at a lower quality instead of re-encoding: needs the network stores again (tens of
  GB of reads), for a gain the confirmation sample already bounds.

## Consequences
- Other regions are unchanged. A test checks that no other region has the block and that their tile configs are
  the defaults.
- The imagery files become a second generation (q90 then q86/q87). A rebuilt layer arrives at q90 and is compacted
  by the next run of the step. Applying a different quality to an already re-encoded file is refused. The originals
  take 1.43 GB in data/work.
- After compaction, a composite rebuild reads the NOAA / OrbView-3 z15 tiles at q86/q87; rebuild the composite
  first if that matters.
- Manifest descriptions and notes say what was done ("WebP q90 re-encoded at q87", hidden tiles left out).
