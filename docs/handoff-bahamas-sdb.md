Model: Opus or Fable, effort high. Next work is owner-gated: a national optional imagery layer, a national vector layer and release steps.

# Handoff: Bahamas depths and imagery after 2026-12-02 (afternoon session)

## Project and goal
OFFLINE GIS NAV: offline topo and marine maps for the owner's iPhone, built by `python -m gisnav` on this Windows
laptop into region packs, shown in the web viewer. Owner request of 2026-12-01: the Bahamas pack "drastically lacks
imagery and depth detail", above all around Andros, Bimini, the Abacos, Grand Bahama and the Berry Islands; fix it
with free sources. On 2026-12-02 the owner accepted a non-commercial imagery source (0034) and asked for the same
imagery for South Florida "if the data is better" (looked at: no layer recommended).

## State (verified 2026-12-02)
- Branch `bahamas-sdb`, worktree `.claude/worktrees/bahamas-sdb`, on top of main 9b46cbc. Not merged, not pushed.
  Environment: docs/handoff-phase5.md "Where to work". Last commits: 68d3c9e (Bahamas mosaic look and
  imagery-planet-nc pilot), and the commit that carries this file.
- Tests: full suite 421 passed, 3 skipped (2026-12-02, 33 min, after 68d3c9e). The sessions on this branch changed
  scripts and documents only, no package code.
- Pack `packs/bahamas` 0.1.10, 1,279.3 MB, unchanged. Not bundled, not released.
- Decisions, all PROPOSED: 0032 (satellite depths), 0033 (OrbView-3), 0034 (atlas licence, bathymetry check, both
  mosaic looks, the imagery-planet-nc pilot and its recommendation), 0035 (hard-bottom layer).

### Results of this session (details in 0034)
- Bahamas mosaic: covers every bank except a 297 km2 square of imagery water on Cay Sal Bank (23.57-23.72 N,
  79.63-79.80 W). About 1.7 times as sharp as imagery-s2: at 11 NOAA sites it is sharper at 10 and level at 1, with
  median blur 1.0 z15 px against 1.75 (`planet_mosaic_look.py --sharpness`). Its tone differs from the composite by
  tile, in both directions, and on the flats. Small clouds, seams, thin colour streaks.
- Pilot imagery-planet-nc on 17RPJ, 18RTQ, 18QUM and 17RQH (26,331 km2): z15 q90 2.5-3.8 kB/km2. Nationally about
  390 MB at z15 q90 (300-450) or 140 MB at q75.
- Recommendation (PROPOSED): one optional file, off by default, z15 only, above imagery-s2 and below imagery-noaa and
  imagery-orbview3, never blended; it does not replace imagery-s2.
- An independent review led to the three added tiles, the 11-site sharpness measure and the rewording of the cloud
  measure ("disagreement", not an upper bound on cloud).
- Found: imagery-s2 has a cloud and shadow at 25.20-25.24 N, 78.97-79.01 W (south of Bimini).

### Data on disk (shared data/, git-ignored)
- data/raw/allen-coral-atlas/package/: the regional archive and the four e-mailed packages (download-log.jsonl).
- data/work/allen-coral-atlas/: benthic.gpkg, geomorphic.gpkg, bahamas-bathy/, bahamas-mosaic/ (satellite_imagery_0.tif
  21.9 GB, its pixels on the z15 tile grid; overview-1pct.png + .aux.xml; seagrass_2023_0.tif).
- data/work/bahamas/planet-nc-pilot/: imagery-planet-nc-<tile>.pmtiles, report-<tile>.json, bright-<tile>.png,
  run-<tile>.log for the four tiles. data/work/bahamas/planet-mosaic/: look.json, sharpness.json.
- data/work/bahamas/sdb/, benthic-pilot/: as before (0032, 0035).
- Free disk 219 GB on 2026-12-02. Guard: ask under 150 GB. D: has 836 GB free (unused).

## Decisions and constraints
- Pass criteria, routing gate and truth data of 0032 unchanged; do not change them without the owner.
- Non-commercial imagery (0034): own optional file, off by default, own attribution naming Planet and CC BY-NC-SA 4.0,
  manifest marks the licence, release notes say so; never blended into a free layer.
- The Andros west flats, the z11 routing overview tiles and the ATL24 surface datum remain unchecked.
- Rejected: atlas bathymetry as fill; a bottom-type routing rule; a flats mask; the Planet mosaic for South Florida;
  OrbView-3 as a sharpness reference (its detail at 10-30 m is Sentinel-2's own).
- Harness notes: Bash heredocs with apostrophes fail (write scripts with the Write tool). Create a log's folder before
  redirecting into it. A throwaway pack for screenshots needs manifest `files[]` entries (size, sha256) and a `bounds`
  per layer (benthic_pilot.make_pack).

## Open questions for the owner (defaults in brackets)
1. imagery-planet-nc (0034 recommendation): build it nationally as an optional z15 layer? Quality q90 (about 390 MB)
   or q75 (about 140 MB)? [Yes, q90, as the other imagery layers.]
2. Accept 0035 (hard-bottom layer, about 53 MB)? [Wait for the owner.]
3. Accept 0032-0035; merge `bahamas-sdb`; bundle and release. [Wait for the owner.]
4. Atlas account: every requested file is down; the saved areas "Bahamas gisnav" and "Florida Keys to Naples gisnav"
   may be deleted.
5. Truth filter (0032): drop only track 1376 of 2018-12-27, or leave. [Leave.]
6. Routing in tiles with no ICESat-2 samples under 3 m (17QQF, 18QUK, 18QTK, 18QTL). [Display only.]
7. One sea-surface datum for the region instead of one per tile (about a day). [Not now.]
8. The viewer has not been looked at by a person since 0.1.10.

## Next tasks (each ends at a commit)
1. If the owner says yes to question 1: a module `src/gisnav/imagery/planet_nc.py` beside orbview3.py
   (block reader and masking from scripts/planet_nc_pilot.py; z15 only; WebP at the owner's quality, snapped).
   Also: a manifest entry with `optional`, the licence marked, the source entry naming Planet, CC BY-NC-SA 4.0 and the
   Allen Coral Atlas; a style fragment above imagery-s2; and tests. Acceptance: national size within the 0034
   estimate, z15 screenshots at Bimini and the Berry Islands in the viewer, fast and full tests.
2. If the owner accepts 0035: national `bottom-hard` build (a module beside sdb/layers.py, style fragment, manifest
   entry with the CC BY 4.0 attribution), first the cheap check of 0035 (hard-bottom polygons against the ENC's
   charted rocks and reefs on Cay Sal and Bimini). Acceptance: size, z13 and z15 screenshots, tests.
3. Release (after question 3): `python -m gisnav bundle --region bahamas`, `release-index` with a new tag, owner
   uploads (docs/release-packs.md), commit packs.json, push when told. The release notes must state the
   non-commercial term if imagery-planet-nc is in the pack.
4. iPhone check (owner) of depth-sdb-hd at z14-16 and of a route across the Exuma bank and one inside Andros.

## Files to read first
CLAUDE.md (both levels); docs/decisions/0034 (from "Mosaic, first look: Bahamas"), 0032 (Results to the end), 0035;
scripts/planet_nc_pilot.py, scripts/planet_mosaic_look.py and src/gisnav/imagery/orbview3.py (the pattern for an
optional imagery layer); docs/handoff-phase5.md for the environment.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again.
