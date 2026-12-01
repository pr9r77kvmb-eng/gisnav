Model: Opus, effort high. Phase 5 is a first land + marine mountain pack: a new coastal mask for a US region, Canadian ground and waters, and the vegetation layer outside its CONUS sources.

# Handoff: Phase 5, salish-cascades (and Phase 4 leftovers)

## Project and goal
OFFLINE GIS NAV: offline topo and marine maps for the owner's iPhone. A Python pipeline on this Windows laptop
(`python -m gisnav build --region <id> --layers <groups>`) builds region packs (PMTiles plus a MapLibre style),
shown in the web viewer (src/gisnav/viewer, the only supported app, decision 0025).

Phase 5 goal: a new pack, salish-cascades: Puget Sound, the San Juans, Olympic, North Cascades and Rainier
(docs/phase3-options.md, row 3; box -124.8, 46.7, -120.6, 49.0). It is the first land + marine mountain pack.
Follow CLAUDE.md (both levels):
- research and options before building;
- a pilot before pass criteria;
- PROPOSED decisions only;
- commit at checkpoints, never push.

## Where to work
- Repository C:\Users\Pierre\Desktop\Claude\OFFLINE GIS NAV. Branch `phase4` (worktree .claude/worktrees/phase4,
  head 24c3359 or later) holds Phase 3 and Phase 4. Create `phase5` from `phase4`:
  `git worktree add .claude/worktrees/phase5 -b phase5 phase4`.
- Never work in the main checkout. Another session owns it: branch `phase2-bahamas`, water routing.
- Environment (Git Bash):
  - `. "/c/Users/Pierre/Desktop/Claude/OFFLINE GIS NAV/scripts/env.sh"`
  - `export PYTHONPATH="$(cygpath -w "<worktree>/src")"`. Quote the path: it has spaces, and an unquoted cygpath
    silently falls back to the main checkout's code.
  - cd into the worktree.
- data/ and packs/ are shared with the main checkout.
- Git identity before the first commit: `git config user.name "PETRAGARRIGA"` and
  `git config user.email "362543284+pr9r77kvmb-eng@users.noreply.github.com"`. Commits end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Tests: `python -m pytest -q -m "not slow"` (about 80 s) before each code commit; the full `python -m pytest -q`
  (about 11 min) before ending. Two known failures: test_packs for bahamas and south-florida. Their manifests are
  built by the water-routing branch (format 0.2.1/0.2.2 with a `routing` key that this branch's schema does not
  know). Record them and move on.

## Phase 4 state (verified 2026-12-01)
Decision 0030 (PROPOSED). New pipeline group and pack layer `vegetation`. Sources:

| Class | Source and rule |
| --- | --- |
| Woodland | USFS NLCD Tree Canopy Cover 2025, canopy >= 10 % |
| Closed woodland | same, canopy >= 50 % |
| Dense brush | LANDFIRE 2025 EVC, shrub cover >= 40 % |
| Marsh, wooded marsh, mangrove (submerged flag) | NWI |

Style fragment `vegetation.json` uses the USGS sheet patterns (src/gisnav/style/icons/veg-*.svg, day and night),
plus OSM orchard and vineyard patterns. Schema: docs/vegetation-schema.md. Sources: docs/sources/usfs-tcc.md,
landfire-evc.md, fws-nwi.md, mrlc-nlcd.md (tested, unused) and usgs-htmc.md (reference quads).
Symbol gaps against the sheet: docs/usgs-symbol-gaps.md.

Packs:

| Pack | Version | Total | Vegetation layer | Quad check |
| --- | --- | --- | --- | --- |
| greater-yellowstone | 0.1.13 | 1,031.1 MB | 33.1 MB | Moran 1996: precision 0.74, recall 0.82 |
| canyon-country | 0.1.9 | 1,408.9 MB | 16.6 MB | Jacob Lake 1988: 0.99 / 0.79; The Windows Section: 0 % woodland |
| sierra-tahoe | 0.1.5 | 1,524.8 MB | 27.2 MB | El Portal 2004: 0.94 / 0.88 |
| south-florida | not assembled | — | 21.0 MB, built | — |

- Bundles for the first three are in packs/_dist.
- Moran's 0.74 precision is a near miss on the 0.75 bar, noted in 0030.
- Largest tile under 300 KB, against a 500 KB GDAL cap.
- The docs/screenshots/veg-* images were taken before the tiling fix. They are still representative: the fix
  restores small patches at z13 only.

Pass criteria and results are in 0030. The independent verifier found a GDAL tiling loss (clockwise rings and the
default tile buffer); it is fixed and re-measured, as recorded in 0030. Quad numbers above were measured on the
built polygons and are unchanged by the tiling fix.

The method, and what was rejected:
- Masks are traced as Gaussian blur (sigma 30 m) plus gdal_contour at 0.5, in 1,024 px windows, 8 in parallel.
- The 1-acre sieve runs on the raster first.
- Inland water is cut out of every class except submerged marsh.
- Window pieces are not merged across seams (a region-wide union took over 20 minutes).
- NLCD shrub class 52 was rejected: it covered 94 % of a Moab box.
- Shrub cover at 30 % was rejected: it dotted the Moran sage flats.
- TCC at 20 % failed the Jacob Lake quad, so the threshold went to 10 %.
- The red-team review and its changes are recorded in 0030.

## Open items from Phase 4 (do these first, they are small)
1. **south-florida is not assembled with vegetation.**
   - The SF pack in packs/ is manifest format 0.2.2 from the water-routing branch; this branch writes 0.2.0
     without `routing`.
   - The SF vegetation tiles and manifest part are parked in data/work/south-florida/vegetation/pending-phase4/,
     and the vegetation.tiles done marker was removed.
   - After `phase4` and the water-routing branch are merged, run
     `python -m gisnav build --region south-florida --layers vegetation` with GISNAV_OPTIONAL_LAYERS set to SF's own
     optional list (read its manifest first). That re-runs vegetation.tiles and assembles. Then delete the
     pending-phase4 folder, take screenshots veg-sf-*, and bundle.
   - Acceptance: test_built_vegetation_layer[south-florida] passes.
   - Not before the owner merges.
2. Owner questions, all reversible, with defaults applied:
   - (a) Canopy threshold 10 % (quad look) or 20 % (US Topo). Default 10 %.
   - (b) Two woodland density tones, or one quad green. Default two.
   - (c) The woodland green #cfe8ae amends the 0015 tint #dcedcc. Default: keep.
   - (d) Dense-brush dots (shrub cover >= 40 %). Default: on.
   - (e) Delete data/raw/mrlc-nlcd (2.8 GB, unused). Ask; deleting data needs the owner.
3. The SF marine "Overscale" hatch draws over the whole land view at z13+ (veg-sf-* screenshots) and muddles the
   marsh and mangrove patterns. Pre-existing; owner's call whether it should stay off land.
4. packs/_dist holds superseded bundles: canyon-country 0.1.5, 0.1.6, 0.1.8; sierra-tahoe 0.1.2, 0.1.3, 0.1.4;
   greater-yellowstone 0.1.12. These predate the tiling fix. Current: greater-yellowstone 0.1.13, canyon-country
   0.1.9, sierra-tahoe 0.1.5. Delete or ignore the old ones.
5. The land layer uses the same GDAL MVT writer with its default buffer and unoriented polygons, so OSM land cover
   may lose parts the same way. Check with a coverage test like the one in 0030; if it does, apply the same fix
   (orient the polygons, BUFFER 0 for fills).
   The owner publishes.

## Phase 5 notes that come from Phase 4
- **Vegetation sources are CONUS only.** TCC, LANDFIRE CONUS and NWI stop at the border. The salish-cascades box
  reaches 49.0 N, so British Columbia's Gulf Islands and the Fraser lowland edge lie inside it.
  - The vegetation fragment's `overrides` hides OSM forest and scrub across the whole pack, so the Canadian part
    would draw no forest at all.
  - Before building, add a fallback: either OSM forest/scrub polygons (or a Canadian canopy source) outside TCC
    coverage, written into the vegetation layer, or a coverage-limited override.
  - Write it into the Phase 5 decision.
- Add `salish-cascades: [WA]` under `nwi_states` in src/gisnav/config/vegetation.yaml. The WA geodatabase is not
  downloaded yet; check its size first.
- A mangrove class will not occur. Estuarine woody (E2SS) in Puget Sound would currently map to "mangrove". Add a
  latitude or region rule, or map E2FO/E2SS to wooded marsh outside Florida.
- The vegetation group runs after `inland`: it cuts the inland water areas.

## Phase 5 tasks (queue; each ends at a commit)
1. Read docs/phase3-options.md row 3, docs/handoff-phase3.md (coastal mask notes) and decisions 0023, 0026, 0028
   and 0030.
2. Coastal mask for a US region (0023's osm-coastline mask is the starting point) and a cut of Canadian waters.
   PROPOSED decision before building.
3. Region definition in regions.yaml (template greater-yellowstone plus `enable_groups: [marine]`), NOAA ENC cells
   for Puget Sound / Haro / Rosario at 1:45k, tides as in SF.
4. Vegetation outside CONUS (above), then the pilot, pass criteria and build. Compare against at least one HTMC line
   quad in the Olympics (rainforest) and one in the North Cascades, with scripts/quad_check.py (criterion 1 of 0030).
   Side-by-side crops: scripts/quad_view.py.
5. Pack under 2 GB, must_contain, screenshots, full tests, an independent verifier, bundle.

## Phase 3 follow-ups still open (docs/handoff-phase3.md)
- Sevier playa in the lake imagery.
- Lake Tahoe RESARE cell-edge seams.
- State agency access points for UT/AZ/CA/NV.
- Owner rulings on 0028 and 0029.
- iPhone test of the packs.

## Files to read first
CLAUDE.md (both levels), this file, docs/decisions/0030 and 0028, docs/phase3-options.md, docs/handoff-phase3.md,
src/gisnav/regions.py and regions/regions.yaml, src/gisnav/vegetation/, src/gisnav/coastmask.py.

When this session nears its context target (400k, ceiling 500k), follow the session-handoff rule in CLAUDE.md again:
finish at a natural break, commit, and write the next handoff in docs/.
