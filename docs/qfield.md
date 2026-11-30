# QField as a fallback viewer for packs

Reader: the owner, if the GisNav app is unavailable (e.g. expired after 7 days). QField (free, iOS App Store) is a
QGIS-based field app. Checked 2026-11-28.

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

## Tested in QGIS 4.4 (Phase 1 gate, 2026-11-29)

QGIS 4.4.0 desktop libraries, user-level conda env `qgis` (no admin), run headless by `scripts/qgis_check.py`
(convert with the gisnav env, check with the qgis env; results in data/work/qgis/<region>/report.json).

greater-yellowstone 0.1.9:
- GeoPackage features: all 17 layers of land.gpkg and inland-water.gpkg open with their attributes and feature counts.
- PMTiles straight from the pack: no vector-tile layer (no PMTiles provider); GDAL/OGR opens the vector archives as
  plain vector layers (8 / 9 / 1 / 2 sublayers); raster archives (hillshade, slope) do not open.
- After `pmtiles_to_mbtiles`: every archive opens (vector as vector-tile layers, rasters through GDAL MBTiles, WebP
  tiles included). The pack's MapLibre style converts onto each vector-tile layer with no converter warnings: lake
  blues, black trail dashes, brown contours, hillshade and slope render as in the web viewer
  (docs/screenshots/qgis-greater-yellowstone.png).
- Labels draw as boxes in the headless render: the style asks for Open Sans, not a Windows font; the script maps it
  to Segoe UI but the offscreen Qt platform still found no glyphs. Not checked in desktop QGIS with a screen.
- Project: data/work/qgis/greater-yellowstone/greater-yellowstone.qgz with relative paths, MBTiles and GeoPackages
  in the same folder (the GeoPackage layers are in it, unstyled and hidden). Copying that folder to QField is the
  test still to do on the iPhone.

south-florida 0.1.15: the same results. All 49 GeoPackage layers (land, inland-water, marine) open with features;
PMTiles open only through OGR (marine: 33 sublayers) and not as rasters; after conversion every archive opens
(imagery-shallow WebP included) and the land, inland-water, marine and contour styles convert with no warnings:
depth areas, channels, aids and the shore render as in the web viewer (docs/screenshots/qgis-south-florida.png).
Soundings and names draw as boxes (the same font limit). topobathy is terrain-RGB (elevation as colours) and is
not meant to be viewed as an image. The headless check took about 40 min, mostly reading the 80 MB marine.gpkg.

## Recommendation

Use QField only as a fallback: GeoPackage features work as they are; terrain and imagery need the MBTiles conversion
above. If the fallback is wanted routinely, a `gisnav export-qfield` step could write the MBTiles and a QGIS project
(not built; Phase 1 candidate). Untested on an iPhone: QField's handling of large MBTiles and of the converted
vector tiles' styling.

Sources: https://docs.qfield.org/reference/data-format/ ; QField releases (latest v4.3.8, 2026-11-12, no PMTiles
mention) https://github.com/opengisch/QField/releases ; QGIS source tag final-4_4_0 ; GDAL 3.13.3 driver list (local).
