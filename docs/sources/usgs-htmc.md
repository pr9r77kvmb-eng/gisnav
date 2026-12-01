# USGS Historical Topographic Map Collection (HTMC) and US Topo

Checked 2026-12-01. Reference only: not shipped in any pack.

- Endpoint: TNM Access API, https://tnmaccess.nationalmap.gov/api/v1/products?datasets=Historical%20Topographic%20Maps&bbox=...
  (and datasets=US%20Topo%20Current). Each item lists `urls.GeoTIFF` and `urls.GeoPDF` on prd-tnm.s3.amazonaws.com.
  The GeoTIFF path has no scale folder (…/HistoricalTopo/GeoTIFF/WY/WY_Moran_340536_1996_24000_geo.tif); the
  guessed …/GeoTIFF/WY/24000/… returned 404.
- Format: scanned quads, GeoTIFF (collar included) about 10-15 MB per 1:24,000 quad; US Topo current is GeoPDF only
  in the API answer (Moran 2021: 43.8 MB).
- Licence: US public domain (USGS).
- Key/account: no.
- Downloaded: Moran, WY 1996 1:24,000 (10.2 MB) and The Windows Section, UT 1996 1:24,000, into data/raw/usgs-htmc/,
  for side-by-side screenshots (decision 0030).
- Status: verified-by-download.
