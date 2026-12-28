"""Route-planning graph (O5): noding rules, file format, and shortest paths against an independent solver (scipy)."""
import json

import geopandas as gpd
import numpy as np
import pytest
from pyproj import Transformer
from shapely.geometry import LineString

from gisnav import paths, routing

EPSG = 32617
TO_M = Transformer.from_crs(4326, EPSG, always_xy=True)


def _line(*lonlat):
    return LineString([TO_M.transform(x, y) for x, y in lonlat])


def synthetic():
    """Inside the fixture pack's bbox (-80.3..-80.2, 25.5..25.6)."""
    mid = (-80.27, 25.54)
    rows = [
        # A: OSM trail W-E with a vertex shared by B
        ("geofabrik-osm", 0, "Alpha Trail", (-80.28, 25.54), mid, (-80.26, 25.54)),
        # B: OSM trail north from A's middle vertex
        ("geofabrik-osm", 0, "Bravo Trail", mid, (-80.27, 25.555)),
        # C: agency trail crossing A at -80.265 without a shared vertex: must be cut there
        ("nps-arcgis", 0, "Charlie Trail", (-80.265, 25.535), (-80.265, 25.545)),
        # D: OSM trail whose west end stops about 10 m short of B: joined by a connector
        ("geofabrik-osm", 0, "Delta Trail", (-80.2699, 25.55), (-80.255, 25.55)),
        # E: a road shortcut from A's east end to D's east end (factor 1.5)
        ("geofabrik-osm", 2, None, (-80.26, 25.54), (-80.255, 25.55)),
        # F: a separate network far away
        ("geofabrik-osm", 0, "Foxtrot Trail", (-80.23, 25.58), (-80.22, 25.58)),
    ]
    g = gpd.GeoDataFrame({"src": [r[0] for r in rows], "cls": [r[1] for r in rows], "name": [r[2] for r in rows],
                          "difficulty": [np.nan] * len(rows)},
                         geometry=[_line(*r[3:]) for r in rows], crs=EPSG)
    g.attrs["epsg"] = EPSG
    return g


def ramp_dem(xy):
    """Elevation rises 1 m per 10 m northward: up/down are known exactly."""
    return (xy[:, 1] - TO_M.transform(-80.27, 25.54)[1]) / 10 + 100


@pytest.fixture(scope="module")
def graph():
    return routing.from_lines(synthetic(), ramp_dem, log=lambda m: None)


def decode(j):
    S = j["scale"]
    nodes = np.array(j["nodes"], dtype=np.int64).reshape(-1, 2)
    E = j["edges"]
    out = []
    for e in range(len(E["u"])):
        q = [nodes[E["u"][e]]]
        d = np.array(E["geom"][e], dtype=np.int64).reshape(-1, 2)
        for v in d:
            q.append(q[-1] + v)
        out.append(np.array(q) / S)
    return nodes / S, out


def test_noding_cuts_agency_crossings_and_snaps_near_ends(graph):
    st = graph["stats"]
    assert st["agency_lines"] == 1
    assert st["connectors"] == 1                      # D -> B, about 10 m
    E = graph["edges"]
    conn = [L for L, c in zip(E["len"], E["cls"]) if graph["classes"][c] == "connector"]
    assert len(conn) == 1 and 8 < conn[0] < 12, conn
    # A is split at B's vertex and at C's crossing: 3 pieces; C is split in 2 at the crossing
    names = [graph["names"][i] if i >= 0 else None for i in E["name"]]
    assert names.count("Alpha Trail") == 3 and names.count("Charlie Trail") == 2, names
    assert st["components"] == 2                      # everything joined except Foxtrot


def test_geometry_deltas_end_on_node_v(graph):
    nodes, geoms = decode(graph)
    for e, gm in enumerate(geoms):
        assert np.allclose(gm[-1], nodes[graph["edges"]["v"][e]], atol=1e-9)
        assert len(graph["edges"]["ele"][e]) == len(gm)


def test_elevation_gain_from_dem(graph):
    E = graph["edges"]
    i = [k for k, n in enumerate(E["name"]) if n >= 0 and graph["names"][n] == "Bravo Trail"][0]
    rise = E["len"][i] / 10                            # B runs due north: 1 m per 10 m
    up, down = (E["up"][i], E["down"][i]) if E["ele"][i][-1] > E["ele"][i][0] else (E["down"][i], E["up"][i])
    assert abs(up - rise) < 2.5 and down == 0, (up, down, rise)


def nearest_node(graph, lon, lat):
    nodes, _ = decode(graph)
    return int(np.argmin(np.hypot(nodes[:, 0] - lon, nodes[:, 1] - lat)))


def scipy_shortest(graph, a, b):
    """Cheapest path a -> b by scipy's Dijkstra on the same costs: (cost, physical length in metres)."""
    from scipy.sparse.csgraph import dijkstra
    E = graph["edges"]
    n = len(graph["nodes"]) // 2
    best = {}
    for e, (u, v, L, c) in enumerate(zip(E["u"], E["v"], E["len"], E["cls"])):
        w = L * routing_cost(graph["classes"][c])
        for k in ((u, v), (v, u)):
            if k not in best or w < best[k][0]:
                best[k] = (w, L)
    rows, cols = zip(*best)
    from scipy.sparse import coo_matrix
    m = coo_matrix(([best[k][0] for k in best], (rows, cols)), shape=(n, n)).tocsr()
    d, pred = dijkstra(m, indices=a, return_predecessors=True)
    length, x = 0.0, b
    while x != a:
        length += best[(pred[x], x)][1]
        x = pred[x]
    return float(d[b]), length


def test_shortest_path_prefers_trails_over_the_road(graph):
    a = nearest_node(graph, -80.28, 25.54)
    b = nearest_node(graph, -80.255, 25.55)
    cost, length = scipy_shortest(graph, a, b)
    # via B, the connector and D (all trail) is longer on the ground than A + the road but cheaper
    via_road = sum(L for L, c, n in zip(graph["edges"]["len"], graph["edges"]["cls"], graph["edges"]["name"])
                   if n >= 0 and graph["names"][n] == "Alpha Trail") +         [L for L, c in zip(graph["edges"]["len"], graph["edges"]["cls"]) if graph["classes"][c] == "road"][0]
    assert length > via_road * 0.9 and cost < via_road * 1.25, (cost, length, via_road)


def routing_cost(cls):
    return {"trail": 1.0, "track": 1.15, "road": 1.5, "connector": 1.0, "major": 3.0}[cls]


def test_viewer_cost_table_matches(graph):
    """The JS cost factors (viewer/routing.js COST) are the ones this test's solver uses."""
    js = (paths.REPO / "src" / "gisnav" / "viewer" / "routing.js").read_text(encoding="utf-8")
    for c in graph["classes"]:
        assert f"{c}: {routing_cost(c)}" in js, c


def test_file_is_json_serialisable(graph, tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps(graph, separators=(",", ":")))
    assert json.loads(p.read_text())["version"] == routing.VERSION


@pytest.mark.pack
@pytest.mark.parametrize("region", ["greater-yellowstone", "south-florida", "salish-cascades"])   # salish: 0040
def test_pack_graph_connectivity(region):
    """Built packs: the routing file is listed in the manifest and most of the network is one piece."""
    pk = paths.pack(region)
    f = pk / routing.PATH
    if not f.exists():
        pytest.skip("pack not built")
    m = json.loads((pk / "manifest.json").read_text())
    assert routing.PATH in {x["path"] for x in m["files"]}
    st = json.loads(f.read_text())["stats"]
    assert st["largest_component_km_share"] > 0.8, st


FIXTURE = paths.REPO / "tests" / "fixtures" / "routing-synthetic.json"


def fixture_data():
    """The synthetic graph and scipy's answer, for the browser test (the CI viewer job has no geopandas or scipy)."""
    g = routing.from_lines(synthetic(), ramp_dem, log=lambda m: None)
    a, b = nearest_node(g, -80.28, 25.54), nearest_node(g, -80.255, 25.55)
    return {"graph": g, "from": [-80.28, 25.54], "to": [-80.255, 25.55], "scipy_length_m": scipy_shortest(g, a, b)[1]}


def test_viewer_fixture_is_current():
    """tests/fixtures/routing-synthetic.json equals a fresh build; regenerate with
    python -c "import json, test_routing as t; json.dump(t.fixture_data(), open(t.FIXTURE, 'w'))" (from tests/)."""
    want = json.loads(json.dumps(fixture_data()))
    got = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert got["graph"]["edges"] == want["graph"]["edges"] and got["graph"]["nodes"] == want["graph"]["nodes"]
    assert abs(got["scipy_length_m"] - want["scipy_length_m"]) < 1e-6


# ---------------------------------------------------------------- F1 (Salish trail connectivity, pg-run #313)
# Bridging roads: a dropped public minor road stays only on the shortest chain that joins two pieces of the network.
# Far snap: a loose end joins the nearest line of a *different* piece within far_snap_m, never across water or steep
# ground.

def _gdf(rows, cls=0):
    g = gpd.GeoDataFrame({"src": ["geofabrik-osm"] * len(rows), "cls": [cls] * len(rows),
                          "name": [None] * len(rows), "difficulty": [np.nan] * len(rows)},
                         geometry=[_line(*r) for r in rows], crs=EPSG)
    g.attrs["epsg"] = EPSG
    return g


def test_bridge_roads_keeps_only_the_shortest_chain_between_two_pieces():
    A = _line((-80.30, 25.54), (-80.28, 25.54))                 # big piece
    B = _line((-80.24, 25.54), (-80.235, 25.54))                # small piece about 4 km east
    C = _line((-80.30, 25.60), (-80.29, 25.60))                 # a third piece no road reaches
    cand = [
        _line((-80.28, 25.54), (-80.26, 25.54)),                # 0: chain A -> B, first leg
        _line((-80.26, 25.54), (-80.24, 25.54)),                # 1: chain A -> B, second leg
        _line((-80.26, 25.54), (-80.26, 25.56)),                # 2: spur off the chain, dead end
        _line((-80.28, 25.54), (-80.28, 25.52), (-80.24, 25.52), (-80.24, 25.54)),   # 3: longer chain A -> B
        _line((-80.29, 25.58), (-80.28, 25.58)),                # 4: touches nothing
        _line((-80.30, 25.54), (-80.30, 25.53)),                # 5: touches A only
    ]
    keep = routing.bridge_roads(np.array([A, B, C]), np.array(cand))
    assert keep.tolist() == [0, 1], keep


def test_bridge_roads_needs_two_pieces():
    A = _line((-80.30, 25.54), (-80.28, 25.54))
    cand = [_line((-80.28, 25.54), (-80.26, 25.54))]
    assert routing.bridge_roads(np.array([A]), np.array(cand)).tolist() == []


def _land_gpkg(tmp_path, monkeypatch, region="f1test"):
    """A land-full.gpkg: two track networks 4 km apart, far (> NEAR_TRAIL_M) from the only trail; a public service
    road joins them, a shorter private one too, and a public road elsewhere touches nothing."""
    monkeypatch.setattr(paths, "DATA", tmp_path)
    f = tmp_path / "work" / region / "land" / "land-full.gpkg"
    f.parent.mkdir(parents=True)
    from shapely.geometry import LineString as LS
    t = gpd.GeoDataFrame({"src": ["geofabrik-osm"], "name": ["Far Trail"], "subclass": ["path"],
                          "difficulty": [np.nan], "access": [None], "foot": [None]},
                         geometry=[LS([(-80.30, 25.70), (-80.29, 25.70)])], crs=4326)
    r = gpd.GeoDataFrame({"src": ["geofabrik-osm"] * 5, "name": [None] * 5,
                          "class": ["track", "track", "service", "service", "minor"],
                          "subclass": ["track", "track", "service", "service", "unclassified"],
                          "access": [None, None, None, "private", None]},
                         geometry=[LS([(-80.30, 25.54), (-80.29, 25.54)]),                    # track network W
                                   LS([(-80.25, 25.54), (-80.24, 25.54)]),                    # track network E
                                   LS([(-80.29, 25.54), (-80.27, 25.545), (-80.25, 25.54)]),  # public, joins
                                   LS([(-80.29, 25.54), (-80.25, 25.54)]),                    # private, shorter
                                   LS([(-80.26, 25.60), (-80.25, 25.60)])],                   # public, alone
                         crs=4326)
    t.to_file(f, layer="trails", driver="GPKG")
    r.to_file(f, layer="transportation", driver="GPKG")
    return region


def test_read_lines_bridge_keeps_the_public_joining_road_only(tmp_path, monkeypatch):
    region = _land_gpkg(tmp_path, monkeypatch)
    off = routing.read_lines(region, bridge=False, log=lambda m: None)
    on = routing.read_lines(region, bridge=True, log=lambda m: None)
    assert (off["cls"] == 2).sum() == 0                         # all three roads are > 500 m from a trail
    assert (on["cls"] == 2).sum() == 1                          # the public joining road; never the private one
    assert ~on["access"].isin(["private", "no"]).any()
    net = routing.from_lines(on, None, log=lambda m: None)
    assert net["stats"]["components"] == 2                     # tracks W + road + tracks E; the far trail


def _far_case():
    """P: a trail W-E. Q ends 35 m south of P (another piece). R ends 35 m north of P (veto target). S: 70 m away.
    T: an L whose end is 35 m from its own other leg (same piece)."""
    dlat = 35 / 111_000
    rows = [
        ((-80.30, 25.54), (-80.28, 25.54)),                                     # 0 P
        ((-80.295, 25.54 - dlat), (-80.295, 25.53)),                            # 1 Q
        ((-80.285, 25.54 + dlat), (-80.285, 25.55)),                            # 2 R
        ((-80.29, 25.54 - 2 * dlat), (-80.29, 25.535)),                         # 3 S (70 m)
        ((-80.25, 25.56), (-80.25, 25.57), (-80.2504, 25.57), (-80.2504, 25.56 + dlat / 3)),  # 4 T
    ]
    return _gdf(rows)


def test_far_snap_joins_only_other_pieces_within_the_limit():
    g = _far_case()
    base = routing.from_lines(g, None, log=lambda m: None)
    far = routing.from_lines(g, None, log=lambda m: None, far_snap_m=50.0)
    assert base["stats"]["components"] == 5
    st = far["stats"]
    assert st["far_connectors"] == 2, st                        # Q and R to P; S too far; T is its own piece
    assert st["components"] == 3, st                            # {P, Q, R}, S, T
    conn = [L for L, c in zip(far["edges"]["len"], far["edges"]["cls"]) if c == 3]
    assert sorted(round(x) for x in conn) == [35, 35], conn


def test_far_snap_veto_water_and_steep():
    g = _far_case()
    north = TO_M.transform(-80.285, 25.54)[1]

    def veto(segs):                                             # R's connector (north of P) is "on water"
        water = np.array([max(s[0][1], s[1][1]) > north + 1 for s in segs])
        return water, np.zeros(len(segs), bool)
    st = routing.from_lines(g, None, log=lambda m: None, far_snap_m=50.0, veto=veto)["stats"]
    assert st["far_connectors"] == 1 and st["far_vetoed_water"] == 1 and st["components"] == 4, st

    def veto_steep(segs):
        return np.zeros(len(segs), bool), np.ones(len(segs), bool)
    st = routing.from_lines(g, None, log=lambda m: None, far_snap_m=50.0, veto=veto_steep)["stats"]
    assert st["far_connectors"] == 0 and st["far_vetoed_steep"] == 2 and st["components"] == 5, st


def test_water_veto_reads_the_mask(tmp_path, monkeypatch):
    """More than WATER_VETO_M on mask water refuses the connector; a shore clip of a metre or two does not."""
    from shapely.geometry import box
    region = "f1water"
    monkeypatch.setattr(paths, "DATA", tmp_path)
    f = paths.mask_gpkg(region)
    f.parent.mkdir(parents=True)
    x0, y0 = TO_M.transform(-80.27, 25.54)
    lake = gpd.GeoDataFrame(geometry=[box(x0, y0, x0 + 100, y0 + 100)], crs=EPSG).to_crs(4326)
    lake.to_file(f, layer="inland_water", driver="GPKG")
    water = routing._water_veto(region, EPSG, log=lambda m: None)
    segs = [np.array([[x0 - 20, y0 + 50], [x0 + 20, y0 + 50]]),     # 20 m on the lake
            np.array([[x0 - 40, y0 + 50], [x0 + 2, y0 + 50]]),      # 2 m on it
            np.array([[x0 - 50, y0 - 10], [x0 - 10, y0 - 10]])]     # dry
    assert water(segs).tolist() == [True, False, False]


def test_steep_veto_reads_the_slope_grid(tmp_path, monkeypatch):
    """Slope on the slope layer's grid (Horn, dem_z14): a 40 deg face refuses, a 20 deg one does not."""
    import math

    import rasterio
    from rasterio.transform import from_origin
    region = "f1steep"
    monkeypatch.setattr(paths, "DATA", tmp_path)
    d = tmp_path / "work" / region / "terrain"
    d.mkdir(parents=True)
    to3857 = Transformer.from_crs(4326, 3857, always_xy=True)
    cell = 9.554628535647035
    mx, my = to3857.transform(-80.28, 25.55)
    n = 400
    ground = cell * math.cos(math.radians(25.54))
    cols = np.arange(n)
    dem = np.zeros((n, n), np.float32)
    half = n // 2                                   # west half 20 deg, east half 40 deg (rising eastward)
    west = cols[:half] * ground * math.tan(math.radians(20))
    east = west[-1] + (cols[half:] - half + 1) * ground * math.tan(math.radians(40))
    dem[:] = np.r_[west, east][None, :]
    with rasterio.open(d / f"dem_z{routing.SLOPE_ZOOM}.tif", "w", driver="GTiff", width=n, height=n, count=1,
                       dtype="float32", crs="EPSG:3857", transform=from_origin(mx, my, cell, cell),
                       nodata=-9999.0) as ds:
        ds.write(dem, 1)
    steep = routing._steep_veto(region, EPSG, log=lambda m: None)
    to_m = Transformer.from_crs(3857, EPSG, always_xy=True)

    def seg(c0, c1, r=200):
        a = to_m.transform(mx + (c0 + 0.5) * cell, my - (r + 0.5) * cell)
        b = to_m.transform(mx + (c1 + 0.5) * cell, my - (r + 0.5) * cell)
        return np.array([a, b])
    assert steep([seg(50, 54), seg(300, 304)]).tolist() == [False, True]


def test_salish_has_f1_and_the_other_regions_do_not():
    assert routing.options("salish-cascades") == {"bridge_roads": True, "far_snap_m": 50.0}
    for r in ("greater-yellowstone", "south-florida", "bahamas"):
        assert routing.options(r) == {"bridge_roads": False, "far_snap_m": None}


def test_a_road_cut_at_its_dates_is_one_road_again():
    """Land use cuts a road where its dates change (id~1). Piece by piece, the far one would fail the near-a-trail rule."""
    import geopandas as gpd
    from shapely.geometry import LineString

    from gisnav import routing
    g = gpd.GeoDataFrame({"id": ["a", "a~2", "b"], "src": "osm", "name": ["Eagle Creek Road"] * 2 + [None], "access": None, "cls": 2},
                         geometry=[LineString([(0, 0), (1, 0)]), LineString([(1, 0), (2, 0)]), LineString([(5, 5), (6, 6)])], crs=32612)
    out = routing.rejoin(g)
    assert "id" not in out and sorted(out.length.round(3)) == [1.414, 2.0]
    assert set(out.geom_type) == {"LineString"}
    assert len(routing.rejoin(g.iloc[[0, 2]])) == 2
