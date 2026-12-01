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
- Status: V.
