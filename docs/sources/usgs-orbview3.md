# USGS OrbView-3 archive (GeoEye, 2003-2007)

Checked 2026-12-02 in the owner's signed-in Chrome (decision 0033; src/gisnav/imagery/orbview3.py).

- Where: USGS EarthExplorer, https://earthexplorer.usgs.gov, data set "Commercial Satellites > OrbView-3"
  (id `5e83d64784347cf1`). Needs a free USGS account (the owner's); no API token was made.
- Find scenes: Additional Criteria > Entity ID takes `%` as a wildcard (`3V051010P0000929251A52000%` lists a strip).
  Browse pictures are public: `https://ims.cr.usgs.gov/browse/orbview/L1B/<yyyy>/<mm>/<dd>/<entity>_1G.jpg`.
- Download: `https://earthexplorer.usgs.gov/download/options/orbview3/<entity>/` lists Level 1B (raw counts + RPCs),
  Level 1GST, a JPEG and a "GIS ready bundle". The Download button opens a pop-up that Chrome blocks when a script
  clicks it; the request is made all the same. It is then staged by the archive (1 to 12 minutes on 2026-12-02) and
  shows on https://dds.cr.usgs.gov/queue/pending as Staging, then Available; the file comes from the page's own
  `dds.cr.usgs.gov/download/<request>` link. No licence dialog appears for this data set.
- Format: `<entity>.ZIP` with a GeoTIFF (UInt16, 11-bit counts; pan 1 band at 1 m, multispectral 4 bands blue green
  red NIR at 4 m), `_rpc.txt` (GDAL reads it), `.pvl` metadata, footprint shapefiles. Entity id: `3V` + yymmdd +
  `P` (pan) or `M` (multispectral) + strip and row numbers.
- Licence: public domain; credit "OrbView-3 imagery courtesy of USGS / GeoEye".
- Size: pan scene 175-200 MB zipped, multispectral 55-75 MB. Downloaded 2026-12-02: 12 scenes, 1.58 GB
  (data/raw/usgs-orbview3/; each file is in data/work/download-log.jsonl).
- Measured: RPC position against the Sentinel-2 composite, before any correction: 3 to 24 m (12 scenes); the Andros
  pan strip drifts from 7 m at its south end to 24 m at its north end. After one shift per scene: under 1 m left,
  window spread 0.4-2.4 m.
- Coverage of the Bahamas box: 197 scenes in 68 strips, most under cloud (0032 Context). No scene over Bimini or the
  Berry Islands.
- Status: V.
