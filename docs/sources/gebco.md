# GEBCO 2026 Grid (15 arc-second) and TID grid

Checked 2026-11-30 (data/work/bahamas/research/depth-sources.md; docs/masks.md).

- Endpoint: GEBCO / Seabed 2030 grid hosted by BODC and CEDA, no login; Bahamas subset by HTTP byte ranges on the
  uncompressed netCDF, stored as data/raw/gebco/gebco_2026_bahamas_elev.tif and _tid.tif.
- Format: elevation in metres (MSL), 15 arc-second cells; TID grid gives the source type per cell (98.8 % of the
  sampled Bahamas shallow cells are TID 16, satellite-derived depths).
- Licence: public domain; attribution requested: "GEBCO Compilation Group (2026) GEBCO 2026 Grid".
- Key/account: no.
- Use: the Bahamas 18 m imagery depth cap (`shallow` mask layer, decision 0021); cited as a mask source by
  imagery-s2 and imagery-noaa.
- Deep contours (source id `gebco-2026`, decision 0057, gisnav.deepcontours): 50 to 5,000 m off the banks, z4-10. TID 10-17
  (sounded) drawn as contours; the rest (78 % of the cells deeper than 50 m: 40 predicted from gravity, 44 and others) dashed,
  under "Include inferred features". sha256: elev.tif e4c318cf387acd2b73f208dc077530e61662b1cc5cb819bdf02f1a641bdf3ce5,
  tid.tif 644497c7820bd6679eef66531ef03d6bf4b9dcb24b185e1c15f128faad7102bc.
- Status: V.
