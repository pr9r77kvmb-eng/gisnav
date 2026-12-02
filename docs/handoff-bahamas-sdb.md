Model: Opus or Fable, effort high. Depths a boat is routed on, licence terms on new imagery, and a first look at data nobody has opened yet.

# Handoff: Bahamas depths and imagery after the night of 2026-12-02

## Project and goal
OFFLINE GIS NAV: offline topo and marine maps for the owner's iPhone, built by `python -m gisnav` on this Windows
laptop into region packs, shown in the web viewer. Owner request of 2026-12-01: the Bahamas pack "drastically lacks
imagery and depth detail", above all around Andros, Bimini, the Abacos, Grand Bahama and the Berry Islands; fix it
with free sources. On 2026-12-02 the owner also accepted a non-commercial imagery source (0034) and asked for the
same imagery for South Florida "if the data is better".

## State (verified 2026-12-02)
- Branch `bahamas-sdb`, worktree `.claude/worktrees/bahamas-sdb`, on top of main 9b46cbc. Not merged, not pushed.
  Environment: docs/handoff-phase5.md "Where to work". Commits of this session: cc1ab34 (P2), 6e091ca (P1 code),
  b835ee5 (P3), and the P1 results commit that carries this file (`git log`).
- Tests: tests/test_sdb.py 24, tests/test_orbview3.py 11; full suite 421 passed, 3 skipped (2026-12-02, 37 min on a
  busy machine; run before a comment-only edit of layers.py).
- Pack `packs/bahamas` 0.1.10, 1,279.3 MB, 9 layers (1,075.2 MB without the optional OrbView-3 layer). Not bundled,
  not released. packs/_dist still holds 0.1.8 / data-2026.12.
- Decisions, all PROPOSED, the owner sets the status: 0032 (satellite depths, now with the 10 m run), 0033
  (OrbView-3 layer), 0034 (Allen Coral Atlas data; the owner said in chat on 2026-12-02 "Yes we accept the non
  commercial license for these layers and amend 0022").

### What was done
- P2, truth filter: the rule fixed beforehand touches 7.5-9.6 % of the ICESat-2 bins (limit 5 %) and none of the
  suspect returns of tracks 1376 and 1368 (2018-12-27). Not applied; verdicts unchanged (0032 "Truth filter").
- P1, 10 m depths: 0032 "10 m run". Same verdict at 10 m as at 20 m in all 15 priority tiles; ten drawn at 10 m
  (`tiles/depth-sdb-hd.pmtiles`, z10-14, a contour every foot to 12 ft from z14); Bimini (17RPJ, 17RPH), Little
  Bahama Bank north (17RQL, 17RPL) and 18RTR still have no depths. Routing raster checked by an independent agent
  against 0.1.9: nothing deeper, nothing opened (docs/reports/2026-12-02-routing-raster-10m-check.md).
- P3, OrbView-3: 0033. One optional layer `imagery-orbview3` (z15-17, 204 MB, 506 km2) from six 1 m pan scenes
  (Andros east side, Freeport). Six 4 m colour scenes are on disk, registered, not drawn.
- P4, Allen Coral Atlas (owner signed in during the session): 0034.

### Data on disk (shared data/, git-ignored)
- `data/work/bahamas/sdb/`: refl10/ (15 tiles), depth10/ (10 tiles), models-10m.joblib, fit-report-10m.json,
  heldout-10m.csv.gz, check-report.json (20 m as before, 10 m under "hd"), check-report-20m-2026-12-01.json,
  layers-report.json, routing-depth-0.1.9.pmtiles (the raster before this session), run-*10*.log.
- `data/raw/usgs-orbview3/`: 12 ZIPs, 1,576,566,059 bytes. `data/work/bahamas/orbview3/`: scenes.json (shifts,
  cloud), build-report.json, unpacked scenes.
- `data/raw/allen-coral-atlas/package/Northern-Caribbean--Florida---Bahamas-20230310014129.zip` (2,563,099,587
  bytes; benthic.gpkg 8.8 GB and geomorphic.gpkg 3.0 GB inside, not unpacked; licence PDFs in package/docs/).
- Every download is in data/work/download-log.jsonl. Free disk: 216 GB on 2026-12-02 09:24 (guard: ask under 150 GB).

## Decisions and constraints
- Pass criteria, routing gate and truth data of 0032 are unchanged; do not change them without the owner.
- 10 m rasters take the NATIONAL pooled model (20 m run) as their shoal guard, never the 15-tile pool (it reads dark
  deep water as 2.9 m). grid.py docstring.
- Routing raster = the shoalest routing depth of every raster of either resolution. Cost measured: 352 km2 less
  passable water at 1.5 m draft, 1,038 km2 at 3.0 m (0032). Routing from the 10 m rasters alone would undo that; it
  is an owner question, not done.
- Non-commercial imagery (0034): own optional file, off by default, own attribution, never blended into a free
  layer (so no pan-sharpening with it in a shared file).
- Tried and rejected this session: the flat-run truth filter; the 15-tile pool as shoal guard; drawing the OrbView-3
  colour scenes (haze, cloud shadow; two cloud masks tried); a cloud test against the Sentinel-2 picture for the pan
  scenes (flags mangrove: the pan sees near infrared; now tested against Sentinel-2 B02+B03+B04+B08).
- Harness notes: Bash heredocs with apostrophes fail; write patch scripts with the Write tool. USGS downloads: the
  site's pop-up is blocked when clicked by script; request, wait for "Available" on dds.cr.usgs.gov/queue/pending,
  then open the request's own /download/ link (docs/sources/usgs-orbview3.md). Chrome saves to
  C:\Users\Pierre\Downloads.

## Open issues and questions for the owner (defaults in brackets)
1. Allen Coral Atlas e-mails: four packages were requested on 2026-12-02 (0034 "State"): Bahamas bathymetry;
   Bahamas 2020 mosaic + seagrass; Florida 2020 mosaic; Florida bathymetry. Links come to the owner's e-mail; sizes
   unknown. The owner pastes the links or says they arrived. State each size before downloading; over 20 GB needs
   the owner's yes (budget guard). Do not delete the saved areas "Bahamas gisnav" and "Florida Keys to Naples
   gisnav" in the owner's account before the files are down.
2. A truth-filter rule for the 2018-12-27 returns: drop both passes by name (2.4 % of bins) or leave. [Leave.]
3. Routing in tiles with no ICESat-2 samples under 3 m (17QQF, 18QUK, 18QTK, 18QTL). [Display only.]
4. Accept 0032, 0033, 0034; merge `bahamas-sdb`; bundle and release. [Wait for the owner.]
5. The viewer was not looked at by a person: the z15 screenshots were made, one was viewed (Fresh Creek: contours
   and spots draw; imagery covers the band fills in the Boating preset, as before).
6. Unverified: ATL24 `surface_h` datum (EGM2008 assumed); the z11 routing overview tiles were not in the
   independent check; the OrbView-3 layer has not been seen on the phone.

## Next tasks (each ends at a commit)
1. When the Allen Coral Atlas bathymetry arrives: compare it with the 0032 rasters and with ICESat-2 at the held-out
   samples (heldout.csv.gz, heldout-10m.csv.gz). Acceptance: its median error and bias at 1-10 m per tile beside
   ours; a recommendation on a display-only fill for 17RPJ, 17RPH, 17RQL, 17RPL, 18RTN, 18RVN; no routing from it
   unless it passes the same gate.
2. Error by bottom type (was 0032 next task 1): unpack benthic.gpkg (11.8 GB with geomorphic; check free disk
   first), stratify the held-out errors by class. Acceptance: table per class with n, signed p90, sample share
   against water share.
3. Bottom-type layer from the benthic map (CC BY 4.0): options and a pilot first (classes, minimum polygon, zooms,
   size), then a PROPOSED decision. Acceptance: a z13 screenshot off Andros and the layer size.
4. When the mosaics arrive: look first (cloud, seams, real pixel size, coverage of Florida Bay and Naples), then a
   pilot layer `imagery-planet-nc` for one priority tile, side by side with imagery-s2 and with South Florida's
   NAIP. Acceptance: the side-by-sides, km2, size per km2, and a recommendation per region; 0034 point 3.
5. Known-flats check and tile-overlap disagreements (0032 next tasks 2 and 3, unchanged).
6. Release (after question 4): `python -m gisnav bundle --region bahamas`, `release-index` with a new tag, owner
   uploads (docs/release-packs.md), commit packs.json, push when told.
7. iPhone check of depth-sdb-hd at z14-16 and of a route across the Exuma bank and one inside Andros.

## Files to read first
CLAUDE.md (both levels); docs/decisions/0032 (Results, "Truth filter", "10 m run"), 0033, 0034;
docs/reports/2026-12-02-routing-raster-10m-check.md; src/gisnav/sdb/grid.py and layers.py docstrings;
src/gisnav/imagery/orbview3.py docstring; docs/sources/usgs-orbview3.md; docs/handoff-phase5.md for the environment.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again.
