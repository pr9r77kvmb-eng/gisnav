"""Lake depth from a floor-elevation grid (terrain.lakegrid): a synthetic bowl with known depths."""
import numpy as np
import pytest

from gisnav.terrain import lakegrid
from gisnav.terrain.contours import FT


@pytest.fixture
def bowl(tmp_path):
    from osgeo import gdal, osr
    n, cell = 400, 2.0                     # 800 m square, floor 100 m below a 1000 m surface at the centre
    y, x = np.mgrid[0:n, 0:n]
    r = np.hypot(x - n / 2, y - n / 2) * cell
    bed = (900.0 + r / 400.0 * 100.0).astype(np.float32)     # 900 m at the centre, 1000 m at r = 400 m
    bed[r > 399] = -3.4028235e38                               # no data outside the survey
    p = tmp_path / "bowl.tif"
    ds = gdal.GetDriverByName("GTiff").Create(str(p), n, n, 1, gdal.GDT_Float32)
    ds.SetGeoTransform((500000, cell, 0, 4100000, 0, -cell))
    s = osr.SpatialReference()
    s.ImportFromEPSG(26912)
    ds.SetProjection(s.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(bed)
    ds.GetRasterBand(1).SetNoDataValue(-3.4028235e38)
    ds = None
    return p


def test_depths_follow_surface_minus_floor(bowl, tmp_path):
    spec = {"lake": "Bowl", "source": "test", "url": "", "file": bowl.name}
    surf = {"elev_m": 1000.0, "date": "2026-11-28", "how": "test"}
    dep, cnt, _ = lakegrid.build_lake(spec, tmp_path, "x", tif=bowl, surface=surf)
    assert dep.crs.to_epsg() == 4326 and cnt.crs.to_epsg() == 4326
    # deepest band reaches about 100 m = 328 ft (smoothing and the 6 m grid shave a little)
    assert 300 < dep.depth_max_ft.max() <= 330
    assert (dep.drval1 >= 0).all() and (dep.drval2 > dep.drval1).all()
    # band edges follow depth_bands.yaml then the deeper edges
    assert set(dep.depth_min_ft) >= {0, 3, 6, 12, 30, 60, 100, 150, 200, 300}
    # contours every 10 ft, index every 50 ft, depth_m consistent with ft
    assert set(cnt.depth_ft) >= {10, 50, 100, 200, 300}
    assert (cnt["index"] == (cnt.depth_ft % 50 == 0)).all()
    assert np.allclose(cnt.depth_m, cnt.depth_ft * FT, atol=0.2)
    # the 100 ft contour sits where the floor is 30.48 m below the surface: r = 121.9 m from the centre
    from shapely.geometry import Point
    c100 = cnt[cnt.depth_ft == 100].to_crs(26912).geometry.union_all()
    centre = Point(500000 + 400, 4100000 - 400)
    d = c100.distance(centre)
    assert abs(d - (400 - 30.48 * 4)) < 10


def test_lower_pool_dries_the_shallows(bowl, tmp_path):
    spec = {"lake": "Bowl", "source": "test", "url": "", "file": bowl.name}
    hi, _, _ = lakegrid.build_lake(spec, tmp_path, "x", tif=bowl, surface={"elev_m": 1000.0, "how": "t"})
    lo, _, _ = lakegrid.build_lake(spec, tmp_path, "x", tif=bowl, surface={"elev_m": 960.0, "how": "t"})
    a = lambda g: g.to_crs(26912).area.sum()   # noqa: E731
    assert a(lo) < 0.5 * a(hi)
    assert lo.depth_max_ft.max() < hi.depth_max_ft.max() - 100
