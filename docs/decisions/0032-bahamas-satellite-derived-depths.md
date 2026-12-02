# 0032 Bahamas: satellite-derived depths from Sentinel-2, calibrated with ICESat-2 (amends 0021, 0027)
Status: PROPOSED
Date: 2026-12-01

## Context
Owner, 2026-12-01: the Bahamas pack "drastically lacks imagery and depth detail"; the fix must be free and fit to
ship in the GitHub release packs. State before: charted depths only on Cay Sal Bank and Bimini (NOAA ENC, 0026);
elsewhere one GEBCO 2026 tint at 18 m (450 m cells); imagery is Sentinel-2 at 10 m, plus NOAA Dorian aerials on Abaco
and Grand Bahama. 0021 had left "own SDB" out of Phase 2 for want of free soundings; 0027's ruling asked whether
satellite imagery can show the deeper water of the Great Bahama Bank for routing.

Research of 2026-12-01 (two source searches, then direct tests):
- Depth, ready-made: nothing finer than GEBCO is free, redistributable and downloadable without an account. Allen
  Coral Atlas 10 m bathymetry is CC BY 4.0 but needs an account and an e-mailed package (owner not signed up; checked
  in the browser). TCarta and EOMAP 10 m grids are commercial. IHO crowdsourced bathymetry: 1 track.
- Depth, calibration: **NASA ICESat-2 ATL24 laser bathymetry downloads without an account** through NASA's
  OpenAltimetry API (docs/sources/icesat2-atl24.md). The earlier research had it behind an Earthdata login.
- Imagery sharper than Sentinel-2, free to redistribute: none with usable coverage.
  - CBERS-4 PAN5M (5 m, CC BY-SA 3.0, no account): the only Bahamas swath (2020-11-10, Berry Islands to Andros) is
    under cloud and cirrus (thumbnails viewed). Rejected.
  - USGS OrbView-3 (1 m pan / 4 m colour, public domain, 2003-2007): 197 scenes in 68 strips inside the box
    (EarthExplorer guest search), 8 km wide. Previews viewed for 110 scenes: most are cloud; usable are about a dozen
    (Andros east coast 1 m pan strip of 2005-10-10, parts of the northern Exumas, Cat Island, Fresh Creek). Download
    needs a free USGS account. Not a fix for the pack; optional owner item below.
  - Planet disaster data (CC BY-NC, no Bahamas), Wyvern, Satellogic, SPOT World Heritage: no Bahamas scenes found.

## Decision
1. Build our own depth layer for all imagery water (the `shallow` mask, GEBCO at most 18 m):
   - Input: Sentinel-2 L2A reflectance median at 20 m (bands B02, B03, B04, B08; the averaged overview level of the
     same scenes and blocks as the imagery composite; `gisnav.sdb.refl`).
   - Truth: ICESat-2 ATL24 bathymetry photons, confidence at least 0.6, as 20 m along-track medians; two passes per
     track and half-degree cell (`gisnav.sdb.atl24`). Used for calibration and checking only; none of it ships.
   - Model: gradient-boosted trees on ln(B-N), ln(G-N), ln(R-N), depth falling with green and red, one model per
     Sentinel-2 tile where the tile has at least 3 tracks and 3,000 samples, a pooled model elsewhere
     (`gisnav.sdb.model`). Pixels bright in the near infrared with low NDWI are "not water" (depth 0).
   - Datum: depth below mean sea surface from ICESat-2, moved to MLLW with the mean tide level of the pack's NOAA
     tide stations (about 0.4 m). Depths of 15 m or more read 15 m.
2. Pass criteria, fixed after two pilots and before the national run. Per tile, on ICESat-2 tracks left out of the
   calibration (leave-one-track-out; leave-one-tile-out for the pooled model), samples 1-10 m deep:
   - pass: median absolute error at most 0.50 m, 90th percentile at most 1.50 m, bias within 0.30 m, and at most 2 %
     of the water truly under 3 m predicted deeper than 5 m;
   - near miss (0.60 m, 1.80 m, 0.40 m, same 2 %): ships, marked lower confidence;
   - fail or no ICESat-2 data: the tile gets no depth layer and no routing depths.
3. Pack (format unchanged, additive):
   - `tiles/depth-sdb.pmtiles` (vector, z10-13): depth bands (the chart's 0-3-6-12-30 ft colours), contours at
     3, 6, 9, 12, 18, 24, 30 ft and spot depths in feet, group "Satellite depths", in the Boating preset. Teal
     ink and italic figures keep an estimated depth apart from a charted one. Inside ENC coverage of approach scale
     or finer (Cay Sal, Bimini) the contours and spots are left out; the chart's own stand alone there.
   - `routing/depth.pmtiles`: cells without ENC coverage (255) take the satellite depth, whole feet rounded down,
     at most 45 ft; their CATZOC plane is 4 (pass) or 5 (near miss), so routes over them draw amber like any survey
     zone C, D or U. Cells with ENC coverage keep the chart value.
   - Manifest: layer entry with the validation summary; sources Sentinel-2 and ICESat-2 ATL24.
4. Imagery: no change to sources. Nothing free and redistributable beats Sentinel-2 outside Abaco and Grand Bahama.

## Results
(filled in from data/work/bahamas/sdb/fit-report.json, check-report.json and layers-report.json after the run)

## Alternatives considered
- Keep GEBCO only, contoured: no new data, but 450 m cells; against ICESat-2 it reads 0.7-0.8 m too shallow with a
  median error of 0.8-0.9 m (Cay Sal, Exumas). Rejected.
- Allen Coral Atlas bathymetry (10 m, CC BY 4.0): ready-made, but needs the owner's account and an e-mailed
  download, 2018-2019 imagery, published error 1.2-1.9 m RMSE. Worth a comparison if the owner signs up.
- Calibrate on GEBCO or on ENC soundings instead of ICESat-2: tried first. GEBCO passes its own shallow bias on; the
  Cay Sal soundings are a 1950s survey on another datum (SDB reads 0.9 m deeper, scatter 0.45 m). Rejected.
- Simple band-ratio (Stumpf) or linear (Lyzenga) models: Cay Sal held-out tracks, median error 0.58 m and 0.45 m;
  Exumas 0.47 m (linear) against 0.26 m for the boosted trees. Not chosen.
- 10 m instead of 20 m: four bands at 10 m are about 40 GB of reads (over the 20 GB guard) for pixels twice as noisy.
- SDB over ENC cells too (shoalest of the two): the chart stays the authority where it exists. Owner question.

## Consequences
- Depths everywhere the pack has water imagery, and depth-limited routing across the banks (0027 ruling).
- Downloads: about 10 GB of Sentinel-2 block reads and about 7 GB of ICESat-2 photons (reduced to bins on disk).
- The layer adds its size to the pack (see Results). Rebuilds need no network once the rasters exist
  (`sdb.layers` step); `python -m gisnav.sdb refl|atl24|fit|grid|check` rebuild them.

## Weak points; what would change this
- ICESat-2 has no returns in turbid or very dark water, so those conditions are in neither the calibration nor the
  check. Dark bottoms (seagrass, rock) can read deeper than they are; 20 m pixels miss coral heads and narrow cuts.
- The imagery is a 2024-2026 median: sand bores move.
- MLLW comes from mean tide level at 18 tide stations, not from a tidal model; expect about 0.1-0.2 m of datum error.
- No hazards, aids or wrecks come with this layer; outside the two ENC areas the pack still has none.
- A tile whose check fails ships nothing: a visible gap. If owner checks on the water show errors beyond the
  figures in Results, drop the routing fill first and keep the display layer.
- Optional owner sign-ups: USGS EarthExplorer (OrbView-3 strips, about a dozen clear scenes); Allen Coral Atlas
  (bathymetry for a cross-check).
