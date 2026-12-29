"""Florida Bay satellite depths (decision 0052, owner 2026-12-28): drawn only in the 5 km squares an airborne laser survey checked and
agreed with, on the map only. The code on synthetic data, the tap card in the app, and the built pack (skipped without one; a pack
before 0.1.31 fails)."""
import dataclasses
import gzip
import json
import os
import sys

import numpy as np
import pytest

from gisnav import inferred, paths, sdb, serve
from gisnav.sdb import grid
from gisnav.sdb import layers as L

SQUARES = paths.REPO / "curated" / "south-florida-sdb-squares.geojson"
PACK = paths.PACKS / "south-florida"
needs_pack = pytest.mark.skipif(not (PACK / "tiles" / "marine.pmtiles").exists(), reason="South Florida pack not built")
sys.path.insert(0, str(paths.REPO / "scripts"))
ELSEWHERE = {"Biscayne Bay": (-80.22, 25.55), "Card Sound": (-80.35, 25.32), "Hawk Channel off Key Largo": (-80.36, 25.03),
             "ocean side of Islamorada": (-80.60, 24.88), "Gulf side north of Marathon": (-81.1, 24.85), "Gulf off Cape Sable": (-81.3, 25.1),
             "inner bay, Rabbit Key Basin": (-80.85, 25.0), "inner bay, Johnson Key": (-80.91, 25.05), "west of Flamingo": (-81.0, 25.13),
             "Key West": (-81.8, 24.6), "Dry Tortugas": (-82.87, 24.63), "Ten Thousand Islands": (-81.4, 25.8)}


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    monkeypatch.setattr(paths, "PACKS", tmp_path / "packs")
    yield tmp_path
    sdb.use(sdb.REGION)


def _areas():
    import geopandas as gpd
    return gpd.read_file(SQUARES)


def test_the_curated_squares_are_the_checked_ones():
    import geopandas as gpd
    import shapely
    import sdb_sf_areas as A
    g = _areas()
    assert len(g) == 48 and g.square.is_unique and 266 < g.drawn_km2.sum() < 267.5
    assert (g.laser_km2 >= 0.25).all() and (g.median_error_m <= 0.6).all() and (g.p90_error_m <= 1.8).all() and (g.bias_m.abs() <= 0.4).all()
    assert g.to_crs(32617).area.max() < 25.1e6                                              # one 5 km square each
    bay = gpd.GeoSeries([shapely.Polygon(A.AREAS["Florida Bay"])], crs=4326).segmentize(0.02).to_crs(32617).buffer(2).iloc[0]
    assert g.to_crs(32617).within(bay).all()
    assert not {27054, 28054, 31053, 32052, 33051, 34046, 35047} & set(g.square)            # flown, but the laser disagrees
    whole = shapely.union_all(g.geometry.values)
    assert not [n for n, p in ELSEWHERE.items() if whole.intersects(shapely.Point(p))]


def _tile(data, code="17RNH"):
    """A tile that says 2 m everywhere over the real 17RNH footprint, water everywhere, as the whole tile the old code drew."""
    import geopandas as gpd
    import rasterio
    import shapely
    from rasterio.transform import from_origin
    n = 1098
    with sdb.using("south-florida"):
        from gisnav.sdb import model
        with rasterio.open(grid.workdir() / f"{code}.tif", "w", driver="GTiff", width=n, height=n, count=3, dtype="int16", nodata=grid.NODATA,
                           crs="EPSG:32617", transform=from_origin(499980, 2800020, 100, 100)) as o:
            for b, v in ((1, 200), (2, 4), (3, 200)):
                o.write(np.full((n, n), v, np.int16), b)
        model.run_file("fit-report.json").write_text(json.dumps({"tiles": {code: {"verdict": "pass", "model": "local", "routing": True,
                                                                                  "route_gate": {"ok": True}}}}), encoding="utf-8")
        m = paths.mask_gpkg("south-florida")
        m.parent.mkdir(parents=True, exist_ok=True)
        gpd.GeoDataFrame(geometry=[shapely.box(-83, 24, -79, 27)], crs=4326).to_file(m, layer="shallow", driver="GPKG")


def test_only_the_checked_squares_leave_a_tile(data):
    import geopandas as gpd
    import shapely
    _tile(data)
    whole = shapely.union_all(_areas().to_crs(3857).buffer(1).values)
    with sdb.using("south-florida"):
        mos = L.Mosaic()
        km2, blocks = 0.0, mos.blocks()
        assert len(blocks) <= 6                                                             # the tile touches more
        for x, y in blocks:
            r = mos.read(x, y)
            if r is None:
                continue
            b = L.block_bounds(x, y)
            i, j = np.nonzero(r[0] != grid.NODATA)
            res = (b[2] - b[0]) / L.N
            assert shapely.contains_xy(whole, b[0] + (j + .5) * res, b[3] - (i + .5) * res).all()
            km2 += len(i) * (res * 0.905) ** 2 / 1e6
    want = _areas().to_crs(32617).area.sum() / 1e6
    assert km2 == pytest.approx(want, rel=0.02)                                             # and all of them


def test_a_region_without_the_list_is_not_cut(data, monkeypatch):
    _tile(data)
    monkeypatch.setitem(sdb._SETTINGS, "south-florida", dataclasses.replace(sdb.settings("south-florida"), draw_areas=""))
    with sdb.using("south-florida"):
        mos = L.Mosaic()
        assert mos.only is None and len(mos.blocks()) > 6


def test_the_router_never_gets_them(data):
    from gisnav import depthconf
    from gisnav import waterroute as W
    _tile(data)
    assert sdb.held("south-florida") is None and not sdb.routes("south-florida")
    assert not inferred.has_sdb("south-florida") and depthconf.sdb_router("south-florida") is None
    raster = W.work_files("south-florida")[0]
    raster.write_bytes(b"enc")
    raster.with_name("depth-merged.pmtiles").write_bytes(b"merged")                         # a stray merged raster, newer
    os.utime(raster, (1_000_000, 1_000_000))
    assert W.depth_source("south-florida") == (raster, False)
    with sdb.using("south-florida"), pytest.raises(SystemExit, match="map only"):
        L.routing_only(lambda *a: None)


def test_build_all_writes_no_routing_raster(data, monkeypatch):
    from gisnav.sdb import overview
    _tile(data)
    monkeypatch.setattr(L, "build", lambda *a, **k: {})
    monkeypatch.setattr(L, "manifest_part", lambda outs: {})
    monkeypatch.setattr(overview, "build", lambda *a, **k: {})
    monkeypatch.setattr(L, "merge_routing", lambda *a, **k: (_ for _ in ()).throw(AssertionError("merged")))
    with sdb.using("south-florida"):
        assert "routing" not in L.build_all(lambda *a: None)


# ------------------------------------------------------------------ the built pack

def _features(name):
    """(zoom, source-layer, properties, shapely geometry in lon/lat) of every feature of one archive, tile buffers cut off."""
    import mapbox_vector_tile as mvt
    import mercantile
    import shapely
    from pmtiles.reader import MmapSource, all_tiles
    with (PACK / "tiles" / f"{name}.pmtiles").open("rb") as fh:
        for (z, x, y), blob in all_tiles(MmapSource(fh)):
            b = mercantile.bounds(x, y, z)
            for sl, lay in mvt.decode(gzip.decompress(blob) if blob[:2] == b"\x1f\x8b" else blob).items():
                e = lay["extent"]
                for f in lay["features"]:
                    q = shapely.make_valid(shapely.from_geojson(json.dumps(f["geometry"])))
                    if sl == "sdb_area":
                        q = shapely.clip_by_rect(q, 0, 0, e, e)
                    if q.is_empty:
                        continue
                    yield z, sl, f["properties"], shapely.transform(q, lambda c: np.c_[b.west + c[:, 0] / e * (b.east - b.west),
                                                                                       b.south + c[:, 1] / e * (b.north - b.south)])


@needs_pack
def test_pack_draws_nothing_outside_the_squares():
    import geopandas as gpd
    import shapely
    import sdb_sf_areas as A
    assert (PACK / "tiles" / "depth-sdb.pmtiles").exists(), "the pack has no satellite depths (0.1.30 or older)"
    squares = shapely.union_all(_areas().to_crs(32617).geometry.values)
    rows = [(z, sl, p, g) for n in ("depth-sdb", "depth-sdb-overview") for z, sl, p, g in _features(n)]
    g = gpd.GeoDataFrame({"z": [r[0] for r in rows], "sl": [r[1] for r in rows], "lo": [r[2].get("drval1_ft") for r in rows]},
                         geometry=[r[3] for r in rows], crs=4326).to_crs(32617)
    assert set(g.z) == {6, 7, 8, 9, 10, 11, 12, 13} and set(g.sl) == {"sdb_area", "sdb_contour", "sdb_spot"}
    # tolerance: one z13 pixel (17 m) and the simplification of the lower zooms (4 of 4096 units)
    for z, q in g.groupby("z"):
        room = squares.buffer(20 + 6 * 40_075_016 / 2 ** z / 4096)
        shapely.prepare(room)
        assert shapely.covers(room, q.geometry.values).all(), z
    top = g[(g.z == 13) & (g.sl == "sdb_area") & (g.lo >= 0)]
    assert 255 < top.area.sum() / 1e6 < 275                                                 # 267 km2 in the check report
    area = dict(zip(A.AREAS, gpd.GeoSeries([shapely.Polygon(q) for q in A.AREAS.values()], crs=4326).segmentize(0.02).to_crs(32617)))
    for name, poly in area.items():
        if name != "Florida Bay":                                    # the outlines overlap; Florida Bay comes first (sdb_sf_areas)
            other = poly.difference(area["Florida Bay"].buffer(200))
            assert not g.intersects(other).any(), name
    points = gpd.GeoSeries([shapely.Point(p).buffer(0.01) for p in ELSEWHERE.values()], crs=4326).to_crs(32617)
    assert not [n for n, p in zip(ELSEWHERE, points) if g.intersects(p).any()]


@needs_pack
def test_pack_router_has_no_satellite_cell():
    from pmtiles.reader import MmapSource, all_tiles
    m = json.loads((PACK / "manifest.json").read_text(encoding="utf-8"))
    lyr = {x["id"]: x for x in m["layers"]}
    assert "depth-sdb" in lyr and "Display only" in lyr["depth-sdb"]["notes"] and "sdb" not in m["routing"]["depth"]
    codes = set()
    with (PACK / m["routing"]["depth"]["file"]).open("rb") as fh:
        for _, blob in all_tiles(MmapSource(fh)):
            codes |= set(np.unique(np.frombuffer(gzip.decompress(blob), np.uint8)[65536:131072]).tolist())
    assert codes <= set(range(7))                                                           # the chart's survey codes only


@needs_pack
def test_pack_tap_card_says_what_the_estimate_is():
    pw = pytest.importorskip("playwright.sync_api")
    from test_viewer import CHROMIUM_ARGS, Server
    with Server(serve.create_app(packs_dir=paths.PACKS)) as srv, pw.sync_playwright() as p:
        br = p.chromium.launch(args=CHROMIUM_ARGS)
        page = br.new_context(viewport={"width": 393, "height": 852}, device_scale_factor=1, is_mobile=True, has_touch=True).new_page()

        def tap(lon, lat, z):
            page.keyboard.press("Escape")
            page.evaluate("([x, y, z]) => window.gisnav.map.jumpTo({center: [x, y], zoom: z})", [lon, lat, z])
            page.wait_for_timeout(300)
            page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=60000)
            page.wait_for_timeout(300)
            page.touchscreen.tap(196, 426)
            page.wait_for_function("!document.querySelector('#inspect').hidden", timeout=20000)
            return page.inner_text("#inspect-body")
        page.goto(f"{srv.url}/?pack=south-florida&sw=0#map=13/25.09/-80.57")
        page.wait_for_function("document.body.dataset.ready === '1'", timeout=60000)
        assert "atellite" not in tap(-80.56815, 25.0905, 13)                                 # the switch is off: the chart alone
        page.evaluate("document.querySelector('#inferred').click()")
        t = tap(-80.56815, 25.0905, 13)
        assert "Depth here" in t and "Satellite estimate about 5 ft" in t and "typical error 0.2 m (9 in)" in t
        assert "Reads thin banks too deep: water under 1 m (3 ft) by about 0.35 m (14 in)" in t and "Routes do not use it" in t
        assert t.index("Depth here") < t.index("Satellite estimate") and "Sdb" not in t       # the published depth first
        assert "Satellite estimate 3 to 6 ft" in tap(-80.56815, 25.0905, 11)
        assert "Satellite estimate" not in tap(-80.22, 25.5, 12)                              # Biscayne
        br.close()
