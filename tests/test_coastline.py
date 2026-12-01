"""gisnav.coastline: land polygons from OSM coastline ways (bahamas mask, decision 0023 PROPOSED)."""
import shapely

from gisnav import coastline as C
from gisnav.coastmask import read_poly


def _ring(x0, y0, x1, y1, ccw=True):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return pts if ccw else pts[::-1]


def test_islands_lagoon_and_islet_in_lagoon():
    # island (CCW) split over two ways, a lagoon inside it (CW), an islet inside the lagoon (CCW), a second island
    big = _ring(0, 0, 10, 10)
    ways = [shapely.LineString(big[:3]), shapely.LineString(big[2:]),
            shapely.LineString(_ring(2, 2, 8, 8, ccw=False)),
            shapely.LineString(_ring(4, 4, 5, 5)),
            shapely.LineString(_ring(20, 0, 21, 1))]
    land, st = C.land_polygons(ways)
    assert st["rings"] == 4 and st["open_chains"] == 0 and st["water_rings"] == 1
    assert land.contains(shapely.Point(1, 1))          # island
    assert not land.contains(shapely.Point(3, 3))      # lagoon
    assert land.contains(shapely.Point(4.5, 4.5))      # islet in the lagoon
    assert land.contains(shapely.Point(20.5, 0.5))     # second island
    assert abs(land.area - (100 - 36 + 1 + 1)) < 1e-9


def test_open_chain_is_reported_not_used():
    ways = [shapely.LineString([(0, 0), (1, 0), (1, 1)]), shapely.LineString(_ring(5, 5, 6, 6))]
    land, st = C.land_polygons(ways)
    assert st["open_chains"] == 1 and abs(land.area - 1) < 1e-9
    land2, st2 = C.land_polygons(ways, close_gap_deg=1.5)
    assert st2["open_chains"] == 0 and land2.area > 1


def test_read_poly_with_hole(tmp_path):
    p = tmp_path / "x.poly"
    p.write_text("x\n1\n 0 0\n 10 0\n 10 10\n 0 10\n 0 0\nEND\n!2\n 2 2\n 3 2\n 3 3\n 2 3\n 2 2\nEND\nEND\n")
    g = read_poly(p)
    assert abs(g.area - 99) < 1e-9
