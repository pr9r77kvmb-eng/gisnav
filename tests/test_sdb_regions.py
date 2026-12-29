"""Satellite depths per region (decision 0052 PROPOSED): gisnav.sdb takes the region from regions.yaml rules.sdb.
The Bahamas must not change: the same paths, tile lists and constants as before the region setting (values below are
the literals the code held up to 2026-12-05). No network, no data: paths point at a temporary DATA."""
import numpy as np
import pytest

from gisnav import inferred, paths, sdb
from gisnav.imagery import s2
from gisnav.sdb import atl24, grid, layers, model, refl

P10M_BAHAMAS = ("17RQH", "17RRH", "17QRG", "17QRF", "17RPH", "17RQJ", "17RRJ", "18RTP", "17RPK", "17RQK",
                "17RQL", "17RPL", "18RTQ", "18RTR")


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    monkeypatch.setattr(paths, "PACKS", tmp_path / "packs")
    yield tmp_path
    sdb.use(sdb.REGION)


def test_bahamas_settings_and_constants_are_unchanged(data):
    assert sdb.REGION == "bahamas" and sdb.region() == "bahamas"
    s = sdb.settings("bahamas")
    assert refl.P10M == P10M_BAHAMAS == s.tiles_10m
    assert grid.ROUTE_ONLY == () == s.route_only                     # Bimini is drawn since 0059 (owner 2026-12-25)
    assert grid.OWNER_GATE == ("17RQK",) == s.owner_gate
    assert refl.JOB == s2.Job(region="bahamas", name="-national") == refl.job()
    assert s.gebco == "gebco_2026_bahamas_elev.tif" and s.mask == "gebco" and s.z0 == "tile" and s.atl24_dir == ""
    # paths
    assert refl.workdir() == data / "work" / "bahamas" / "sdb" / "refl"
    assert refl.workdir(10) == data / "work" / "bahamas" / "sdb" / "refl10"
    assert grid.workdir() == data / "work" / "bahamas" / "sdb" / "depth"
    assert grid.workdir(10) == data / "work" / "bahamas" / "sdb" / "depth10"
    assert grid.route_only_path("17RPJ") == data / "work" / "bahamas" / "sdb" / "depth-route" / "17RPJ.tif"
    assert model.workdir() == layers.workdir() == data / "work" / "bahamas" / "sdb"
    assert model.run_file("fit-report.json") == data / "work" / "bahamas" / "sdb" / "fit-report.json"
    assert atl24.root() == data / "raw" / "icesat2-atl24"
    assert layers.gpkg_path() == data / "work" / "bahamas" / "sdb" / "depth-sdb.gpkg"
    assert layers.paths_bbox() == [-80.75, 20.8, -72.6, 27.6]
    # the rules that 0052 carries over unchanged
    assert model.PASS == {"mae": 0.50, "p90": 1.50, "bias": 0.30, "danger": 0.02}
    assert model.NEAR == {"mae": 0.60, "p90": 1.80, "bias": 0.40, "danger": 0.02}
    assert (model.Q_ROUTE, model.ROUTE_FALSE_OPEN, model.ROUTE_TOL_M) == (0.10, 0.02, 0.3)
    assert inferred.MISSING_M == 250.0
    assert (layers.SAT_OPEN_MARGIN_FT, layers.SAT_FLAG_MARGIN_FT, layers.SAT_LOOSE_MARGIN_FT) == (1.0, 1.5, 2.0)
    assert grid.CAP_CM == 1500 and grid.ZOC == {"pass": 4, "near": 5}


def test_routes_uses_the_region_owner_gate(data):
    assert grid.routes("17RQK", {"routing": False})                 # bahamas owner-validated (0051 item 6)
    with sdb.using("south-florida"):
        assert not grid.routes("17RQK", {"routing": False})
        assert grid.routes("17RML", {"routing": True})


def test_south_florida_settings_paths_and_empty_lists(data):
    s = sdb.settings("south-florida")
    assert s.tiles_10m == () and s.route_only == () and s.owner_gate == ()        # 0052: not carried over
    assert s.gebco is None and s.mask == "enc" and s.depth_cap_m == 18 and s.z0 == "pixel"
    with sdb.using("south-florida"):
        assert sdb.region() == "south-florida"
        assert refl.job() == s2.Job(region="south-florida", name="-sdb")
        assert refl.workdir() == data / "work" / "south-florida" / "sdb" / "refl"
        assert grid.workdir() == data / "work" / "south-florida" / "sdb" / "depth"
        assert model.workdir() == data / "work" / "south-florida" / "sdb"
        assert atl24.root() == data / "raw" / "icesat2-atl24" / "south-florida"
        assert layers.paths_bbox() == [-83.15, 24.35, -79.95, 26.35]
        assert np.isnan(model.gebco_at(np.array([-80.3, -80.4]), np.array([25.5, 25.6]))).all()
        # the Bahamas glob of bins (root/bins/*/*.csv.gz) never reaches the Florida folder
        assert atl24.root().parent == data / "raw" / "icesat2-atl24"
    assert sdb.region() == "bahamas"                                 # using() restores the region


def test_unknown_region_is_refused(data):
    with pytest.raises(ValueError):
        sdb.use("salish-cascades")
    assert sdb.region() == "bahamas"
    assert not inferred.has_sdb("salish-cascades")
    from gisnav.sdb.__main__ import main
    with pytest.raises(SystemExit):
        main(["size", "--region", "salish-cascades"])


def test_has_sdb_needs_a_depth_raster(data, monkeypatch):
    import dataclasses
    monkeypatch.setitem(sdb._SETTINGS, "south-florida", dataclasses.replace(sdb.settings("south-florida"), ship=True, routing=True))
    assert not inferred.has_sdb("south-florida")
    assert not (data / "work" / "south-florida").exists()           # no folders made by asking
    with sdb.using("south-florida"):
        (grid.workdir() / "17RNH.tif").write_bytes(b"")
    assert inferred.has_sdb("south-florida") and not inferred.has_sdb("bahamas")


def test_enc_mask_is_refused_for_a_gebco_region(data):
    from gisnav.sdb import mask
    with pytest.raises(SystemExit):
        mask.build(lambda *_: None)                                  # bahamas: gisnav.depthmask makes its layer


def test_z0_per_pixel_takes_the_nearest_station():
    from rasterio.transform import from_origin
    tr = from_origin(-81.0, 25.0, 0.001, 0.001)                      # EPSG:4326 for the test: 0.1 deg x 0.1 deg
    st = [(-80.99, 24.95, 0.07), (-80.91, 24.95, 0.40)]             # a bay station west, an ocean station east
    z = grid.z0_grid(tr, "EPSG:4326", (30, 100), st, step=10)       # not square: rows and columns cannot swap
    assert z.shape == (30, 100) and z.dtype == np.float32
    assert np.allclose(z[:, :40], 0.07) and np.allclose(z[:, 60:], 0.40)
    zs = grid.z0_grid(tr, "EPSG:4326", (100, 30), [(-80.99, 24.99, 0.07), (-80.99, 24.91, 0.40)], step=10)
    assert np.allclose(zs[:40], 0.07) and np.allclose(zs[60:], 0.40)   # north station on top (row 0 north)
    assert np.allclose(grid.z0_grid(tr, "EPSG:4326", (5, 5), [], step=2), grid.Z0_DEFAULT_M)


def test_shallow_mask_default_limit_is_still_20_ft():
    import inspect
    from gisnav.imagery import shallow
    assert inspect.signature(shallow.build_mask).parameters["depth_m"].default == shallow.SHALLOW_M == 20 * 0.3048


def test_reflectance_guard_stops_over_20_gb(data):
    p = {"tiles": {"A": {"bytes": int(6e9)}, "B": {"bytes": int(15e9)}}}
    assert refl.guard(p, ["A"], 20) == int(6e9)
    assert refl.guard(p, ["B"], 20) == int(15e9)
    with pytest.raises(SystemExit):
        refl.guard(p, ["B"], 10)
    with pytest.raises(SystemExit):
        refl.guard(p, ["A", "B"], 20)


def test_pixel_z0_without_stations_fails(data, monkeypatch):
    import rasterio
    from rasterio.transform import from_origin
    with sdb.using("south-florida"):
        f = refl.tile_path("17RNJ")
        with rasterio.open(f, "w", driver="GTiff", width=4, height=4, count=1, dtype="uint16",
                           crs="EPSG:32617", transform=from_origin(500000, 2800000, 20, 20)) as o:
            o.write(np.ones((1, 4, 4), np.uint16))
        with pytest.raises(RuntimeError):
            grid.tile_z0("17RNJ", 20, [])
        with pytest.raises(RuntimeError, match="land layer"):         # no straight-line fallback across the Keys
            grid.tile_z0("17RNJ", 20, [(-81.0, 25.3, 0.25)])
        import geopandas as gpd
        import shapely
        m = paths.mask_gpkg("south-florida")
        m.parent.mkdir(parents=True, exist_ok=True)
        gpd.GeoDataFrame(geometry=[shapely.box(-82.0, 24.0, -81.9, 24.1)], crs=4326).to_file(m, layer="land")
        assert grid.tile_z0("17RNJ", 20, [(-81.0, 25.3, 0.25)]).shape == (4, 4)
