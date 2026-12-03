# ESA WorldCover 2021 v200 (10 m land cover)

Checked 2026-12-03 (Phase 5, decision 0040). Not the same as `esa-worldcover-s2` (the Sentinel-2 RGB composite in
data/raw/esa-worldcover-s2).

- Endpoint: AWS open data, no account:
  https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif
  (3 x 3 degree COG tiles named by their south-west corner).
- Tiles for salish-cascades: N48W126 50,743,200 bytes and N48W123 74,010,155 bytes (HEAD Content-Length) carry all the
  Canadian land in the box (south of 49 N, north of 48.3 N); N45W126 and N45W123 (18.5 MB, 65.0 MB, S3 listing)
  are not needed.
- Classes used: 10 tree cover, defined as "any geographic area dominated by trees with a cover of 10 % or more",
  including freshwater-flooded trees except mangroves (definition read on the LRZ terrabyte mirror,
  https://docs.terrabyte.lrz.de/datasets/esaworldcover/; Table 3 of the official manual, WorldCover PUM V2.0, not
  read). The 10 % cut is the same as the 0030 woodland threshold on the TCC raster.
- Licence: CC BY 4.0. Attribution: "(c) ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data
  (2021) processed by ESA WorldCover consortium".
- Key/account: no.
- Use: salish-cascades woodland where the TCC raster has no data (Canada), decision 0040.
- Status: V (sizes); P (class definition from a mirror).
