# verify-bahamas-0117: independent check of the built Bahamas 0.1.17 pack

Checked on 2026-12-04 against `packs/bahamas` (manifest 0.1.17, created 2026-12-04T05:50Z, generator a61b5b6). The
bundle in `packs/_dist` was not read. Scripts and raw results are in this folder: `check*.py` and `check*.json`. Run
them from the worktree root after `. scripts/env.sh` with PYTHONPATH set to src.

**Release recommendation for the owner: release 0.1.17.** All five checks pass. No published figure changed, East
Andros stays inside the reef at 3 and 4 ft, the viewer works at phone size with no console errors, and the pack is
1.51 GB. Three wording nits and one observation about the north Bimini coral heads are listed below. None of them
blocks the release.

| # | Check | Result |
|---|---|---|
| 1 | Hard rule: no published figure changed | **PASS** |
| 2 | East Andros inside the reef at 3 and 4 ft | **PASS** |
| 3 | Bench routes on the built raster | **PASS** (1 route shorter by more than 20 %, as intended; 4 cases cross flagged water) |
| 4 | Viewer on the built pack, phone size | **PASS** |
| 5 | Manifest, attribution, sizes | **PASS** |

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
