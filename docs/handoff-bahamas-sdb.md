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
- Pack `packs/bahamas` 0.1.10, 1,279.3 MB, unchanged. Not bundled, not released.
- Decisions: 0032 ACCEPTED (owner rulings in it), 0033 PROPOSED, 0034 PROPOSED (decision 2 amended by the owner;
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
1. Free disk on C: is 107 GB, under the 150 GB guard, and the drop since the morning is not this project's. Look at
   what filled it, or allow work to go on below 150 GB? The national composite writes under 1 GB and downloads
   nothing. [Ask before any download; go on with local builds.]
2. Atlas account cleanup: owner said "No need".
3. Merge `bahamas-sdb`, bundle and release: after the composite and bottom-hard layers. [Wait for the owner.]

## Next tasks (each ends at a commit)
1. Decision walkthrough with the owner, one decision at a time (owner's request): 0033 (OrbView-3 layer) next, then
   0034 (the rest of it). Explain each in plain words, give a recommendation, record the owner's ruling in the record
   ("ACCEPTED (owner, date)" with an "Owner ruling" section, as in 0032 and 0036) and in INDEX.md.
2. Module src/gisnav/imagery/composite.py beside orbview3.py: port compose/block_job/build from
   scripts/composite_pilot.py (z15 only; registration, gates, cloud mask unchanged); manifest entry with `optional`,
   the licence and attribution; a style fragment above imagery-s2 and below imagery-noaa and imagery-orbview3; tests
   (detail ratio, gate null case, registration sign on a synthetic shift, grow equals a disc maximum filter).
   Acceptance: fast tests; one tile rebuilt by the module equals the pilot's z15 tiles (or differs only by documented
   changes).
3. National build of imagery-composite into packs/bahamas. Acceptance: size within 0036's 260-650 MB range (about
   445); z15 screenshots in the viewer at Bimini, Marsh Harbour, Fresh Creek and one place in the Exumas and the
   Berry Islands (not piloted); look for seams, cloud and tile-edge source switches; full suite.
4. 0035: ENC check of hard-bottom polygons on Cay Sal and Bimini, then the national `bottom-hard` layer styled to read
   over the composite. Acceptance: size, z13 and z15 screenshots over the composite, tests.
5. Release (after question 3): bundle, release-index, owner upload, commit packs.json, push only when told; release
   notes state the non-commercial term of imagery-composite.
6. iPhone check by the owner (after task 3): the composite at z15, depth-sdb-hd at z14-16, a route across the Exuma
   bank and one inside Andros.
Optional, low priority: measure the reference_pan order change (orbview3) over the OrbView-3 scenes; a blind check
of the gate's rejected NOAA/OrbView-3 tiles; cloud-mask recall on hand-labelled blocks (weak points in 0036).

## Files to read first
CLAUDE.md (both levels); docs/decisions/0036 (all), 0033, 0034 (from "Mosaic, first look: Bahamas"), 0035;
scripts/composite_pilot.py; src/gisnav/imagery/orbview3.py (the pattern for an optional imagery layer: build,
source_entry, manifest); docs/handoff-phase5.md for the environment.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again.
