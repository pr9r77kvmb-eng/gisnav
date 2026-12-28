# INPE CBERS-4A, WPM camera (2 m black and white, 8 m colour)

Used since 2026-12-27 for `imagery-cbers` in the Bahamas pack (decision 0068; src/gisnav/imagery/cbers.py). Search: docs/research/2026-12-27-imagery-trial-C.md.

- Where: INPE's open catalogue, STAC https://data.inpe.br/bdc/stac/v1, collection `CB4A-WPM-L2-DN-1`. No account, no key.
- Licence: CC BY 4.0. Credit in the pack: `ATTRIBUTION` in cbers.py (INPE, CC BY 4.0, changed; Copernicus Sentinel).
- Format: one GeoTIFF per band, Int16 counts, level 2 (map-projected, no ground control). One strip per image row, so any set of
  rows reads by HTTP byte range (scripts/oneoff/imagery_cbers_2026_12_27/fetch.py). BAND0 is the 2 m picture, BAND4 the 8 m infrared.
- Speed: at most 3 connections, more gives error 429; together about 0.75 MB/s. A whole BAND0 scene is about 2 GB.
- Place as filed: 50 to 75 m off in the three scenes of March 2025 at Acklins. The scenes of 19 November 2020 (path 255) are filed 121 to 123 km
  off (about 120 km too far east, 18 to 22 km too far south). cbers.py places every scene on Sentinel-2; error left on points the fit did not see: docs/research/2026-12-27-imagery-cbers-build.md.
- Status: V.
