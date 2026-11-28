# QField as a fallback viewer for packs

Reader: the owner, if the GisNav app is unavailable (e.g. expired after 7 days). QField (free, iOS App Store) is a
QGIS-based field app. **Not for navigation.** Checked 2026-11-28.

## What QField opens directly

| Pack file | Opens in QField? | Evidence |
| --- | --- | --- |
| `features/<group>.gpkg` (GeoPackage vector) | **Yes**, natively, with all attributes | QField supported formats page lists GeoPackage |
| `tiles/<layer>.pmtiles`, vector | **Not as a vector tile layer**; QGIS 4.4 core has vector-tile providers for MBTiles, VTPK, XYZ and ArcGIS only (source tree `src/core/vectortile/`, tag final-4_4_0). GDAL's PMTiles driver is vector-only (`ogrinfo --formats`, GDAL 3.13.3), so QField could open it as plain vector layers per zoom, slowly and unstyled (untested in QField) | docs.qfield.org/reference/data-format lists MBTiles and VTPK, not PMTiles |
| `tiles/<layer>.pmtiles`, raster (hillshade, slope, imagery) | **No**: GDAL has no raster PMTiles driver (`gdalinfo` on a raster PMTiles file here: "not recognized as being in a supported file format") | test on 2026-11-28, GDAL 3.13.3 |
| `styles/*.json` (MapLibre) | Not used by QField directly; QGIS desktop can import a MapLibre style onto a vector tile layer (QgsMapBoxGlStyleConverter), partial support | QGIS source |

QField's own advice for offline basemaps is Cloud-Optimised GeoTIFF; MBTiles is also listed for raster and vector.

## Conversion needed

Convert each PMTiles archive to MBTiles on the laptop (no recompression, tiles are copied as they are):

```powershell
. .\scripts\env.ps1
python -c "from pmtiles.convert import pmtiles_to_mbtiles; pmtiles_to_mbtiles(r'packs\south-florida\tiles\hillshade.pmtiles', r'data\work\qfield\hillshade.mbtiles')"
```

Tested here on a small raster PMTiles file (5 PNG tiles): the MBTiles result opened with GDAL's MBTiles driver
(EPSG:3857, 512x510 px at z1). Vector archives convert the same way and should open as MBTiles vector tile layers in QGIS (untested).
`pmtiles-convert` (same Python package, on PATH after env.ps1) does the same from the command line.

Then on the laptop, in QGIS desktop: add the `.mbtiles` and `.gpkg` layers, style them (for vector tiles: layer
properties > Symbology > Style > Load style from the pack's `styles/day.json`; expect partial results), save the
project in one folder with the data, and copy the folder to the iPhone (Files app, QField's folder) or use QFieldSync.

## Recommendation

Use QField only as a fallback: GeoPackage features work as they are; terrain and imagery need the MBTiles conversion
above. If the fallback is wanted routinely, a `gisnav export-qfield` step could write the MBTiles and a QGIS project
(not built; Phase 1 candidate). Untested on an iPhone: QField's handling of large MBTiles and of the converted
vector tiles' styling.

Sources: https://docs.qfield.org/reference/data-format/ ; QField releases (latest v4.3.8, 2026-11-12, no PMTiles
mention) https://github.com/opengisch/QField/releases ; QGIS source tag final-4_4_0 ; GDAL 3.13.3 driver list (local).
