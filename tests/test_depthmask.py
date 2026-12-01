"""gisnav.depthmask: the 18 m polygon must hold no point deeper than the cap by the bilinear depth model."""
import numpy as np
import rasterio
import shapely
from rasterio.transform import from_origin

from gisnav import depthmask as D


def _grid(tmp_path):
    # a bank at -5 m with a wall: one deep corner cell (-500 m) and a deep column on the east side
    a = np.full((12, 12), -5, np.int16)
    a[:, 9:] = -800
    a[3, 4] = -500
    a[8, 2] = 3                                     # an islet
    p = tmp_path / "e.tif"
    with rasterio.open(p, "w", driver="GTiff", width=12, height=12, count=1, dtype="int16", crs="EPSG:4326",
                       transform=from_origin(-77.0, 25.0, 0.01, 0.01)) as ds:
        ds.write(a, 1)
    return p


def test_bilinear_at_cell_centre_and_midpoint(tmp_path):
    p = _grid(tmp_path)
    v = D.bilinear(p, np.array([-77.0 + 0.005 + 0.04, -76.91]), np.array([25.0 - 0.035, 24.95]))
    assert v[0] == -500                             # centre of cell (row 3, col 4)
    assert abs(v[1] - (-5 + -800) / 2) < 1e-9        # midway between col 8 and col 9 centres


def test_contour_holds_nothing_deeper_than_cap(tmp_path):
    p = _grid(tmp_path)
    g = D.contour_ge(p, -18.0)
    assert not g.is_empty
    pts = D.random_points(g, 5000, seed=1)
    v = D.bilinear(p, pts[:, 0], pts[:, 1])
    v = v[~np.isnan(v)]
    assert v.min() >= -18.0 - 0.25    # 1/8-cell resampling; a -5 to -800 m step in one cell gives -18.09
    assert g.contains(shapely.Point(-77.0 + 0.025, 25.0 - 0.085))      # the islet cell is inside (>= -18)
    assert not g.contains(shapely.Point(-77.0 + 0.105, 24.94))          # the deep column is outside
