"""South Florida satellite depths before any import (review #153 findings 1-3 and 9, task #159): the per-pixel MLLW
shift takes the station nearest over water, a second gate from the ENC soundings per sub-area, and the hold
(rules.sdb.ship, set back to false here) that keeps the rasters out of the router, the pack and full builds. Synthetic fixtures under a
temporary DATA; no network, no real data. The Bahamas path must not change."""
import dataclasses
import json
from types import SimpleNamespace

import numpy as np
import pytest
from rasterio.transform import from_origin

from gisnav import inferred, paths, sdb
from gisnav.sdb import grid

CRS = "EPSG:32617"
X0, Y0 = 500_000.0, 2_800_000.0            # UTM 17N, about 81 W 25.3 N
N = 200                                    # tile 200 x 200 px at 20 m = 4 km
TR = from_origin(X0, Y0, 20, 20)


class Const:
    """A fitted model stand-in: one depth (m below the mean sea surface) everywhere."""

    def __init__(self, v):
        self.v = v

    def predict(self, f):
        return np.full(len(f), self.v, np.float32)


def ll(x, y):
    from pyproj import Transformer
    return Transformer.from_crs(CRS, 4326, always_xy=True).transform(x, y)


def px(col, row):
    """lon, lat of pixel col, row of the synthetic tile."""
    return ll(X0 + (col + 0.5) * 20, Y0 - (row + 0.5) * 20)


def strip(col0=95, col1=105, half_km=150):
    """A key: a land strip from px col0 to col1, running 150 km north and south of the tile (no way around)."""
    import shapely
    return to_ll(shapely.box(X0 + col0 * 20, Y0 - half_km * 1000, X0 + col1 * 20, Y0 + half_km * 1000))


def to_ll(g):
    import geopandas as gpd
    return gpd.GeoSeries([g], crs=CRS).to_crs(4326).iloc[0]


BAY = (80, 100, 0.09)                       # px col, row, MTL - MLLW m: 300 m west of the key
OCEAN = (255, 100, 0.39)                    # 3 km east of the key (outside the tile)


def stations():
    return [(*px(c, r), z) for c, r, z in (BAY, OCEAN)]


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    monkeypatch.setattr(paths, "PACKS", tmp_path / "packs")
    yield tmp_path
    sdb.use(sdb.REGION)


def shipping(monkeypatch, region_id, ship=True, **kw):
    monkeypatch.setitem(sdb._SETTINGS, region_id, dataclasses.replace(sdb._SETTINGS[region_id], **{"ship": ship, "routing": ship, **kw}))


@pytest.fixture
def held(monkeypatch):
    """South Florida as it was until the owner's answer of 2026-12-28: nothing ships."""
    shipping(monkeypatch, "south-florida", False)


# ------------------------------------------------------------------ settings

def test_settings_hold_and_gate():
    sf, bh = sdb.settings("south-florida"), sdb.settings("bahamas")
    assert sf.ship is True and sf.routing is False and sf.chart_gate is True and sf.z0 == "pixel"      # 0052: map only
    assert sf.draw_areas == "south-florida-sdb-squares.geojson" and bh.draw_areas == "" and bh.routing is True and bh.card is None
    assert bh.ship is True and bh.chart_gate is False and bh.z0 == "tile"            # Bahamas unchanged
    assert sdb.held("bahamas") is None and sdb.held("south-florida") is None
    assert sdb.routes("bahamas") and not sdb.routes("south-florida")


# ------------------------------------------------------------------ finding 1: tide datum over water

def test_z0_over_water_does_not_cross_a_key():
    st = stations()
    old = grid.z0_grid(TR, CRS, (N, N), st)                          # straight line: the bay station wins east of the key
    new = grid.z0_grid(TR, CRS, (N, N), st, land=[strip()])
    assert np.allclose(old[:, 128:160], 0.09)                       # the defect of review #153 finding 1
    assert np.allclose(new[:, 128:], 0.39)                          # ocean side: the ocean station
    assert np.allclose(new[:, :64], 0.09)                           # bay side: the bay station
    assert new.shape == (N, N) and new.dtype == np.float32
    assert (new >= old - 1e-6).all()                                # here the change is only to the shoal side


def test_z0_ties_take_the_higher_shift():
    st = [(*px(100, 100 - 150), 0.10), (*px(100, 100 + 150), 0.30)]  # 3 km north and south, open water
    z = grid.z0_grid(TR, CRS, (N, N), st, land=[])
    assert np.allclose(z[90:110, 90:110], 0.30)                    # equally near over water: the shoal side
    st = [(*px(100, 100 - 20), 0.10), (*px(100, 100 + 2000), 0.30)]  # 400 m against 38 km: no tie
    assert np.allclose(grid.z0_grid(TR, CRS, (N, N), st, land=[])[:40, :], 0.10)


def test_z0_water_no_station_reaches_takes_the_highest_of_three_nearest():
    import shapely
    ring = to_ll(shapely.box(X0 - 100_000, Y0 - 100_000, X0 + 104_000, Y0 + 96_000).difference(
        shapely.box(X0 + 1000, Y0 - 3000, X0 + 3000, Y0 - 1000)))  # a closed lagoon inside the tile
    st = [(*px(-500, 100), 0.10), (*px(700, 100), 0.20), (*px(100, -600), 0.50), (*px(100, 900), 0.05)]
    z = grid.z0_grid(TR, CRS, (N, N), st, land=[ring])
    assert np.allclose(z[80:120, 80:120], 0.50)                    # lagoon: max of the 3 nearest in a straight line


def test_tile_z0_south_florida_reads_the_land_layer(data):
    write_region(data, "south-florida")
    with sdb.using("south-florida"):
        z = grid.tile_z0("17RNH", 20, stations())
    assert np.ndim(z) == 2 and np.allclose(z[:, 128:], 0.39) and np.allclose(z[:, :64], 0.09)


def test_tile_z0_bahamas_is_one_value_at_the_centre(data):
    write_region(data, "bahamas")
    st = stations()
    z = grid.tile_z0("17RNH", 20, st)
    c = px(N / 2 - 0.5, N / 2 - 0.5)
    assert np.ndim(z) == 0 and z == pytest.approx(grid.z0_at(*c, st), abs=1e-3)


# ------------------------------------------------------------------ finding 2: second gate from charted soundings

def test_chart_verdict_limits():
    assert grid.chart_verdict(np.zeros(5))[0] == "unchecked"
    assert grid.chart_verdict(np.full(20, 0.4))[0] == "pass"
    assert grid.chart_verdict(np.full(20, 0.8))[0] == "near"
    assert grid.chart_verdict(np.full(20, 1.2))[0] == "fail"
    d = np.r_[np.zeros(14), np.full(6, 1.5)]                       # median 0, 30 % over 1 m deeper: near
    assert grid.chart_verdict(d)[0] == "near"
    # the anchors of the limits (Bahamas sdb check): Great Bahama Bank passes, Cay Sal 0-6 m fails
    gbb = np.r_[np.full(90, 0.1), np.full(10, 1.5)]
    cay = np.r_[np.full(45, 0.5), np.full(55, 1.6)]
    assert grid.chart_verdict(gbb)[0] == "pass" and grid.chart_verdict(cay)[0] == "fail"


def gate_soundings(out):
    """Soundings over 2 x 2 sub-areas of 100 px: pass, fail, near and none (unchecked)."""
    rows = []
    for (r0, c0), off in (((0, 0), 0.0), ((0, 100), 1.6), ((100, 0), 0.6)):
        for i in range(12):
            r, c = r0 + 10 + 6 * i, c0 + 20 + 5 * i
            rows.append((*px(c, r), out[r, c] / 100.0 - off))
    return np.array(rows)


def test_chart_gate_per_sub_area(monkeypatch):
    monkeypatch.setattr(grid, "CHART_CELL_M", 2000)
    out = np.full((N, N), 290, np.int16)
    out[:, 100:] = 260
    out[0, 0] = 0                                                    # not water
    conf = np.where(out > 0, 4, 0).astype(np.int16)
    route = out.copy()
    rep = grid.chart_gate(out, conf, route, TR, CRS, gate_soundings(out), 20)
    assert rep["cells"] == {"pass": 1, "near": 1, "fail": 1, "unchecked": 1}
    assert (conf[1:100, 1:100] == 4).all()                          # pass: the tile's code stands
    assert (out[:100, 100:] == grid.NODATA).all() and (conf[:100, 100:] == 0).all()
    assert (route[:100, 100:] == grid.NODATA).all()                 # fail: cut, not routed
    assert (conf[100:, :100] == 5).all() and (conf[100:, 100:] == 5).all()   # near and unchecked: code 5
    assert out[0, 0] == 0 and conf[0, 0] == 0
    assert (out[100:, :] > 0).all()                                 # depths kept where not failed


# ------------------------------------------------------------------ finding 9: the South Florida path end to end

def write_region(data, rid, soundings=None):
    """refl tile 17RNH (water everywhere, the key as land in mask.gpkg), tides.json, models, fit report."""
    import geopandas as gpd
    import joblib
    import rasterio
    with sdb.using(rid):
        from gisnav.sdb import model, refl
        p = refl.tile_path("17RNH")
        b = np.zeros((5, N, N), np.uint16)
        b[0], b[1], b[2], b[3], b[4] = 900, 1000, 400, 100, 6         # B G R N, scenes
        with rasterio.open(p, "w", driver="GTiff", width=N, height=N, count=5, dtype="uint16", crs=CRS,
                           transform=TR) as o:
            o.write(b)
        m = paths.mask_gpkg(rid)
        m.parent.mkdir(parents=True, exist_ok=True)
        gpd.GeoDataFrame(geometry=[strip()], crs=4326).to_file(m, layer="land", driver="GPKG")
        t = paths.work(rid, "tides") / "tides.json"
        t.write_text(json.dumps({"stations": [{"lon": x, "lat": y, "h": [z * 1000, z * 1000]}
                                              for x, y, z in stations()]}), encoding="utf-8")
        mdl = {"median": Const(3.0), "route": Const(2.5), "range": [[-50.0, 50.0]] * 3}
        joblib.dump({"17RNH": mdl, "pooled": mdl}, model.run_file("models.joblib"))
        model.run_file("fit-report.json").write_text(json.dumps({"tiles": {"17RNH": {
            "verdict": "pass", "model": "local", "routing": True, "route_gate": {"ok": True}}}}), encoding="utf-8")
        if soundings is not None:
            f = paths.work(rid, "marine") / "marine-full.gpkg"
            gpd.GeoDataFrame({"cell": "US5TEST", "band": 5, "depth_m": soundings[:, 2]},
                             geometry=gpd.points_from_xy(soundings[:, 0], soundings[:, 1]), crs=4326).to_file(
                f, layer="soundg", driver="GPKG")


def test_south_florida_grid_build_end_to_end(data, monkeypatch):
    import rasterio
    monkeypatch.setattr(grid, "CHART_CELL_M", 2000)
    expect = np.full((N, N), 291, np.int16)                          # 3.00 m - 0.09 m on the bay side
    expect[:, 100:] = 261                                            # 3.00 m - 0.39 m on the ocean side
    write_region(data, "south-florida", gate_soundings(expect))
    with sdb.using("south-florida"):
        rep = grid.build(log=lambda *a: None)
        with rasterio.open(grid.tile_path("17RNH")) as ds:
            d, c, r = ds.read(1), ds.read(2), ds.read(3)
    assert np.all(d[150:, 10:60] == 291)                            # MLLW per pixel, bay side (near sub-area)
    assert np.all(d[150:, 140:] == 261)                             # ocean side: not the bay station's shift
    assert np.all(d[:, 95:105][d[:, 95:105] != grid.NODATA] <= 0) or (d[:, 95:105] == grid.NODATA).all()
    assert (d[:100, 106:] == grid.NODATA).all() and (r[:100, 106:] == grid.NODATA).all()   # failed sub-area cut
    assert (c[1:94, 1:94][d[1:94, 1:94] > 0] == 4).all()           # passed sub-area keeps code 4
    assert (c[100:, 106:] == 5).all()                               # unchecked: code 5
    g = rep["17RNH"]["chart_gate"]
    assert g["cells"]["fail"] == 1 and g["cells"]["pass"] == 1
    assert rep["17RNH"]["z0_range_m"] == [0.09, 0.39]


def test_south_florida_grid_needs_the_soundings(data):
    write_region(data, "south-florida")                             # no marine-full.gpkg
    with sdb.using("south-florida"), pytest.raises(RuntimeError, match="chart gate"):
        grid.build(log=lambda *a: None)


def test_bahamas_grid_build_has_no_chart_gate(data, monkeypatch):
    import rasterio
    write_region(data, "bahamas")                                   # a toy world: no outside depth grids (0059) in it
    monkeypatch.setitem(sdb._SETTINGS, "bahamas", dataclasses.replace(sdb.settings("bahamas"), extra_inputs=()))
    monkeypatch.setattr(grid, "chart_soundings", lambda: (_ for _ in ()).throw(AssertionError("gate in bahamas")))
    rep = grid.build(log=lambda *a: None)
    assert "chart_gate" not in rep["17RNH"] and "z0_range_m" not in rep["17RNH"]
    z0 = grid.z0_at(*px(N / 2 - 0.5, N / 2 - 0.5), stations())
    with rasterio.open(grid.tile_path("17RNH")) as ds:
        d, c = ds.read(1), ds.read(2)
    w = d > 0
    assert np.all(np.abs(d[w] - np.rint((3.0 - z0) * 100)) <= 1) and (c[w] == 4).all()


# ------------------------------------------------------------------ finding 3: the hold

def test_has_sdb_is_false_while_held(data, monkeypatch, held):
    with sdb.using("south-florida"):
        (grid.workdir() / "17RNH.tif").write_bytes(b"")
    (grid.workdir() / "17RQH.tif").write_bytes(b"")                 # bahamas
    assert not inferred.has_sdb("south-florida")
    assert inferred.has_sdb("bahamas")
    shipping(monkeypatch, "south-florida")                          # the owner's answer flips rules.sdb.ship
    assert inferred.has_sdb("south-florida")


def test_router_takes_no_satellite_depths_while_held(data, monkeypatch, held):
    from gisnav import depthconf
    made = []
    monkeypatch.setattr(depthconf, "SdbRoute", lambda rid: made.append(rid) or rid)
    with sdb.using("south-florida"):
        (grid.workdir() / "17RNH.tif").write_bytes(b"")
    assert depthconf.sdb_router("south-florida") is None and made == []
    shipping(monkeypatch, "south-florida")
    assert depthconf.sdb_router("south-florida") == "south-florida"
    assert depthconf.sdb_router("south-florida", use_sdb=False) is None


def test_full_build_step_skips_a_held_region(data, monkeypatch, held):
    from gisnav.sdb import layers
    monkeypatch.setattr(layers, "build_all", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran")))
    with sdb.using("south-florida"):
        (grid.workdir() / "17RNH.tif").write_bytes(b"")
    logs = []
    ctx = SimpleNamespace(tiny_bbox=None, region=SimpleNamespace(id="south-florida"), log=logs.append)
    sdb._run(ctx)
    assert logs and "held" in logs[0]
    assert not (data / "packs" / "south-florida").exists()


def test_layers_commands_refuse_a_held_region(data, held):
    from gisnav.sdb import layers
    from gisnav.sdb.__main__ import main
    with sdb.using("south-florida"):
        for f in (layers.build_all, layers.routing_only, layers.retile):
            with pytest.raises(SystemExit, match="held"):
                f(lambda *a: None)
    for step in ("layers", "routing", "retile"):
        with pytest.raises(SystemExit, match="held"):
            main([step, "--region", "south-florida"])


def test_depth_source_ignores_a_merged_raster_of_a_held_region(data, monkeypatch, held):
    import os
    from gisnav import waterroute as W
    for rid in ("south-florida", "bahamas"):
        raster = W.work_files(rid)[0]
        raster.write_bytes(b"enc")
        merged = raster.with_name("depth-merged.pmtiles")
        merged.write_bytes(b"merged")
        os.utime(raster, (1_000_000, 1_000_000))
    assert W.depth_source("south-florida", filled=False) == (W.work_files("south-florida")[0], False)
    assert W.depth_source("bahamas", filled=False) == (W.work_files("bahamas")[0].with_name("depth-merged.pmtiles"),
                                                       True)                   # Bahamas unchanged
    shipping(monkeypatch, "south-florida")
    assert W.depth_source("south-florida", filled=False)[1] is True


# ------------------------------------------------------------------ red-team cases (task #159 review)

@pytest.mark.parametrize("swap", [False, True])
def test_z0_station_on_a_narrow_key_snaps_to_its_own_side(swap):
    """A key inside one lattice cell (px 70-90 = lattice column 2): a station on its east shore stays east, one on its
    west shore stays west, whichever side an index tie would favour."""
    ocean = (*px(92 if not swap else 66, 100), 0.39)                # on the shore, in the key's land cell
    bay = (*px(0 if not swap else 199, 100), 0.09)
    far = [(*px(-1500, 100), 0.09), (*px(1700, 100), 0.09)]       # both sides reachable: no fallback hides a wrong snap
    z = grid.z0_grid(TR, CRS, (N, N), [ocean, bay, *far], land=[strip(70, 90)])
    side = z[:, 128:] if not swap else z[:, :32]
    assert np.allclose(side, 0.39)


def test_chart_gate_counts_capped_pixels():
    out = np.full((N, N), grid.CAP_CM, np.int16)
    conf = np.full((N, N), 4, np.int16)
    route = out.copy()
    sg = np.array([(*px(10 + 5 * i, 10 + 5 * i), 2.0) for i in range(20)])
    rep = grid.chart_gate(out, conf, route, TR, CRS, sg, 20)
    assert rep["verdict"] == "fail" and (out[:50, :50] == grid.NODATA).all()


def test_chart_soundings_leave_out_dredged_areas(data):
    import geopandas as gpd
    import shapely
    with sdb.using("south-florida"):
        f = paths.work("south-florida", "marine") / "marine-full.gpkg"
        gpd.GeoDataFrame({"cell": "US5TEST", "band": [5, 5, 3], "depth_m": [1.0, 4.0, 2.0]},
                         geometry=gpd.points_from_xy([-80.0, -80.5, -80.7], [25.0, 25.0, 25.0]), crs=4326).to_file(
            f, layer="soundg", driver="GPKG")
        gpd.GeoDataFrame(geometry=[shapely.box(-80.6, 24.9, -80.4, 25.1)], crs=4326).to_file(
            f, layer="drgare", driver="GPKG")
        sg = grid.chart_soundings()
    assert sg.tolist() == [[-80.0, 25.0, 1.0]]                      # channel and band-3 soundings left out
