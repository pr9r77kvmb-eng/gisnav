# NASA ICESat-2 ATL24 (coastal and nearshore bathymetry photons)

Checked 2026-12-01 by direct requests (decision 0032; src/gisnav/sdb/atl24.py).

- Endpoint: NASA / NSIDC OpenAltimetry API, `https://openaltimetry.earthdatacloud.nasa.gov/data/api`, no login
  (the NSIDC archive itself needs an Earthdata account; this API does not). OpenAPI description at
  `/data/openapi/v3/api-docs`.
  - `icesat2/getTracks?minx&miny&maxx&maxy`: reference ground tracks crossing a box.
  - `v2/icesat2/collections/atl24/tracks/<track>/dates`: dates with data.
  - `icesat2/atl24?date&trackId&minx&miny&maxx&maxy&outputFormat=zip`: photons as CSV in a zip, box at most 5 x 5 deg.
- Format: one row per photon: `lon_ph, lat_ph, ortho_h` (refraction-corrected height, EGM2008), `surface_h` (sea
  surface), `class_ph` (40 bathymetry, 41 sea surface), `confidence`, `sigma_tvu`, `delta_time`, `beam`, `file_name`.
- Licence: NASA open data (ATL24 is listed CC BY 4.0 on the AWS registry); cite doi:10.5067/ATLAS/ATL24.003.
- Key/account: no.
- Size: a pass over a 0.5 degree cell is 5-40 MB zipped (most of it sea-surface photons). 4 Exuma cells with 3 passes
  per track: 0.88 GB. The pipeline takes 2 passes with data per track and cell and keeps only 20 m bins of the
  bathymetry photons (data/raw/icesat2-atl24/bins/), at most 3 requests at a time.
- Measured: two passes over the same 100 m cell differ by 0.07 m (median sd, Cay Sal, 1,591 cells); depths 0.5 to
  about 20 m.
- Use: calibration and validation of the Bahamas satellite-derived depths only. No ATL24 data ships in a pack.
- Status: V.
