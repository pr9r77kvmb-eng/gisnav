# USCG Light List (uscg-light-list)

Checked 2026-11-28 (navcen) and 2026-12-03 (NOAA mirror, downloaded).

- Endpoint: https://www.navcen.uscg.gov/light-lists (PDF and XML per volume) returned HTTP 403 to scripted requests,
  robots.txt included (2026-12-03), so nothing is taken from navcen. Mirror used:
  https://coast.noaa.gov/arcgis/rest/services/Hosted/AtoNs/FeatureServer/0 (MarineCadastre "Aids to Navigation";
  lastEditDate 2025-12-02)
- Saved: data/raw/uscg-light-list/<region>-atons.geojson: south-florida 2745, salish-cascades 1286, bahamas box 2391
  (only 3 east of 79.4 W: Elbow Cay, Great Isaac and Gun Cay lights; the rest are Florida).
- Fields: lightlistnumber, aidname, latitude/longitude (DMS text), characteristics, aidheight, aidrange, structure,
  remark. No lateral category field: side comes from the name (odd/even number) or structure text ("Green can").
- Licence: US Government, public domain
- Attribution: "Aids to navigation: U.S. Coast Guard Light List, via NOAA MarineCadastre.gov"
- Use: fresher than the ENC aids and carries the Light List number; the ENC BOYLAT/BCNLAT (with CATLAM) stay the
  primary source for gates. No Bahamas coverage.
- Status: verified-by-request (mirror).
