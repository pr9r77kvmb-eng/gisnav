"""grid.predict_tile works in row strips (STRIP_PX) to keep a 10 m tile under about 4 GB: the raster and the report
must be those of the whole tile at once, for a per-tile and a per-pixel MLLW shift. Synthetic tile, no data files.
(Checked on real data 2026-12-06: 17RQK at 10 m rebuilt with strips equals the 12-04 raster in all three bands.)"""
import numpy as np
import pandas as pd
import pytest
import rasterio
from rasterio.transform import from_origin

from gisnav import paths, sdb
from gisnav.sdb import grid, refl


class _Lin:
    """A stand-in model: depth from the three features, so distinct triples give distinct depths."""

    def __init__(self, a):
        self.a = np.asarray(a, np.float32)

    def predict(self, f):
        return (f @ self.a).astype(np.float32)


@pytest.fixture
def tile(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    sdb.use("bahamas")
    rng = np.random.default_rng(7)
    h, w = 37, 53
    B = rng.integers(200, 900, (h, w)).astype(np.uint16)
    G = rng.integers(300, 1200, (h, w)).astype(np.uint16)
    R = rng.integers(100, 500, (h, w)).astype(np.uint16)
    N = rng.integers(10, 120, (h, w)).astype(np.uint16)
    N[:4, :9] = 3000                                   # bright NIR: not water
    B[30:, 40:] = 0                                    # no data
    nsc = rng.integers(1, 6, (h, w)).astype(np.uint16)
    p = refl.tile_path("17ZZZ", 10)
    with rasterio.open(p, "w", driver="GTiff", width=w, height=h, count=5, dtype="uint16",
                       crs="EPSG:32617", transform=from_origin(500000, 2800000, 10, 10)) as o:
        for i, a in enumerate((B, G, R, N, nsc), 1):
            o.write(a, i)
    import geopandas as gpd
    import pyogrio
    monkeypatch.setattr(pyogrio, "read_dataframe",
                        lambda *a, **k: gpd.GeoDataFrame(geometry=gpd.GeoSeries([], crs=4326)))
    yield tmp_path, (h, w)
    sdb.use(sdb.REGION)


def _run(tmp_path, monkeypatch, strip, z0, name):
    monkeypatch.setattr(grid, "STRIP_PX", strip)
    mdl = {"median": _Lin([0.9, -1.4, 0.6]), "route": _Lin([0.8, -1.5, 0.6]),
           "range": [[-1, 6.4], [-1, 7.0], [-1, 6.0]]}
    pooled = {"median": _Lin([0.85, -1.3, 0.6]), "route": _Lin([0.8, -1.4, 0.5])}
    out = tmp_path / f"{name}.tif"
    rep = grid.predict_tile("17ZZZ", mdl, 4, z0, True, pooled, 10, out_path=out)
    with rasterio.open(out) as ds:
        return ds.read(), {k: v for k, v in rep.items() if k != "seconds"}


@pytest.mark.parametrize("pixel_z0", [False, True])
def test_strips_equal_whole_tile(tile, monkeypatch, pixel_z0):
    tmp_path, (h, w) = tile
    z0 = (np.linspace(0.1, 0.7, h * w, dtype=np.float32).reshape(h, w) if pixel_z0 else 0.42)
    whole, rw = _run(tmp_path, monkeypatch, 10 ** 9, z0, "whole")
    for strip in (1, w * 3, w * 5 + 7):                # one row per strip, 3 rows, a size that is no whole row
        part, rp = _run(tmp_path, monkeypatch, strip, z0, f"s{strip}")
        assert np.array_equal(whole, part)
        assert rp == rw
    assert (whole[0] > 0).sum() > 1000 and (whole[2] > 0).sum() > 100 and (whole[2] == grid.NODATA).any()
