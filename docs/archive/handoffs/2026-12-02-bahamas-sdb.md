Model: Opus or Fable, effort high. Next work: an OSM hazards source in the marine group (new code, tests) and the merge/release path once the owner rules; the owner's seagrass question may reopen 0035.

# Handoff: Bahamas imagery, depths and bottom type after 2026-12-02 (late session)

## Project and goal
OFFLINE GIS NAV: offline topo and marine maps for the owner's iPhone, built by `python -m gisnav` on this Windows
laptop into region packs, shown in the web viewer. Owner request of 2026-12-01: the Bahamas pack "drastically lacks
imagery and depth detail" (Andros, Bimini, the Abacos, Grand Bahama, the Berry Islands); fix it with free sources.

## State (verified 2026-12-02)
- Branch `bahamas-sdb`, worktree `.claude/worktrees/bahamas-sdb`, on top of main 9b46cbc. Not merged, not pushed.
  Main has moved on (00a898c, c385031: shared runner, decision 0037, docs/STATE.md and docs/handoffs/ conventions in
  CLAUDE.md). On merge this file moves to the new convention (docs/handoffs/YYYY-MM-DD-<topic>.md, STATE.md).
- Environment: docs/handoff-phase5.md "Where to work" (Git Bash: `. scripts/env.sh` of the main checkout, then
  `export PYTHONPATH="$(cygpath -w "$PWD/src")"` from the worktree). Use absolute worktree paths in PowerShell
  (`git -C <worktree>`); a `Set-Location` to the main checkout moves the session out of the worktree.
- Commits of this session, in order: f84c97e (0033 accepted), 98fc369 (0034 accepted; handoff), 91568bc
  (imagery-composite module), 579d4a4 (0034: Florida mosaic archive deleted, owner request), 2bb6f02 (composite built
  nationally, pack 0.1.11), 5faad38 (0038 PROPOSED), 8d6f58b (0038 accepted), 2d5658d (0035 ENC check), a7bddd7
  (bottom-hard layer, pack 0.1.13), and the commit that carries this file.
- Tests: fast 382 passed, 3 skipped; full suite 443 passed, 3 skipped (21 min), both after a7bddd7.
- Pack `packs/bahamas` 0.1.13, 1,704.1 MB, 11 layers. Assembled with
  GISNAV_OPTIONAL_LAYERS=imagery-s2,imagery-noaa,imagery-noaa-detail,imagery-orbview3,imagery-composite.
  Not bundled, not released.
- Decisions: 0032 ACCEPTED; 0033 ACCEPTED; 0034 ACCEPTED (decision 2 amended by the owner; imagery-planet-nc
  superseded by 0036); 0035 ACCEPTED with an amendment (ENC check and national build recorded in it); 0036 ACCEPTED
  (z15 only; national build recorded in it); 0038 ACCEPTED (Google, Esri, Bing never a source or check; OSM route).
  Main has 0037 (runner); this branch's next number after merge is 0039.

### Layers built this session
- imagery-composite (src/gisnav/imagery/composite.py; tests/test_composite.py, 16): byte-identical to the pilot on
  17RRH, 17RPJ, 18RTQ. National: 396.2 MB, 102,466 z15 tiles, 119,755 km2; detail share mosaic 97.7 %, NOAA 0.55 %,
  OrbView-3 0.37 %, none 1.35 %. Optional, layer-level `licence` (CC BY-NC-SA 4.0) added to schemas/manifest.schema.json
  and docs/pack-format.md. Style between imagery-s2 and imagery-orbview3. Figures: scripts/composite_national_figures.py.
- bottom-hard (src/gisnav/bottom.py; tests/test_bottom.py, 6): atlas Coral/Algae, Rock, Rubble within about 1 km of
  the imagery-water mask, touching polygons of one class merged (removes the atlas grid cuts), simplified 3 m, z11-14.
  296,705 polygons, 28.6 MB. Style fragment bottom.json, order 300; group "Bottom type" in the Boating and Imagery
  presets (src/gisnav/config/presets.yaml).
- ENC check (scripts/benthic_enc_check.py): charted rocks and obstructions sit next to atlas hard bottom 12.2 times
  more often than chance (100 m), but 85 % have no atlas hard bottom within 100 m.

### Data on disk (shared data/, git-ignored)
- data/work/bahamas/composite/ (build-report.json, manifest-part.json, three one-tile check files),
  data/work/bahamas/bottom/ (bottom-hard.gpkg, manifest-part.json, build-report.json),
  data/work/bahamas/benthic-enc-check/report.json.
- data/work/{sierra-tahoe,greater-yellowstone,canyon-country} are directory junctions to
  D:\OFFLINE GIS NAV\data\work (owner-approved move, 2026-12-02); south-florida stays on C: (its
  imagery\gisnav-water-t_coqiua temp folder denies all access; deleting it likely needs an admin). A `shutil.rmtree`
  on a junctioned region folder fails: remove the junction, not its target.
- The Florida Planet mosaic archive was deleted (0034, State). C: had 190 GB free after the cleanup; the
  system-managed pagefile (108 GB) shrinks at the owner's next reboot. The 150 GB guard applies.

## Decisions and constraints
- 0034/0036: the mosaic only inside imagery-composite, an optional file off by default, CC BY-NC-SA 4.0 in the
  manifest and the attribution; release notes must say so. Free layers keep no NC term.
- 0035: bottom-hard is display only (routing does not read it); no disclaimers (0013).
- 0038: no Google, Esri or Bing content as a source or check for anything in a pack, nothing of theirs stored;
  validation from free sources and the owner's tracks; OSM features mapped by hand over Esri/Bing reach the pack
  through OSM (ODbL).
- Rejected this session: coverage_union for the merge (atlas polygons not exactly noded; union per touching group
  used instead).
- Harness notes: Bash heredocs with apostrophes fail (write scripts with the Write tool). PowerShell 5.1 breaks
  `git commit -m` messages that contain double quotes: write the message to a file and use `git commit -F`.

## Open questions for the owner (defaults in brackets)
1. Bottom type misses patch reefs the atlas classes as seagrass (north of North Bimini: imagery shows them, ENC
   charts rocks, the layer draws nothing). Add seagrass as a faint class, or keep hard bottom only?
   [Keep hard only until the iPhone check; seagrass is about 84 % of the four-class bytes, 0035.]
2. Merge `bahamas-sdb`, bundle and release (task 5). [Wait for the owner.]
3. Reboot when convenient (pagefile). Then `uv cache clean` (10.7 GB, owner-approved) once no uv process runs.

## Next tasks (each ends at a commit)
1. OSM hazards source (0038, decision 3; build consequence): read seamark:type=wreck and rock and natural=reef from
   the Geofabrik extract into the marine group's hazards, ENC first where both exist (dedupe by distance), own source
   entry (ODbL attribution), tests. Acceptance: fast tests; a z14 screenshot at a place with OSM seamarks; the pack
   reassembled with the same optional set.
2. Release (after question 2): merge onto main (fast-forward after rebase; move this file to docs/handoffs/ and update
   STATE.md), bundle, release-index, owner upload, commit packs.json, push only when told; release notes state the
   non-commercial term of imagery-composite.
3. iPhone check by the owner: the composite at z15, bottom-hard over it, depth-sdb-hd at z14-16, a route across the
   Exuma bank and one inside Andros.
Optional, low priority: the reference_pan order change (orbview3); a blind check of the gate's rejected NOAA and
OrbView-3 tiles; cloud-mask recall on hand-labelled blocks (weak points in 0036).

## Files to read first
CLAUDE.md (both levels, and main's version for 0037); docs/decisions/0035, 0036 ("National build"), 0038;
src/gisnav/bottom.py and src/gisnav/imagery/composite.py (the pattern for a standalone layer module with a manifest
part); src/gisnav/marine/ (hazard classes, symbols) for task 1; docs/handoff-phase5.md for the environment.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again.
