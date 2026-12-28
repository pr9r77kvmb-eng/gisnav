# NCEI CUDEM 1/9 arc-second topobathy

Checked 2026-11-28.

- Endpoint: https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/NCEI_ninth_Topobathy_2014_8483/FL/ (index.html, tile index, VRTs in parent folder)
- Format: GeoTIFF, tiled 512, float32, 0.25 degree tiles ncei19_n<N>_w<W>_<year>v<n>.tif; COG overviews not checked
- Licence: NOAA/NCEI, public domain (Amante et al. 2023 PDF in the folder)
- Key/account: no
- Coverage: 40 tiles intersect the SF box (tile-name arithmetic, estimated); tile years 2016, 2017, 2022. Southernmost row is n24.75 (24.5-24.75 N): Key West is covered, water south of 24.5 N and the Dry Tortugas are not.
- Size: SF about 11.2 GB for the 40 tiles (S3 object sizes, 330-375 MB each)
- Filtering: per-tile download by name; windowed read possible (tiled)
- New edition: year/version suffix (2022v2); S3 LastModified
- Status: verified-by-request

Datum NAVD88. Overlaps USGS 1 m FL Keys topobathy (see usgs-3dep).

Source map (2026-12-28): `ninth_spatial_meta.zip` in the same folder names the source of every area. In Florida Bay and along the Everglades much of
the water comes from land laser, which measures the water surface. Use CUDEM as a depth only where the map names a topobathy laser or sonar.
