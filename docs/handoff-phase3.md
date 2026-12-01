Model: Sonnet, effort medium, for the follow-ups below (config, style and docs). Use Opus for any rebuild of the Lake Powell depths. Phase 4 has its own brief: docs/handoff-phase4.md.

# Handoff: Phase 3, canyon-country and sierra-tahoe packs built

## Project and goal
This is OFFLINE GIS NAV, branch `phase3`, in the worktree `.claude/worktrees/phase3`. Do not push it.

The owner chose two Phase 3 packs on 2026-11-30 (docs/phase3-options.md):
- canyon-country (option 1b)
- sierra-tahoe (option 4)

The owner queued two more phases:
- Phase 4 (set 2026-12-01): USGS-topo vegetation symbols, docs/handoff-phase4.md
- Phase 5: salish-cascades (option 3)
- Phase 6: arrowhead-quetico (option 2)

Both Phase 3 packs were built overnight, unattended, using the methods already decided.

The main checkout is shared with another session:
- Its branch is `phase2-bahamas`.
- Its uncommitted files are docs/phase1-issues.md and src/gisnav/viewer/waterrouting.js. Leave them alone.
- Work only in this worktree. paths.py shares the main repo's data/ and packs/.
- Set `PYTHONPATH=<worktree>/src` before you run anything.

Read these first:
- CLAUDE.md (both levels)
- this file
- docs/decisions/0028-phase3-template-regions.md and 0029-lake-powell-depths-from-pool-level.md (both PROPOSED)
- docs/phase3-options.md

## State (verified 2026-12-01; branch phase3; code at 86ae33f)

### Commits
- **6fb401e: template regions.** Changed regions.py (`template:`, `recipe`, `is_like`, `in_set`, `setting()`) and pipeline.py (`Step.exact`, `Step.applies`). The SF, GY and Bahamas steps are gated exactly as before (tests/test_template_regions.py).
- **a49b84b: regions.yaml entries.** Added both regions plus their OSM, Geofabrik and source lists in config/land.yaml and config/inland.yaml. must_contain passes: 10/10 canyon and 8/8 sierra towns are inside the boxes.
- **169e656, fb7a7bd, 86ae33f: terrain/lakegrid.py.** Lake depth is the pool level minus the floor grid (decision 0029).
  - An independent agent checked it: 99.25 % of 2,927 wet points fall in their band or within one 6 m cell of it.
  - The 5×5 despike removed a 396 ft spike maximum. The deepest band now ends at 364 ft.
  - Results: 255.2 km² wet, 12,983 contours.
- **b82a9cf: fetch.py resume.** fetch.py now checks Content-Length and resumes with Range requests. Two Geofabrik extracts had been cut short silently.
- **05386dd: Lake Powell attribution.** The lake-bathy attribution now comes from `rules.lake_grids` (assemble.py). Also added the Phase 3 screenshot views.
- Full test suite at 86ae33f: 295 passed, 3 skipped.

### Packs
Both packs are in packs/ (built 2026-12-01 04:36). Each has 7 layers and the same layer set as GY. terrain-rgb is built in tiles/ but is not listed, as in GY.

| Pack | Version | Total | Imagery (lakes ≥ 0.5 km², NAIP 0.6 m, WebP q90, z10-18) | Other layers | Routing |
| --- | --- | ---: | --- | --- | --- |
| canyon-country | 0.1.6 | 1,392.4 MB | 746.9 MB, 125,250 tiles, 3,640 blocks | hillshade 251 MB, contours 154 MB, slope 113 MB, land 33 MB, inland-water 26 MB, lake-bathy 8.5 MB | 31.3 MB, 82,745 km, 3,078 components (85 % of km in the largest) |
| sierra-tahoe | 0.1.3 | 1,497.6 MB | 1,061.6 MB, 144,592 tiles, 3,510 blocks | hillshade 130 MB, contours 112 MB, slope 68 MB, land 41 MB, inland-water 29 MB, marine 0.95 MB | 37.6 MB, 78,477 km, 4,060 components (94 %) |

Both packs are under the 2 GB limit, so the q85 / z17 fallback ladder was not needed.

### Release bundles
Built locally, not published. The owner publishes them (0014).
- packs/_dist/canyon-country-0.1.6/: 1 tar, 1,393,295,360 bytes
- packs/_dist/sierra-tahoe-0.1.3/: 1 tar, 1,498,531,840 bytes
- The older bundles canyon-country-0.1.5 and sierra-tahoe-0.1.2 are still in packs/_dist; they carry the wrong inland
  credit line. Delete them or leave them unpublished.

### Downloads (data/work/download-log.jsonl, entries tagged with these regions)
- NAIP: canyon 46.9 GB, sierra 52.1 GB. Both are under the 60 GB per-pack limit set for this build, and above the 37-38 GB estimate.
- 3DEP: 3.6 GB and 2.3 GB.
- Everything else: under 1 GB each.
- The Geofabrik state extracts are logged without a region, so they are not in these totals.
- Free disk at 04:35: 273 GB.

### Screenshots
All in docs/screenshots/, with 0 console errors each:
- cc-z8-region
- cc-z12-zion
- cc-z13-arches
- cc-z12-grand-canyon
- cc-z12-lake-powell-boat
- cc-z15-bullfrog-imgp
- st-z8-region
- st-z13-yosemite-valley
- st-z13-mt-whitney
- st-z11-lake-tahoe-boat
- st-z15-emerald-bay-imgp

## Decisions and constraints
- **0028 (PROPOSED): template regions.**
  - A new US land region is config only: regions.yaml, the Geofabrik states and the source region lists.
  - `rules.enable_groups` adds whole groups. sierra-tahoe uses this for marine: four fixed Lake Tahoe ENC cells, with LNDARE and COALNE left out of the tiles.
- **0029 (PROPOSED): Lake Powell depths.**
  - Pool level: USBR RISE item 508 (ft NGVD29), plus 0.96 m to NAVD88.
  - Floor: the USGS 2017 multibeam, 2 m grid.
  - Processing: 6 m grid, 5×5 median, gaussian with σ = 1 px. Contour pieces under 60 m are dropped.
  - To refresh for a new pool level, delete data/work/canyon-country/.done/terrain.lake_bathy.json and terrain.manifest.json, then run `--layers terrain` (about 15 min).
- **Defaults taken because the owner was asleep (recorded in 0028):** NAIP reads ≤ 60 GB per pack, pack ≤ 2 GB, then the q85 / z17 / no-imagery ladder.
- **Tried and rejected:**
  - Depths below full pool: about 160 ft too deep at the 2026 level.
  - A 3×3 despike: left a 384 ft maximum.
  - Per-point VERTCON offsets: the 0.14 m spread does not move any contour.

## Open issues (found, not fixed)
1. **Tahoe no-discharge zone.** The RESARE (40 CFR 140) zone hatches the whole lake and draws magenta lines along the ENC cell edges. This is chart-correct, but a cross-cell dissolve of RESARE would remove the seams.
2. **Inland attribution: fixed 2026-12-01.** It is now built per region from the inland.yaml sources that list the
   region (inland/style.py `attribution`, applied in assemble). Canyon and sierra read "USGS NHD, USGS NWIS, USFS,
   (c) OpenStreetMap contributors." SF and GY pick up their own lines (SF keeps USACE, which only classifies the water)
   at their next assemble; their packs were not reassembled here.
3. **Lake Powell imagery outline.** The imagery fills the full-pool NHD outline, so at today's low pool (about 3,541 ft) it shows the dry lake bed around Bullfrog. That is arguably useful. The marina basin north-east of Bullfrog is outside the NHD polygon and has no imagery.
4. **Sevier Lake.** The dry playa (119 km²) is counted as a lake and imaged: about 15 % of the canyon imagery area. Possible fix: drop NHD lakes with ftype playa or intermittent.
5. **USFS boating access.** USFS recopps boating returned 0 features in canyon-country. This is plausible (BLM and NPS manage the boat ramps) but unverified.
6. **State agency access points.** None for UT, AZ, CA or NV (0028 Consequences).
7. **Lake Powell depth limits.** Depths are as of the 2017 survey. The inflow arms read deeper than they now are, because of sediment.

## Questions for the owner
- Rule on 0028 and 0029.
- Test both packs on the iPhone, with imagery on Lake Powell and Emerald Bay.
- Publish the packs/_dist bundles if you want them on GitHub Releases.
- Merge `phase3` into the main line when you are happy with it.

## Next tasks (queue; each ends at a commit)
1. Done: inland attribution by region (issue 2).
2. **Playa filter (issue 4).** Measure first how many km² it removes in canyon-country, and whether it changes GY's lake list (GY must be unchanged). Acceptance: rebuild the imagery only if it saves more than 50 MB.
3. **Tahoe RESARE dissolve (issue 1).** Acceptance: st-z11-lake-tahoe-boat shows no seam lines, and the SF and Bahamas marine tiles are unchanged.
4. **Phase 5, salish-cascades** (after Phase 4, docs/handoff-phase4.md). Start from docs/phase3-options.md, row 3.
   - First: a coastal mask for a US region (0023's osm-coastline is the starting point) and a cut of Canadian waters.
   - Write a PROPOSED decision before building.

When this session nears its context target, follow the session-handoff rule in CLAUDE.md again: write the next handoff in docs/handoff-<phase>.md.
