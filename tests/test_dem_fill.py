"""DEM fill where 3DEP has no data (decision 0040 D5: NRCan MRDEM on the Canadian land of salish-cascades)."""
from __future__ import annotations

import numpy as np
import shapely

from gisnav.assemble import fill_attribution
from gisnav.terrain import build, dem


def _tif(path, arr, nodata=-999999.0, x0=-123.5, y1=48.7, res=0.01):
    import rasterio
    from rasterio.transform import from_origin
    with rasterio.open(path, "w", driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1,
                       dtype="float32", crs="EPSG:4269", transform=from_origin(x0, y1, res, res),
                       nodata=nodata) as d:
        d.write(arr.astype("float32"), 1)
    return path


def test_fill_window():
    foreign = shapely.box(-124.0, 48.3, -123.3, 49.0)
    assert dem.fill_window(None, [-123.45, 48.4, -122.75, 48.8], 0.02) is None
    assert dem.fill_window(foreign, [-121.3, 48.4, -120.95, 48.65], 0.02) is None      # cascade-pass: none
    w = dem.fill_window(foreign, [-123.45, 48.4, -122.75, 48.8], 0.02)
    assert np.allclose(w, [-123.47, 48.38, -123.28, 48.82])


def test_vrt_3dep_wins_fill_under_nodata(tmp_path):
    import rasterio
    a = np.ones((10, 10))
    a[:, 5:] = -999999.0                      # 3DEP stops at the border (east half: no data)
    usgs = _tif(tmp_path / "usgs.tif", a)
    fill = _tif(tmp_path / "fill.tif", np.full((10, 10), 5.0))
    vrt = dem.mosaic_vrt([usgs], tmp_path / "m.vrt", under=[fill])
    with rasterio.open(vrt) as v:
        m = v.read(1)
    assert (m[:, :5] == 1).all() and (m[:, 5:] == 5).all()
    no = dem.mosaic_vrt([usgs], tmp_path / "n.vrt")
    with rasterio.open(no) as v:
        assert (v.read(1)[:, 5:] == -999999.0).all()


def test_fill_config_salish_only():
    assert build.fill_config("salish-cascades")["source"] == "nrcan-mrdem"
    assert build.fill_config("greater-yellowstone") is None
    assert "nrcan-mrdem" in build.SOURCES and "Open Government Licence - Canada" in build.SOURCES["nrcan-mrdem"]["licence"]


def test_fill_attribution():
    st = {"sources": {"hillshade": {"attribution": "USGS 3DEP"}, "coast": {"attribution": "OSM"}}}
    layers = {"hillshade": {"sources": ["usgs-3dep", "nrcan-mrdem"]}, "coast": {"sources": ["osm"]},
              "contours": {"sources": ["usgs-3dep", "nrcan-mrdem"]}}           # no style source: ignored
    fill_attribution(st, layers)
    fill_attribution(st, layers)                                             # idempotent
    assert st["sources"]["hillshade"]["attribution"] == "USGS 3DEP; " + build.FILL_ATTRIBUTION["nrcan-mrdem"]
    assert st["sources"]["coast"]["attribution"] == "OSM"


def test_manifest_cites_fill(tmp_path, monkeypatch):
    import json
    from gisnav.pipeline import Ctx
    from gisnav.regions import get
    monkeypatch.setattr(build, "wd", lambda ctx: tmp_path)
    (tmp_path / "stats-hillshade.json").write_text(json.dumps(
        {"layer": "hillshade", "file": "tiles/hillshade.pmtiles", "kind": "raster", "encoding": "webp",
         "minzoom": 8, "maxzoom": 14, "bounds": [0, 0, 1, 1]}))
    (tmp_path / "dem-sources.json").write_text(json.dumps(
        {"tiles": {"n49w124": "2025-01-01"}, "edition_date": "2025-01-01",
         "fill": {"source": "nrcan-mrdem", "crop": "x.tif", "edition_date": "2024-11-30"}}))
    build.step_manifest(Ctx(region=get("salish-cascades"), log=lambda m: None))
    part = json.loads((tmp_path / "manifest-part.json").read_text())
    assert part["layers"][0]["sources"] == ["usgs-3dep", "nrcan-mrdem"]
    src = {s["id"]: s for s in part["sources"]}
    assert src["nrcan-mrdem"]["edition_date"] == "2024-11-30"


def test_fill_cut_to_land(tmp_path):
    """The fill's sea surface (MRDEM reads ~0.2 m on the water) becomes nodata, as 3DEP is at sea."""
    import rasterio
    src = _tif(tmp_path / "fill.tif", np.full((10, 10), 0.2))
    land = shapely.box(-123.5, 48.6, -123.45, 48.7)          # west half of the 10 x 10 grid (0.01 deg cells)
    out = dem.mask_to(src, land, tmp_path / "cut.tif")
    with rasterio.open(out) as r:
        a = r.read(1)
    assert (a[:, :5] == 0.2).all() and (a[:, 6:] == -999999.0).all()


def test_fill_windows_per_part():
    """A thin sliver far from the island must not stretch one window across the box (red team, pilot)."""
    island = shapely.box(-124.0, 48.3, -123.3, 48.9)
    sliver = shapely.box(-123.0, 48.995, -121.4, 49.0)
    w = dem.fill_windows(shapely.MultiPolygon([island, sliver]), [-124.8, 46.7, -120.6, 49.0], 0.02)
    assert len(w) == 2
    assert max((b[2] - b[0]) * (b[3] - b[1]) for b in w) < 0.8 * 0.7
    assert dem.fill_windows(None, [-124.8, 46.7, -120.6, 49.0], 0.02) == []


def test_step_dem_without_fill_config(tmp_path, monkeypatch):
    """A region with no dem_fill entry (south-florida) mosaics 3DEP alone: `under` was read before it was set."""
    from gisnav.pipeline import Ctx
    from gisnav.regions import get
    seen = {}
    monkeypatch.setattr(build, "wd", lambda ctx: tmp_path)
    monkeypatch.setattr(build, "has_land", lambda ctx: True)
    monkeypatch.setattr(build, "land_clip", lambda ctx: None)
    monkeypatch.setattr(dem, "fetch_usgs13", lambda *a, **k: [tmp_path / "usgs.tif"])
    monkeypatch.setattr(dem, "editions", lambda files: {"n26w081": "2024-01-01"})
    monkeypatch.setattr(dem, "mosaic_vrt", lambda files, out, under=None: seen.setdefault("under", under) or out)
    monkeypatch.setattr(dem, "zoom_dems", lambda *a, **k: None)
    ctx = Ctx(region=get("south-florida"), tiny_bbox=[-80.25, 25.70, -80.20, 25.75], log=lambda m: None)
    assert build.fill_config("south-florida") is None
    build.step_dem(ctx)
    assert seen["under"] is None
    import json
    rec = json.loads((tmp_path / "dem-sources.json").read_text())
    assert "fill" not in rec and rec["edition_date"] == "2024-01-01"
