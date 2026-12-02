Model: Opus or Fable, effort high. Next work is a first look at new imagery under a licence rule, a national layer build and owner-driven release steps.

# Handoff: Bahamas depths and imagery after 2026-12-02 (day session)

## Project and goal
OFFLINE GIS NAV: offline topo and marine maps for the owner's iPhone, built by `python -m gisnav` on this Windows
laptop into region packs, shown in the web viewer. Owner request of 2026-12-01: the Bahamas pack "drastically lacks
imagery and depth detail", above all around Andros, Bimini, the Abacos, Grand Bahama and the Berry Islands; fix it
with free sources. On 2026-12-02 the owner accepted a non-commercial imagery source (0034) and asked for the same
imagery for South Florida "if the data is better".

## State (verified 2026-12-02)
- Branch `bahamas-sdb`, worktree `.claude/worktrees/bahamas-sdb`, on top of main 9b46cbc. Not merged, not pushed.
  Environment: docs/handoff-phase5.md "Where to work". Commits of this session: d056e04 (tasks 1-3), 2d43660
  (Florida mosaic look), 9e8f210 (flats), e5a809f (overlaps), and the commit that carries this file.
- Tests: full suite 421 passed, 3 skipped (2026-12-02, 36 min). This session changed scripts and documents only,
  no package code.
- Pack `packs/bahamas` 0.1.10, 1,279.3 MB, unchanged this session. Not bundled, not released.
- Decisions, all PROPOSED: 0032 (satellite depths; new sections "Error by bottom type", "Known flats", "Tile
  overlaps", atlas view of the 2018-12-27 returns), 0033 (OrbView-3), 0034 (atlas licence; new "Bathymetry check"
  and "Mosaic, first look: South Florida"), 0035 (hard-bottom layer, new).

### Results of this session (details in the decision records)
- Atlas bathymetry: median error 1.16 m against ICESat-2 (ours 0.23 m); fails the display criteria in 38 of 40
  tiles. Not used for any fill or routing. Checked by an independent agent.
- Error by bottom type: no class breaks the routing gate on the surface that ships (worst 0.32 %, gate 2 %);
  seagrass as good as sand; coral/algae and rock read deeper but are 1.1 % of the water. Checked by an independent
  agent; its point that the shipped raster had seen track 370 led to `sdb_route_guard_by_bottom.py`.
- Flats: OSM flats pass (0.05 % deeper than 1.5 m); atlas "Terrestrial Reef Flat" is no flats truth (ICESat-2 inside
  it: median 1.63 m). No mask rule. Andros west flats are mapped as flats by neither source.
- Overlaps: where a side is wrong the product takes the shoaler side; new finding of per-tile datum steps up to
  0.40 m (one S0 per tile).
- Hard-bottom pilot (17RRH): coral/algae + rock + rubble vector, every polygon, about 53 MB nationally (rough);
  seagrass would add 230-380 MB. Screenshot docs/screenshots/bs-z13-fresh-creek-benthic-pilot.png.
- Florida Planet mosaic: no layer recommended (aerials sharper; seams over the Sentinel-2-only water).

### Data on disk (shared data/, git-ignored)
- data/raw/allen-coral-atlas/package/: the regional archive plus all four e-mailed packages (Bahamas bathymetry
  7,533,158,484 bytes; Florida mosaic 5,576,173,920; Florida bathymetry 957,189,059; Bahamas mosaic + seagrass
  21,228,279,816), all in download-log.jsonl.
- data/work/allen-coral-atlas/: benthic.gpkg (8.8 GB), geomorphic.gpkg (3.0 GB), bahamas-bathy/bathymetry_0.tif,
  bahamas-mosaic/satellite_imagery_0.tif (21.9 GB, RGBA, EPSG:3857, 4.777 m = the z15 pixel, 189,909 x 173,861 px,
  no overviews) and seagrass_2023_0.tif. The Florida mosaic copy was deleted with the owner's yes (the ZIP stays);
  Florida bathymetry not unpacked. Reading the mosaic through /vsizip/ takes 6-80 s per 1024 x 768 window: unpack.
- data/work/bahamas/sdb/: bottom-type-report[-10m].json, bottom-samples[-10m].csv.gz, route-guard-*.{json,csv.gz},
  aca-compare[-10m].json, flats-check.json, overlap-sides.json, run-*.log. data/work/bahamas/benthic-pilot/: the
  pilot builds and report-17RRH.json. data/work/south-florida/planet-mosaic/look.json.
- Free disk 219 GB on 2026-12-02 11:31 after unpacking the mosaic (space was freed outside this session; the owner
  had said yes to going down to 140 GB). Guard: ask under 150 GB. The owner declined deleting the atlas
  bathymetry copy, geomorphic.gpkg, data/work/bahamas/bench and the OrbView-3 scenes (14.7 GB together); ask again
  only if space is needed. D: has 836 GB free (not used so far).

## Decisions and constraints
- Pass criteria, routing gate and truth data of 0032 unchanged; do not change them without the owner.
- Non-commercial imagery (0034): own optional file, off by default, own attribution, never blended into a free layer.
- The Andros west flats, the z11 routing overview tiles and the ATL24 surface datum remain unchecked.
- Rejected this session: atlas bathymetry as fill (too inaccurate); a bottom-type routing rule (not needed); a
  flats mask (no evidence); the Planet mosaic for South Florida.
- Harness notes: Bash heredocs with apostrophes fail (write scripts with the Write tool). A throwaway pack for
  screenshots needs its manifest `files[]` entries (size, sha256) and a `bounds` per layer (benthic_pilot.make_pack).

## Open questions for the owner (defaults in brackets)
1. Atlas account: every requested file is down; the owner may delete the saved areas "Bahamas gisnav" and
   "Florida Keys to Naples gisnav".
2. Truth filter, now with the atlas's evidence (0032): drop only track 1376 of 2018-12-27 (the artefact; affects
   17QPG and 17RPH, both inside ENC coverage, so nothing drawn changes) or leave. Not both passes: 18RTN's shoals
   look real. [Leave.]
3. Routing in tiles with no ICESat-2 samples under 3 m (17QQF, 18QUK, 18QTK, 18QTL). [Display only.]
4. Accept 0032-0035; merge `bahamas-sdb`; bundle and release. [Wait for the owner.]
5. One sea-surface datum for the region instead of one per tile (removes steps up to 0.40 m; a refit of every
   tile, about a day). [Not now.]
6. The viewer has not been looked at by a person since 0.1.10.

## Next tasks (each ends at a commit)
1. Bahamas mosaic (unpacked and verified: 21,887,061,072 bytes, reads): make the
   overview in the background (`gdal_translate -of PNG -r average -outsize 1% 1%`, reads all 21.9 GB), then
   `python scripts/planet_mosaic_look.py --region bahamas` (places in its VIEWS; add Bimini and Berry Islands spots
   if needed). Then a pilot layer
   `imagery-planet-nc` for one priority tile (17RPJ Bimini: no OrbView-3 there), z15 WebP. Acceptance: cloud, seams,
   real pixel size, side-by-sides with imagery-s2 and imagery-orbview3, km2, MB per km2, a recommendation; 0034.
2. If the owner accepts 0035: national `bottom-hard` build (a module beside sdb/layers.py, style fragment, manifest
   entry with the CC BY 4.0 attribution), first the cheap check of 0035 (hard-bottom polygons against the ENC's
   charted rocks and reefs on Cay Sal and Bimini). Acceptance: size, z13 and z15 screenshots, tests.
3. Release (after question 4): `python -m gisnav bundle --region bahamas`, `release-index` with a new tag, owner
   uploads (docs/release-packs.md), commit packs.json, push when told.
4. iPhone check of depth-sdb-hd at z14-16 and of a route across the Exuma bank and one inside Andros.

## Files to read first
CLAUDE.md (both levels); docs/decisions/0032 (Results to the end), 0034, 0035; scripts/planet_mosaic_look.py and
scripts/benthic_pilot.py docstrings; src/gisnav/sdb/grid.py and layers.py docstrings; docs/handoff-phase5.md for
the environment.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again.
