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
