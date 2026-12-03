Model: Opus or Fable, effort high. Next work: the 0033 walkthrough with the owner, then a new imagery module (numerics, registration) and a national build.

# Handoff: Bahamas imagery and depths after 2026-12-02 (evening session)

## Project and goal
OFFLINE GIS NAV: offline topo and marine maps for the owner's iPhone, built by `python -m gisnav` on this Windows
laptop into region packs, shown in the web viewer. Owner request of 2026-12-01: the Bahamas pack "drastically lacks
imagery and depth detail" (Andros, Bimini, the Abacos, Grand Bahama, the Berry Islands); fix it with free sources.
On 2026-12-02 the owner allowed the Planet mosaic (CC BY-NC-SA) as detail inside one composite imagery layer and
accepted that layer (0036).

## State (verified 2026-12-02)
- Branch `bahamas-sdb`, worktree `.claude/worktrees/bahamas-sdb`, on top of main 9b46cbc. Not merged, not pushed.
  Environment: docs/handoff-phase5.md "Where to work" (Git Bash: `. scripts/env.sh` of the main checkout, then
  `export PYTHONPATH="$(cygpath -w "$PWD/src")"` from the worktree).
- Commits of this session: 3c8741b (orbview3 reference readers: owning MGRS tile on top), 6bb4a19 (composite pilot,
  0036, EOX look, 0034 corrections), and the commit that carries this file (0036 accepted).
- Tests: fast 360 passed, 3 skipped (after 3c8741b). Full suite: 421 passed, 3 skipped (20 min, after 6bb4a19).
- Pack `packs/bahamas` 0.1.13, 1,704.1 MB, with imagery-composite and bottom-hard. Not bundled, not released.
- Decisions: 0032 ACCEPTED (owner rulings in it), 0033 ACCEPTED, 0034 ACCEPTED, 0038 ACCEPTED (decision 2 amended by the owner;
  imagery-planet-nc superseded by 0036), 0035 ACCEPTED with an amendment, 0036 ACCEPTED (z15 only).

### Composite pilot (details and numbers in 0036)
- scripts/composite_pilot.py: Sentinel-2 colour (orbview3.reference) x detail ratio (luma over its 6 m blur, clipped
  0.6-1.8) from one source per pixel: NOAA > OrbView-3 > mosaic. Mosaic registered per block (phase correlation;
  SHIFT0 = (-1.40, -0.96) z15 px where weak). Gate per z15 tile: correlation of the two details blurred 2 px >= 0.3.
  Mosaic cloud: brighter by 40 and by x1.4, white, 3x3 opening, grown 150 m. No Sentinel-2 cloud test.
- Pilot files: data/work/bahamas/composite-pilot/ (17RPJ, 18RTQ, 17RRH, 17RQH, 18RTQ-no-noaa; report-*.json;
  sharpness.json, sharpness-detail5m.json). National estimate z15 q90 about 445 MB; build about 40 min, 6 workers.
- `--figures` and `--sharpness` options; scripts/eox_look.py (EOX rejected, tiles cached in data/raw/eox-s2cloudless/).

### Data on disk (shared data/, git-ignored)
- As in 0034 and 0035 (allen-coral-atlas/, bahamas/sdb/, benthic-pilot/, planet-nc-pilot/, planet-mosaic/), plus
  bahamas/composite-pilot/ and raw/eox-s2cloudless/.
- Free disk on C: 107.1 GB at the end of this session (219 GB earlier the same day). Not from this project's data,
  packs, worktrees or the tests (data 183.8 GB, packs 13.2 GB, Temp 9.7 GB). The guard (ask under 150 GB) applies.
  D: had 836 GB free.

## Decisions and constraints
- 0034 decision 2 as amended: the mosaic only inside imagery-composite; that layer is its own optional file, off by
  default, CC BY-NC-SA 4.0 marked in the manifest, attribution naming every source; release notes must say so. The
  free layers (imagery-s2, imagery-noaa, imagery-orbview3) stay unchanged.
- 0036 owner ruling: build nationally, z15 only (not z13-14); imagery-planet-nc is not built.
- 0035 owner ruling: the cheap ENC check first; the bottom-hard style must read over the composite.
- 0032 owner rulings: track 1376 stays in; 17QQF, 18QUK, 18QTK, 18QTL display only; one datum per tile.
- Rejected (with evidence in the decisions): EOX cloudless; a Sentinel-2 cloud replacement in the composite; an
  unblurred gate; DETAIL_M 8 m (over-sharpens: band test in 0036); the separate imagery-planet-nc layer.
- Harness notes: Bash heredocs with apostrophes fail (write scripts with the Write tool). Create a log's folder before
  redirecting into it. `rm` with a variable path is blocked: use `"${D:?}"` or literal paths. A throwaway pack for
  screenshots needs manifest `files[]` entries (size, sha256) and a `bounds` per layer (benthic_pilot.make_pack).

## Open questions for the owner (defaults in brackets)
1. Resolved 2026-12-02: the drop was the system-managed pagefile (108 GB; a reboot shrinks it). After an
   owner-approved cleanup C: has 185 GB free; data/work/{sierra-tahoe,greater-yellowstone,canyon-country} are now
   junctions to D:\OFFLINE GIS NAV\data\work (south-florida stays on C:).
2. Atlas account cleanup: owner said "No need".
3. Merge `bahamas-sdb`, bundle and release: after the composite and bottom-hard layers. [Wait for the owner.]

## Next tasks (each ends at a commit)
1. Done 2026-12-02: decision walkthrough; 0033 and 0034 accepted by the owner as recommended.
2. Done 2026-12-02: src/gisnav/imagery/composite.py (z15 only; `build` national into the pack, `tile <MGRS>` into
   data/work/bahamas/composite/), tests/test_composite.py (16), style fragment, layer `licence` in the schema and
   pack-format.md. 17RRH, 17RPJ and 18RTQ rebuilt by the module are byte-identical to the pilot's z15 tiles.
3. Done 2026-12-02: national imagery-composite, 396.2 MB, in packs/bahamas 0.1.11 (1,675.5 MB; assembled with
   GISNAV_OPTIONAL_LAYERS=imagery-s2,imagery-noaa,imagery-noaa-detail,imagery-orbview3,imagery-composite). Results
   and screenshots in 0036 "National build".
4. Done 2026-12-02: ENC check passed (lift 12.2 at 100 m; misses 85 % of charted hazards); src/gisnav/bottom.py,
   tests/test_bottom.py, style fragment bottom.json, presets; bottom-hard 28.6 MB in pack 0.1.13 (1,704.1 MB). Results
   in 0035 "ENC check" and "National build". Open for the owner: the atlas classes patch reefs north of North Bimini
   as seagrass, so the layer misses them; drawing seagrass too would mark them (0035 decision 2).
5. Release (after question 3): bundle, release-index, owner upload, commit packs.json, push only when told; release
   notes state the non-commercial term of imagery-composite.
6. iPhone check by the owner (after task 3): the composite at z15, depth-sdb-hd at z14-16, a route across the Exuma
   bank and one inside Andros.
7. 0038 (ACCEPTED 2026-12-02): an OSM hazards source in the marine group (seamark:type=wreck
   and rock, natural=reef; ENC first where both exist; source entry, attribution, tests); then the owner maps the
   high-risk places in OSM by hand.
Optional, low priority: measure the reference_pan order change (orbview3) over the OrbView-3 scenes; a blind check
of the gate's rejected NOAA/OrbView-3 tiles; cloud-mask recall on hand-labelled blocks (weak points in 0036).

## Files to read first
CLAUDE.md (both levels); docs/decisions/0036 (all), 0033, 0034 (from "Mosaic, first look: Bahamas"), 0035;
scripts/composite_pilot.py; src/gisnav/imagery/orbview3.py (the pattern for an optional imagery layer: build,
source_entry, manifest); docs/handoff-phase5.md for the environment.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again.
