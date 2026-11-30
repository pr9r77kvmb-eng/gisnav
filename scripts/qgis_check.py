"""Phase 1 gate (docs/handoff-phase1.md step 7): what of a pack opens in QGIS, and a QGIS project folder for QField.

Two phases, two Python environments:
  python scripts/qgis_check.py convert <region>        # gisnav env: PMTiles -> MBTiles (tiles copied, no recompression)
  <qgis env python> scripts/qgis_check.py check <region>  # QGIS 4.4 (conda env `qgis`), headless

Writes data/work/qgis/<region>/ (MBTiles, project <region>.qgz with relative paths, report.json) and a render to
docs/screenshots/qgis-<region>.png.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIEW = {"greater-yellowstone": (-110.80, 43.70, -110.68, 43.79),      # Jenny Lake / Cascade Canyon
        "south-florida": (-80.36, 25.52, -80.20, 25.62)}               # Biscayne Bay, Cutler shore


def out_dir(region: str) -> Path:
    return ROOT / "data" / "work" / "qgis" / region


def convert(region: str) -> None:
    from pmtiles.convert import pmtiles_to_mbtiles
    pack = ROOT / "packs" / region
    m = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    od = out_dir(region)
    od.mkdir(parents=True, exist_ok=True)
    for lyr in m["layers"]:
        src = pack / lyr["file"]
        dst = od / (Path(lyr["file"]).stem + ".mbtiles")
        if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
            dst.unlink(missing_ok=True)
            pmtiles_to_mbtiles(str(src), str(dst))
        print(f"{lyr['id']}: {dst.name} {dst.stat().st_size / 1e6:.1f} MB")
    for f in (pack / "features").glob("*.gpkg"):
        shutil.copy2(f, od / f.name)
    shutil.copy2(pack / "styles" / "day.json", od / "day.json")
    (od / "manifest.json").write_text(json.dumps(m, indent=1), encoding="utf-8")


def check(region: str) -> None:
    from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsMapRendererParallelJob,
                           QgsMapSettings, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer, QgsVectorTileLayer,
                           QgsMapBoxGlStyleConversionContext, QgsMapBoxGlStyleConverter)
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor

    app = QgsApplication([], False)
    app.initQgis()
    od = out_dir(region)
    m = json.loads((od / "manifest.json").read_text(encoding="utf-8"))
    # The pack's glyphs are MapLibre PBF ranges; QGIS draws labels with system fonts. Open Sans is not a Windows
    # font, so labels came out as boxes: map it to Segoe UI (same weights) for the QGIS copy of the style.
    text = (od / "day.json").read_text(encoding="utf-8")
    for a, b in (("Open Sans Semibold", "Segoe UI Semibold"), ("Open Sans Italic", "Segoe UI Italic"),
                 ("Open Sans Regular", "Segoe UI")):
        text = text.replace(a, b)
    style = json.loads(text)
    rep = {"qgis": app.version() if hasattr(app, "version") else None, "region": region, "pack_version": m["pack_version"],
           "gpkg": {}, "pmtiles_direct": {}, "mbtiles": {}}
    from qgis.core import Qgis
    rep["qgis"] = Qgis.version()
    proj = QgsProject.instance()
    proj.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    proj.setFilePathStorage(Qgis.FilePathType.Relative)
    layers = []
    gpkg_layers = []
    # 1. GeoPackage features
    import sqlite3
    for g in sorted(od.glob("*.gpkg")):
        names = [r[0] for r in sqlite3.connect(g).execute(
            "SELECT table_name FROM gpkg_contents WHERE data_type = 'features'")]
        for n in names:
            vl = QgsVectorLayer(f"{g}|layername={n}", f"{g.stem}: {n}", "ogr")
            rep["gpkg"][f"{g.name}:{n}"] = {"valid": vl.isValid(), "features": vl.featureCount() if vl.isValid() else None}
            if vl.isValid() and n in ("trails", "campsites", "poi", "depare", "boylat", "lights", "water"):
                gpkg_layers.append(vl)      # full attributes for identify/QField forms; unstyled, so hidden
    # 2. PMTiles straight from the pack
    pack = ROOT / "packs" / region
    for lyr in m["layers"]:
        p = pack / lyr["file"]
        if lyr["kind"] == "vector":
            vt = QgsVectorTileLayer(f"type=mbtiles&url={p}", lyr["id"])
            ogr = QgsVectorLayer(str(p), lyr["id"], "ogr")
            rep["pmtiles_direct"][lyr["id"]] = {"vector_tile_provider": vt.isValid(), "ogr_vector": ogr.isValid(),
                                                "ogr_sublayers": len(ogr.dataProvider().subLayers()) if ogr.isValid() else 0}
        else:
            rl = QgsRasterLayer(str(p), lyr["id"], "gdal")
            rep["pmtiles_direct"][lyr["id"]] = {"raster_gdal": rl.isValid()}
    # 3. MBTiles copies, vector layers styled from the pack's MapLibre style
    for lyr in m["layers"]:
        mb = od / (Path(lyr["file"]).stem + ".mbtiles")
        r = {"file": mb.name}
        if lyr["kind"] == "vector":
            vt = QgsVectorTileLayer(f"type=mbtiles&url={mb}", lyr["id"])
            r["valid"] = vt.isValid()
            if vt.isValid():
                sub = {**style, "sources": {lyr["id"]: style["sources"].get(lyr["id"], {})},
                       "layers": [x for x in style["layers"] if x.get("source") == lyr["id"]]}
                ctx = QgsMapBoxGlStyleConversionContext()
                conv = QgsMapBoxGlStyleConverter()
                res = conv.convert(sub, ctx)
                r["style_layers"] = len(sub["layers"])
                r["style_converted"] = res == QgsMapBoxGlStyleConverter.Result.Success if hasattr(QgsMapBoxGlStyleConverter, "Result") else res == 0
                r["style_warnings"] = len(ctx.warnings())
                r["style_warning_sample"] = ctx.warnings()[:5]
                if conv.renderer():
                    vt.setRenderer(conv.renderer())
                if conv.labeling():
                    vt.setLabeling(conv.labeling())
                layers.append(vt)
        elif lyr["kind"] == "raster":
            rl = QgsRasterLayer(str(mb), lyr["id"], "gdal")
            r["valid"] = rl.isValid()
            if rl.isValid():
                r["size_px"] = [rl.width(), rl.height()]
                layers.append(rl)
        else:
            r["skipped"] = f"{lyr['kind']} ({lyr.get('encoding')}): elevation encoded as colours, not a map image"
        rep["mbtiles"][lyr["id"]] = r
    # project (top of list draws on top: points, then lines, vector tiles, rasters at the bottom)
    rank = lambda l: (0 if isinstance(l, QgsVectorLayer) else 1 if isinstance(l, QgsVectorTileLayer) else 2)  # noqa: E731
    layers.sort(key=rank)
    for l in reversed(layers):
        proj.addMapLayer(l)
    for l in gpkg_layers:
        proj.addMapLayer(l)
        proj.layerTreeRoot().findLayer(l.id()).setItemVisibilityChecked(False)
    qgz = od / f"{region}.qgz"
    rep["project_written"] = proj.write(str(qgz))
    # render the check view
    ms = QgsMapSettings()
    ms.setLayers(layers)
    ms.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    ms.setBackgroundColor(QColor(255, 255, 255))
    tr = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), QgsCoordinateReferenceSystem("EPSG:3857"), proj)
    ms.setExtent(tr.transformBoundingBox(QgsRectangle(*VIEW[region])))
    ms.setOutputSize(QSize(1400, 1000))
    job = QgsMapRendererParallelJob(ms)
    job.start()
    job.waitForFinished()
    shot = ROOT / "docs" / "screenshots" / f"qgis-{region}.png"
    rep["render_errors"] = [str(e.message) for e in job.errors()][:10]
    job.renderedImage().save(str(shot), "PNG")
    rep["render"] = str(shot.relative_to(ROOT))
    (od / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(json.dumps(rep, indent=1))
    app.exitQgis()


if __name__ == "__main__":
    {"convert": convert, "check": check}[sys.argv[1]](sys.argv[2])
