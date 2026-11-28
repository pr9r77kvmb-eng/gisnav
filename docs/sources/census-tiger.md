# Census TIGER county boundaries

Checked 2026-11-28.

- Endpoint: https://www2.census.gov/geo/tiger/TIGER2025/COUNTY/tl_2025_us_county.zip (HTTP 200); TIGER2024 also present
- Format: shapefile zip, national
- Licence: public domain
- Key/account: no
- Size: 84 MB national (HEAD only). SF needs STATEFP 12, COUNTYFP 021 Collier, 011 Broward, 086 Miami-Dade, 087 Monroe. Cartographic boundary (cb_) files are coastline-clipped and small; not checked.
- Filtering: none; filter locally
- New edition: vintage year in the URL
- Status: verified-by-request (HEAD). TIGER counties extend over water: clip with land polygons.
