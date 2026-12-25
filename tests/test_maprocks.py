"""Unverified rocks from a military map (decision 0057): which are kept, how they are drawn, and the router's caution."""
import json

import geopandas as gpd
import numpy as np
import pytest
import shapely

from gisnav import maprocks as M
from gisnav import paths, style

CRS = 32618


def test_shallowest_reads_every_cell_within_reach(tmp_path):
    import rasterio
    from rasterio.transform import from_origin
    a = np.full((40, 40), 500, "int16")
    a[20, 22] = 90                                         # 0.9 m, its near edge 10 m east of the point's cell edge
    a[5, 5] = -1                                           # no depth
    with rasterio.open(tmp_path / "t.tif", "w", driver="GTiff", width=40, height=40, count=1, dtype="int16", crs=CRS,
                       transform=from_origin(500000, 2800000, 10, 10)) as d:
        d.write(a, 1)
    p = gpd.GeoSeries([shapely.Point(500205, 2799795), shapely.Point(500175, 2799795), shapely.Point(500300, 2799700), shapely.Point(0, 0)], crs=CRS)
    v = M.shallowest(p, tmp_path, near_m=25)
    assert v[:3].tolist() == [pytest.approx(.9), 5.0, 5.0] and np.isnan(v[3])       # 15 m, 45 m away, clear, off the grid
    assert M.shallowest(p, tmp_path, near_m=5)[0] == 5.0


def test_shallowest_reads_up_to_the_edge_of_a_tile(tmp_path):
    import rasterio
    from rasterio.transform import from_origin
    a = np.full((40, 40), 500, "int16")
    a[0, 0] = 110
    with rasterio.open(tmp_path / "t.tif", "w", driver="GTiff", width=40, height=40, count=1, dtype="int16", crs=CRS,
                       transform=from_origin(500000, 2800000, 10, 10)) as d:
        d.write(a, 1)
    p = gpd.GeoSeries([shapely.Point(500015, 2799995), shapely.Point(499990, 2799995), shapely.Point(499900, 2799995)], crs=CRS)
    v = M.shallowest(p, tmp_path, near_m=25)
    assert v[:2].tolist() == [pytest.approx(1.1)] * 2 and np.isnan(v[2])               # inside, just outside, far outside


def test_a_grid_past_the_mask_is_not_a_drawn_depth(tmp_path):
    gpd.GeoDataFrame({"b": [1]}, geometry=[shapely.box(500000, 2800000, 500100, 2800100)], crs=CRS).to_crs(4326).to_file(tmp_path / "s.gpkg", layer="sdb_area")
    p = gpd.GeoSeries([shapely.Point(500050, 2800050), shapely.Point(500120, 2800050), shapely.Point(500130, 2800050)], crs=CRS)
    assert M.drawn(p, [tmp_path / "s.gpkg"]).tolist() == [True, True, False]


def test_select():
    def P(x):
        return shapely.Point(x, 0)
    r = gpd.GeoDataFrame({"depth_m": [3, 3, 1.5, np.nan, 3, 3, 3, 4.0]}, geometry=[P(0), P(20), P(1000), P(2000), P(3000), P(4000), P(5000), P(6000)], crs=CRS)
    land = [shapely.box(-10, -10, 0, 10)]
    g, n = M.select(r, land, [P(3099)], [P(4101)], [shapely.box(5024, -5, 5100, 5)])
    assert g.geometry.x.tolist() == [4000, 6000]           # 101 m from an OSM rock stays; within 25 m of land goes
    assert n["off_land"] == 6 and n["map_shows_over_2_m"] == 4 and n["kept"] == 2
    assert n["drawn_already"] == {"chart": 1, "osm_rock_or_wreck": 0, "osm_reef": 1}


def test_style_sets_them_apart():
    st = style.compose("x", "day", {M.LAYER: {"vector_layers": [M.SOURCE_LAYER]}})
    lyr = {x["id"]: x for x in st["layers"]}
    rock, lab = lyr["marine-map-rocks"], lyr["marine-map-rocks-label"]
    assert rock["layout"]["icon-image"] == "marine-rock-unverified" and rock["metadata"]["gisnav:group"] == "Hazards"
    assert "minzoom" not in rock and rock["layout"]["icon-allow-overlap"] is True              # a hazard: every zoom
    assert "rock? " in json.dumps(lab["layout"]["text-field"])
    assert "UK MOD Crown copyright 2015" in st["sources"][M.LAYER]["attribution"]


def test_ship(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    pack = tmp_path / "pack"
    assert M.ship("r", pack) is None
    (paths.work("r", M.LAYER) / M.ROUTE_FILE).write_text(json.dumps({"source": M.SOURCE_ID, "near_m": 25, "rocks": [[-77, 25]]}))
    e = M.ship("r", pack)
    assert e["rocks"] == 1 and (pack / e["file"]).exists()
    schema = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    import jsonschema
    jsonschema.validate(e, schema["properties"]["routing"]["properties"]["rocks"])


# ---------------------------------------------------------------- the router

pytest.importorskip("playwright.sync_api")
from test_waterrouting_js import EAST, WEST, _ll, _tiles, page  # noqa: E402,F401

RUN = """async ([tiles, a, b, d, rocks, opt]) => {
  const dec = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)), WR = window.WR;
  const depth = new WR.Depth(async (z, x, y) => (tiles[`${z}/${x}/${y}`] ? dec(tiles[`${z}/${x}/${y}`]) : null));
  if (rocks === 'fail') depth.rocks(Promise.reject(new Error('no file'))); else if (rocks !== undefined) depth.rocks(rocks);
  const r = await WR.routeLeg(depth, a, b, d, opt || {});
  return { coords: r.coords, near: r.rocks_near, km: r.coords ? WR.lineKm(r.coords) : 0, shallow: r.shallow_km };
}"""


def _go(page, a, b, rocks, d=4, opt=None):  # noqa: F811
    pg, errors = page
    r = pg.evaluate(RUN, [_tiles(), a, b, d, rocks, opt])
    assert errors == []
    return r


def _clear_m(coords, p):
    k = np.cos(np.radians(p[1])) * 111320
    return shapely.LineString([((x - p[0]) * k, (y - p[1]) * 111320) for x, y in coords]).distance(shapely.Point(0, 0))


A, B, ROCK = _ll(130, 25), _ll(130, 95), _ll(130, 60)


def test_route_keeps_off_a_rock_where_there_is_room(page):  # noqa: F811
    before, after = _go(page, A, B, None), _go(page, A, B, [ROCK])
    assert _clear_m(before["coords"], ROCK) < 5
    assert _clear_m(after["coords"], ROCK) > 35 and after["near"] <= 1
    assert after["km"] < 1.1 * before["km"]


def test_a_rock_never_closes_a_way(page):  # noqa: F811
    mid = _ll(130, 130)                                    # in the only channel, 4 cells wide
    before, after = _go(page, WEST, EAST, None), _go(page, WEST, EAST, [mid])
    assert after["coords"] and after["shallow"] == 0 and after["near"] == 1
    assert after["km"] < 1.02 * before["km"]


@pytest.mark.parametrize("rocks,opt", [(None, None), ([], None), ("fail", None), ([ROCK], {"rocks": False})])
def test_without_rocks_routes_are_unchanged(page, rocks, opt):  # noqa: F811
    r = _go(page, A, B, rocks, opt=opt)
    assert r["coords"] == _go(page, A, B, None)["coords"] and r["near"] == 0
