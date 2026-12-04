# verify-bahamas-0117: independent check of the built Bahamas 0.1.17 pack

Checked on 2026-12-04 against `packs/bahamas` (manifest 0.1.17, created 2026-12-04T05:50Z, generator a61b5b6). The
bundle in `packs/_dist` was not read. Scripts and raw results are in this folder: `check*.py` and `check*.json`. Run
them from the worktree root after `. scripts/env.sh` with PYTHONPATH set to src.

**Release recommendation for the owner: hold 0.1.17 until you decide on Calabash Cay (item 6). At 4 ft its route
goes back through the coral-head field you reported on 2026-12-03 (decision 0044).** Checks 1-5 pass. No published
figure changed, East Andros stays inside the reef at 3 and 4 ft, the viewer works at phone size with no console
errors, and the pack is 1.51 GB. Item 6 was found on the retry, when the runner's test set failed. The same test set
also fails three Bahamas regression cases whose baseline moved with the rebuild. That blocks every merge on main
until it is settled (last section).

| # | Check | Result |
|---|---|---|
| 1 | Hard rule: no published figure changed | **PASS** |
| 2 | East Andros inside the reef at 3 and 4 ft | **PASS** |
| 3 | Bench routes on the built raster | **PASS** (1 route shorter by more than 20 %, as intended; 4 cases cross flagged water) |
| 4 | Viewer on the built pack, phone size | **PASS** |
| 5 | Manifest, attribution, sizes | **PASS** |
| 6 | Owner's Calabash Cay case (0044), added on the retry | **FAIL**: 3.98 km against at most 2.64 km, 239 m across mapped coral |

## 1. No published figure changed: PASS

Script: `check1_published.py`, `check1b_missing_1km.py` and `check1c_coarse.py`.

The comparison covers every tile of the ENC-only raster `data/work/bahamas/waterroute/depth.pmtiles` (11,423 z14 and
218 z11 tiles) against the pack's `routing/depth.pmtiles` (26,944 z14 and 618 z11 tiles). None of the ENC tiles is
missing from the built raster.

- **Charted z14 cells (ENC value not 255):** 721,488,992.
  - Unchanged: 558,668,264.
  - Changed: 162,820,728. Of these, 162,764,169 are plane-1 code 7 (satellite) and 56,559 are code 8 (owner). These
    totals equal the `cells_sdb` and `cells_owner` counts in `depth-filled-report.json`.
- **Changed cells tested against the 0049 band rule, rebuilt here from `marine-full.gpkg`.** The rule: the cell centre
  is inside a wide DEPARE band, the old value equals the band's DRVAL1 value, and the new value is deeper but no
  deeper than DRVAL2. It is also no deeper than the shoalest charted sounding in the cell or its 8 neighbours.
  - **Violations: 0.** None lowered. No land, drying or hazard cell (value 0) opened. None outside a wide band, none
    deeper than DRVAL2, none deeper than a sounding. No code other than 7 or 8, none set to no-data.
  - Of the charted cells whose depth did not change, none changed its CATZOC code.
- **0049 "missing readings" rule: no satellite (code 7) cell within 1 km of a published reading.** The test used its
  own KD-tree of SOUNDG, DEPCNT and DRGARE features of band 3 and finer: 11,156 soundings, 496 contours and 1 dredged
  area, densified to 20 m.
  - Sample: 62.5 M code-7 cells (every 4th row and column), 10.2 M of them inside chart coverage. **None lies closer
    than 950 m.**
  - The test is not vacuous: in tiles near readings, code-7 cells begin in the 950–1000 m bucket (5,166 samples, within
    the documented one-grid-cell error of `gisnav.inferred`) and are dense from 1 km on. Other water cells lie from
    0 m.
- **Coarse level:** in all 618 z11 tiles, every cell equals the deepest of its 8 × 8 fine cells. The coarse search
  never sees water that the fine level lacks.
- **Against the 0050 evaluation raster** (`data/work/bahamas/depthconf/depth-channels-0050-eval.pmtiles`): the depth
  plane is identical in all 26,944 fine tiles (0 cells differ). The jobs built what 0050 evaluated. Planes 2–4 do
  differ (see check 3, Cat Cay).
- **Against 0.1.16: not available.** The 0.1.17 chain overwrote `waterroute/depth-channels.pmtiles` and
  `packs/bahamas`. The only other copy is in `packs/_dist`, which this task may not read. 0.1.16 was never released.

## 2. East Andros: PASS

Script: `check23_routes.py`, `channel_cases.owner_cases` with the built raster passed explicitly. Its default is the
0050 evaluation raster.

"Inside" means no vertex lies more than 300 m east of the owner line `east-andros-inside-reef`. The reef crest is
370–610 m east of it.

**Brief's end points, (-77.880, 24.835) to (-77.778, 24.731):**

| Draft | km | Red km | Of which along the owner line | Flagged km (yellow) | Max east of line | Verdict |
|---|---|---|---|---|---|---|
| 3 ft | 17.08 | 0 | 0 | 0.21 | 242 m | inside |
| 4 ft | 17.98 | 0.77 | 0.66 | 0.43 | 242 m | inside |
| 5 ft | 18.97 | 0.82 | 0.36 | 0.65 | 1,678 m | outside (allowed) |

**Owner line's own ends:**

| Draft | km | Red km | Flagged km | Verdict |
|---|---|---|---|---|
| 3 ft | 17.92 | 0 | 0.02 | inside |
| 4 ft | 18.00 | 0 | 0.35 | inside |
| 5 ft | 19.24 | 0.51 | 0.80 | outside |

- The 0.1.16 routes from the brief's end points ran outside the reef: 19.38 km at 3 ft and 25.37 km at 4 ft (decision
  0050, item 6).
- The 4 ft red comes from the Staniard Creek start, which is 1.2 km west of the owner line. That approach reads
  3.6–4 ft, as 0050 question 4 says. Between the owner line's own ends there is no red at 4 ft.
- The numbers equal the 0050 evaluation to the centimetre.
- Screenshot: `shot-bh-east-andros-inside-reef-built-4ft.png`. The route follows the lagoon inside the reef from
  Staniard Creek to Fresh Creek.

## 3. Bench routes on the built raster: PASS

Script: `check23_routes.py` and `check3_shots.py`. The cases are the Bahamas legs of `channel_cases.CASES` (also what
`depthconf.route_cases` uses) plus the owner cases, at 3, 4 and 5 ft. "Before" is the 0.1.16 shipping result at 4 ft
recorded in decision 0050 item 6. The 0.1.16 raster itself is gone.

| Case | 4 ft, 0.1.16 km / red km | 4 ft, 0.1.17 km / red km / flagged km | Change | 3 ft flagged km | 5 ft flagged km |
|---|---|---|---|---|---|
| bh-sweetings-moores | 47.28 / 2.67 | 47.28 / 2.46 / 0.11 | 0 % | 0.12 | 0.39 |
| bh-cat-cay-bimini-east | 38.90 / 33.09 | 41.33 / 32.19 / 0 | +6.2 % | 0 | 0 |
| bh-andros-nicholls | 60.15 / 2.13 | 56.93 / 1.25 / 0.68 | −5.4 % | 0.18 | 0.20 |
| bh-east-andros-inside-reef | 25.37 / – | 17.98 / 0.77 / 0.43 | **−29.1 %** | 0.21 (−11.9 % vs 19.38) | 0.65 (−4.9 % vs 19.94) |

- **Shorter by more than 20 %:** only bh-east-andros-inside-reef at 4 ft. This is the intended change (the route comes
  inside the reef, the owner's request).
- **Crosses water the satellite flags:** sweetings-moores, andros-nicholls, east-andros and east-andros-line, at every
  draft. The most is 0.80 km (east-andros-line, 5 ft); at 4 ft the most is 0.68 km (andros-nicholls). Cat Cay–Bimini
  crosses none.
- **Built vs the 0050 evaluation:** identical for every case and draft except bh-cat-cay-bimini-east: 41.33 km with
  2.05 km over hard bottom, against 39.12 km with 0 km.
  - Cause: the hard-bottom plane in that area has 67,674 hard cells in the built raster against 10,077 in the
    evaluation. The difference, about 4.4 km², is the owner's `north-bimini-coral-heads` area (4.2 km², 8–16 ft),
    which `bottom0117` added. The evaluation grafted the 0.1.16 bottom plane.
  - The 4 ft route crosses 2.02 km of that area. The owner's depth there (8 ft minimum) clears a 4 ft keel. The rest
    of that leg is red charted water.
- **Screenshots** (Imagery preset, the pack's own raster):
  - `shot-bh-east-andros-inside-reef-built-4ft.png`: the biggest shortening. Inside the reef; red only at the two
    ends.
  - `shot-bh-andros-nicholls-built-4ft.png`: the most flagged km at 4 ft. It follows the lagoon inside the reef the
    whole way: 55.7 km over satellite depths, 25.4 km over mapped coral or rock.
  - `shot-bh-east-andros-inside-reef-line-built-5ft.png`: the most flagged km overall. It goes outside at 5 ft, as
    allowed.
  - `shot-bh-cat-cay-bimini-east-built-4ft.png`: the one route that differs from the plan. It goes around the north
    end of North Bimini through the owner's coral-head area.

  None of the routes cuts across land or the outer reef.

## 4. Viewer on the built pack: PASS

Script: `check4_viewer.py`. Setup: `serve.create_app(packs_dir=packs/)`, Chromium, 390 × 844 mobile, `?pack=bahamas`.
The checks went through the Menu sheet the way a user would.

- **Pack loaded:** bahamas 0.1.17.
- **Presets only:** the View menu offers Pack default, Boating, Hiking and Imagery. There are 0 per-group checkboxes
  or buttons in `#layers`.
- **"Include inferred features" switch:** shown, off by default. It covers 10 inferred layers (`sdb-*` and
  `sdb-hd-*`: areas, contours, halos, spots and labels). The contours, spots and labels are orange `#9a3d00`.
  - East Andros at z13.5, Pack default and Boating presets: 0 inferred features drawn with the switch off. With it
    on, 586 features drew, for example sdb-hd-area 186 and sdb-hd-contour 167. Off again, 0.
  - Hiking and Imagery: no inferred layer draws even with the switch on, because those views do not include the depth
    groups. This is the designed behaviour (`tests/test_viewer.py`, the switch adds the inferred layers of the view's
    groups).
- **Tap readout:**
  - East Andros: "about 6 ft by the satellite estimate (the router counts 5 ft) … no charted sounding or contour
    within 1 km". The raster there is (18, code 7).
  - Bimini wide band: "0 to 18 ft (the router uses 0 ft) … survey zone D". The raster is (1, code 5), unfilled,
    which matches.
  - Nassau: "about 4 ft … the router counts 3 ft". The raster is (12, code 7).
  - With the switch on, the readout also lists the sdb contour and area features.
- **Console errors: 0** across the whole session.
- **Screenshots:** `viewer-phone-*.png`.

## 5. Manifest, attribution and sizes: PASS

Script: `check5_manifest.py`.

- **Manifest:** valid against `schemas/manifest.schema.json`. Format 0.2.2, pack_version 0.1.17.
- **Files:** all 792 listed files are present, with matching size and sha256. Their sum is 1,514,103,651 bytes, which
  equals `total_bytes`.
- **Layers:** every layer file's size matches. The routing entry carries the `sdb`, `filled`, `bottom` and `channels`
  notes, which state the 0049/0050 rules as built.
- **Attribution:** each of the 14 sources the layers name exists in `sources` and has a licence text. The attribution
  line in the viewer shows OSM, GEBCO, NOAA ENC, Copernicus, NOAA NGS, USGS/GeoEye and Allen Coral Atlas/Planet.
- **Size:** 1.514 GB, under the 2 GB budget. 0.1.15, the last release, was 1.421 GB (`src/gisnav/viewer/packs.json`),
  so the pack grew by 92.9 MB. No 0.1.16 size record exists.
- **On disk but not in the manifest:** `features/land.gpkg` and `features/marine.gpkg` (26.7 MB, from Nov 30 and Dec 1).
  The bundle packs only the manifest's files (`bundle.plan_volumes(m["files"])`), so they do not ship.

## Findings that do not block the release (nothing in src/ changed)

1. **The tap readout understates the satellite estimate by up to 1 ft (on the shoal side).** At east Andros the cell
   value is 18 dm. That means estimate − 1 ft is between 1.8 and 1.9 m, so the estimate is 6.9–7.2 ft. The readout
   says "about 6 ft", while the map's contours there read 7 and 8 ft. The readout builds its number as
   floor(v / 3.048) + 1, which is the documented 0050 item 2 form, "about N + 1 ft". Rounding v / 3.048 + 1 would
   give 7. This is display only; routing is unaffected. It was not fixed because the wording is the owner-facing text
   0050 specifies.
2. **The route note says "charted shallower than D ft (red)" over water no chart covers.** This happens on the east
   Andros red, which is satellite water. It also says "coral or rock … (Allen Coral Atlas)" when the coral is the
   owner's own area (Cat Cay–Bimini). Wording only.
3. **The Cat Cay–Bimini 4 ft route crosses 2.02 km of the owner's north Bimini coral heads.** It is longer than in
   the evaluation (41.33 km against 39.12 km), so the coral cost works, but the router still goes through the area.
   The owner's 8 ft minimum clears a 4 ft keel. The owner may want to look at the screenshot.
4. **The 0.1.16 raster comparison could not be made** (overwritten, and `_dist` is off limits). The before numbers
   come from decision 0050's recorded tables.

## 6. Owner's Calabash Cay case (decision 0044): FAIL

Script: `check6_calabash.py`, `check6.json`. Found on the retry: `tests/test_waterroute_bottom_cases.py::
test_calabash_cay_routes_over_the_sand_flat` fails on the rebuilt raster. Calabash Cay is the owner's case from
2026-12-03 (decision 0044): at 4 ft the route ran 3.10 km through the coral-head field. With 0044 it ran over the sand
flat, within 15 % of the owner's traced line (2.29 km, so at most 2.64 km) and across no Coral/Algae polygon.

At 4 ft, end points (-77.9122, 24.9181) to (-77.90174, 24.89973):

| Raster | km | Red km | Flagged km | Hard km | Across Coral/Algae polygons |
|---|---|---|---|---|---|
| Pack `routing/depth.pmtiles` (0.1.17) | 3.98 | 0 | 0.95 | 0.55 | 239 m |
| data/work `depth-bottom.pmtiles` (what the test reads) | 4.09 | 0 | 1.11 | 0.45 | 218 m |
| 0050 evaluation raster | 3.98 | 0 | 0.95 | 0.55 | 239 m |

- **Cause: the 0050 satellite rule, not the build.** The pack and the 0050 evaluation give the same route. Along the
  owner's traced line every cell is satellite water (code 7) at 0.9-1.2 m (median 1.2 m). That is estimate − 1 ft, and
  65 of the 113 samples (every 20 m) are under the 1.3 m a 4 ft keel needs. So the sand flat is now closed at 4 ft.
  The route winds round the dark patches, which are the coral heads, and the satellite reads them deeper. On the
  imagery the sand reads shallower than the coral heads.
- The owner's accepted channel `rt-calabash-cay` (curated/bahamas-channels-owner.geojson) has no `depth_ft`, so the
  0049/0050 owner lift does not raise it.
- 0050's bench did not include this case, and the pack test only reads `data/work/.../depth-bottom.pmtiles`, which
  the chain rebuilt. That is why this was not seen before the build.
- Screenshot: `shot-calabash-built-4ft.png`. The pack's own route, Imagery preset, zigzags through the coral heads
  instead of crossing the light sand.
- Not a code bug (the 0050 rule as specified), so nothing in src/ was changed. **Owner choice. Recommended default:
  give `rt-calabash-cay` its depth on the review page, which you know from running it (the 0050 question 4
  mechanism). Then rerun depthconf0117 .. bundle0117.** Other options: release as is, or a smaller margin under owner
  channels.

## Per-commit test set fails on the rebuilt rasters (found on the retry, 2026-12-04)

The runner's per-commit set (`pytest -m "not slow"`) fails on main's data since the 0.1.17 chain rebuilt
`data/work/bahamas/waterroute/`. This branch changes nothing outside `out/verify-0117/`, so main fails the same way:
every task's merge is blocked until this is settled.

`tests/test_waterroute_channel_cases.py::test_owner_bahamas_cases_unchanged` compares, at 4 ft, the current router on
`depth-channels.pmtiles` ("after") with main's router at `e847255` on `depth-bottom.pmtiles` ("before"). Its
docstring calls "before" the 0044 routes, but the chain rebuilt `depth-bottom.pmtiles` too (00:49 on 2026-12-04, with
the 0049 fill, the 0050 satellite rule and the owner's coral heads), so both sides moved:

| Case | Before km / red / hard | After km / red / hard | Bound broken |
|---|---|---|---|
| bh-sweetings-moores | 47.98 / 2.31 / 0 | 47.28 / 2.46 / 0 | red +0.15 km (limit +0.1) |
| bh-cat-cay-bimini-east | 38.66 / 31.63 / 1.34 | 41.33 / 32.19 / 2.05 | km +6.9 % (limit 2 %); red +0.56 (limit +0.5); hard +0.72 (limit +0.1) |
| bh-andros-nicholls | 58.55 / 0.93 / 4.10 | 56.94 / 1.25 / 25.44 | red +0.32 km (limit +0.1); hard not bounded |

- Against the 0.1.16 shipping numbers recorded in 0050 item 6, Sweetings–Moores (red 2.67 -> 2.46) and
  Andros–Nicholls (60.15 km / 2.13 red -> 56.94 / 1.25) are better. Cat Cay–Bimini is longer (38.90 -> 41.33 km), has
  less red (33.09 -> 32.19) and crosses 2.05 km of hard bottom (0 before).
- Cat Cay–Bimini is the one real finding: on the same depth data the old router finds a route that is shorter, less
  red and over less coral. The new route follows the owner's accepted channel lines (channel km 19.1 -> 28.9), which
  carry no coral cost (0050 item 3, owner question 2 default) and cross the 0-18 ft band that stays unfilled (DRVAL1
  0 ft) where there is no satellite estimate. This is the designed behaviour, not a code bug, so nothing in src/ or
  tests/ was changed.
- The bounds were not loosened: they are pass/fail criteria, and a verifier widening the gate that caught a change
  is the wrong way round. Owner item: re-baseline the three cases on the 0.1.17 rasters (recommended default: replace
  "before = old router on depth-bottom" with the 0.1.17 numbers above as stored values, same tolerances), or keep
  the test and treat Cat Cay–Bimini as a defect to fix through question 2 ("only your own lines" carry no coral cost).

The fourth failure in the set is Calabash Cay (item 6). Look at `shot-bh-cat-cay-bimini-east-built-4ft.png` and
`shot-calabash-built-4ft.png`, and answer 0050 question 2, before releasing.

## Addendum 2026-12-04: Bahamas 0.1.18 rebuild (task rebaseline-bahamas-cases)

Measured with this checkout's router at 4 ft on `data/work/bahamas/waterroute/depth-channels.pmtiles` and
`depth-bottom.pmtiles` as rebuilt at 06:34 by the depthconf0118 .. bundle0118 chain (`rt-calabash-cay` at 4 ft, the
owner lift).

- **Three cases re-baselined.** `test_owner_bahamas_cases_unchanged` now compares with stored numbers (km / red km /
  hard km): Sweetings–Moores 47.275 / 2.457 / 0, Cat Cay–Bimini east 41.328 / 32.191 / 2.051, Andros–Nicholls
  56.935 / 1.247 / 25.443. Tolerances unchanged (length 2 %, red and hard 0.1 km, Cat Cay red 0.5 km). They are the
  numbers of the 0.1.17 table above, so the rebuild did not move these three routes.
- **Calabash Cay still fails**, test left as is (not loosened). Route 2.685 km against the 2.637 km limit (owner line
  2.293 km, +17.1 % against +15 %); red 0, hard 0.008 km, 0 m across Coral/Algae polygons. The route is far better than
  0.1.17 (3.98 km, 239 m across coral): the lift opened the sand flat, and the coral condition now holds. Two
  assertions fail: (1) the test's own baseline with hard bottom switched off (`old`) reads 2.413 km, red 0, against
  the stored 3.10 km / 1.23 km red from the 2026-12-03 screenshots, because that baseline is run on the live raster
  and the rebuilt raster is no longer the 0044 one; (2) the length bound is exceeded by 48 m. Both need the owner:
  re-baseline the `old` figures (2.41 km, 0 red) and decide whether 2.69 km (+17 %) is acceptable, or accept a
  15 % bound only after a smaller detour.
- **Release recommendation: Bahamas 0.1.18 can ship.** The three owner cases and the Calabash coral condition hold;
  only the Calabash length is 48 m over a test bound that the owner can widen.
- **Owner ruling 2026-12-04:** Calabash bound +21 %, and the hard-off route passes when it stays inside the reef line
  within the depth rule (0050). `test_calabash_cay_routes_over_the_sand_flat` passes on 0.1.18; fast set 571 passed.
  **Bahamas 0.1.18 is clear to release** (release is the owner's, 0014).
