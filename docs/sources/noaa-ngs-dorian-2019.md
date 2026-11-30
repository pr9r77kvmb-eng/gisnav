# NOAA NGS Emergency Response Imagery, Hurricane Dorian 2019 (Bahamas)

Checked 2026-11-30 (key list, pilot and held-out reads; data/work/bahamas/research/imagery-sources.md).

- Endpoint: NODD bucket https://noaa-eri-pds.s3.amazonaws.com/2019_Hurricane_Dorian/<flight>_RGB/<flight>C<dddmmss>w<ddmmss>n.tif;
  key list cached in data/raw/noaa-ngs-storms/eri-dorian-bahamas-keys.json (531 COGs, 35.4 GB, six flights).
- Format: COG, RGB, about 25 cm, JPEG, EPSG:4326, 1.5' tiles named by their upper-left corner. Black is no data.
- Dates: flown 2019-09-17 to 2019-09-20, 2-3 weeks after the Cat 5 landfall (debris and damaged docks show).
- Coverage: flight strips over the Abaco and Grand Bahama shores only; the 1.5' tile boxes are flown only in part
  (share of P1-P3 water with pixels: 0.691 in the Hope Town pilot box, 0.501 in 10 random held-out blocks).
- Licence: US Government work, public domain (17 U.S.C. 105); NOAA Open Data Dissemination terms. Credit (decision
  0022): "Imagery: NOAA National Geodetic Survey, Hurricane Dorian Emergency Response Imagery (2019)".
- Key/account: no.
- Use: Bahamas layer imagery-noaa, z15-17 in P1-P3, z18-19 in P1-P2 (decisions 0021, 0024).
- Status: V.
