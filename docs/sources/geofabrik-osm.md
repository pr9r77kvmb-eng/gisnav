# OpenStreetMap extracts (Geofabrik)

Checked 2026-11-28.

- Endpoint: https://download.geofabrik.de/north-america/us/{florida,wyoming,idaho,montana}-latest.osm.pbf (307 redirect then 200)
- Format: PBF
- Licence: ODbL 1.0, attribution (c) OpenStreetMap contributors
- Key/account: no
- Size: Florida 662 MB, Wyoming 96 MB, Idaho 131 MB, Montana 102 MB (Content-Length, modified 2026-11-28 01:08-01:33Z). GY needs WY+ID+MT = 329 MB, then clip.
- Filtering: none server-side; clip locally. Overpass for small queries.
- New edition: Last-Modified (daily); .state.txt next to the file
- Status: verified-by-request (HEAD). Overpass counts (nwr in bbox): tourism=camp_site GY 514, SF 94; leisure=slipway GY 55, SF 273.
