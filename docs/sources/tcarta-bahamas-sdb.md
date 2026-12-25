# TCarta satellite-derived depths, Bahamas (tcarta-100m)

Checked 2026-12-25 by opening it (docs/research/2026-12-25-bahamas-tcarta.md). Found through the public ArcGIS item pages
(`https://www.arcgis.com/sharing/rest/content/items/<id>?f=json`).

| Item | What | Used |
|---|---|---|
| ccf82dc40d684d7f86ed1822073d21f4 | layer package, 100 m, whole Bahamas, 26,935,047 bytes, sha256 7aa8a270...e88d56d | input of the depth model (0059) |
| 99cb77f2b3214cf5b2527e6f8dc6aa67 | tile package, Little Bahama Bank 10 m, 294,289,619 bytes, sha256 3f6c0d24...d4a475. Coloured pictures; the colours are a clean ramp and read back to depth within about 0.1 m of the 100 m set | check only |
| 809134d0273149d5a65bd4f68229beaa | vector tiles: contours every 1 m, spot depths, from their 10 m set of 2019-2020 | 153 tiles read as a test, adds nothing to the 100 m set |
| f8674756211c4d519f3284a6efec1ff7 | the 10 m set as coloured picture tiles | a few tiles looked at |

- Format: GeoTIFF float32 in the package, 0.00097 degree, metres positive down, 0 to 29 m.
- Method: Sentinel-2 of 2017-2021 fitted to ICESat-2. **Not independent of our own depths** (same laser mission, same satellite).
- Datum: the item pages of the 10 m set say lowest astronomical tide; the 100 m file is labelled EGM96 geoid. Against the laser it
  reads as lowest tide would (0.7 m shallower than mean level; lowest tide is 0.25 m under low water at 18 stations).
- Coverage: 97 % of our water mask, among it 6,300 km2 where we draw nothing. Straight steps along its own tile edges.
- Terms: "All rights in and to the Product not expressly granted to You are reserved by TCarta"; "Not for navigation purposes". No
  licence to republish. Owner, 2026-12-25: use it to check and improve our own layer, no TCarta layer of its own (0059).
- Bulk export of the two tile services is off (`exportTilesAllowed` false); single tiles are served to anyone.
- Key/account: no
- Status: V. Nothing of it is in the repo.
