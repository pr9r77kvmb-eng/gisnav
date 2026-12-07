"""Bank connectors (gisnav.connectors, decision 0054 PROPOSED; owner items 28 and 30): trough paths traced from a
routing raster, never through a cell shallower than their level, joining every hub of a body of open water."""
import gzip
import json

import numpy as np
import pytest

from gisnav import connectors as C

TX, TY = 4500, 7000                      # z14 tiles of the synthetic bank (2 x 2 tiles)


def _bank():
    """512 x 512 fine cells: deep water (100 dm) in the west and east thirds, a bank of 8 dm between, crossed by a
    winding trough of 20 dm (6.5 ft) and, further south, a straight cut of 11 dm. Coral (bottom code 0) on the bank
    north of the trough."""
    d = np.full((512, 512), 8, np.uint8)
    d[:, :150] = 100
    d[:, 362:] = 100
    d[:20, :] = 0                                         # land along the north edge
    for x in range(150, 362):                             # the trough: 24 cells tall, winding
        y = int(200 + 40 * np.sin((x - 150) / 30))
        d[y - 12:y + 12, x] = 20
    d[420:426, 150:362] = 11                              # the cut
    hard = np.full((512, 512), 7, np.uint8)
    hard[60:120, 150:362] = 0
    return d, hard


def _write(path, d, hard):
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    from gisnav import waterroute as W
    tiles = {}
    for j in range(2):
        for i in range(2):
            dp = np.ascontiguousarray(d[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256])
            hp = np.ascontiguousarray(hard[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256])
            z = np.full_like(dp, 7)
            tiles[(14, TX + i, TY + j)] = dp.tobytes() + z.tobytes() + hp.tobytes()
    c = W.coarse_from_fine({(TX + i, TY + j): d[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256]
                            for i in range(2) for j in range(2)}, TX >> 3, TY >> 3)
    tiles[(11, TX >> 3, TY >> 3)] = c.tobytes() + np.zeros_like(c).tobytes()
    with path.open("wb") as fh:
        w = Writer(fh)
        for k, v in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(*k), gzip.compress(v))
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP, "min_zoom": 11, "max_zoom": 14,
                    "min_lon_e7": 0, "min_lat_e7": 0, "max_lon_e7": 0, "max_lat_e7": 0, "center_zoom": 11,
                    "center_lon_e7": 0, "center_lat_e7": 0}, {"name": "test"})


def _bbox():
    (w, n), (e, s) = C.cell_lonlat(TX * 256 + 1, TY * 256 + 1, 14), C.cell_lonlat(TX * 256 + 510, TY * 256 + 510, 14)
    return (w, s, e, n)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("conn")
    d, hard = _bank()
    _write(tmp / "depth.pmtiles", d, hard)
    rep = C.build(tmp / "depth.pmtiles", _bbox(), tmp / "out", spacing_km=0.6, levels=(10, 13, 25), jobs=1,
                  log=lambda *a: None)
    return tmp, rep, d


def test_connectors_never_cross_water_under_their_level(built):
    tmp, rep, d = built
    g = json.loads((tmp / "out" / "connectors.geojson").read_text())
    assert g["features"]
    x0, y0 = TX * 256, TY * 256
    for f in g["features"]:
        L = f["properties"]["level_dm"]
        assert f["properties"]["min_dm"] >= L
        cs = [C.global_cell(lon, lat, 14) for lon, lat in f["geometry"]["coordinates"]]
        for (ax, ay), (bx, by) in zip(cs, cs[1:]):      # the drawn line, sampled densely on the fine grid
            n = max(abs(bx - ax), abs(by - ay), 1) * 2
            for k in range(n + 1):
                x, y = round(ax + (bx - ax) * k / n) - x0, round(ay + (by - ay) * k / n) - y0
                assert d[y, x] >= L, (L, x, y, int(d[y, x]))


def test_trough_joins_the_two_deep_basins_at_its_depth_only(built):
    """At 10 and 13 dm the trough (20 dm) joins west and east; at 25 dm nothing crosses the bank."""
    tmp, rep, d = built
    g = json.loads((tmp / "out" / "connectors.geojson").read_text())
    x0 = TX * 256

    def crosses(L):
        """a chain of connector edges of level L joins a hub west of the bank to one east of it"""
        par = {}

        def find(a):
            while par.setdefault(a, a) != a:
                a = par[a]
            return a
        west, east = set(), set()
        for f in g["features"]:
            if f["properties"]["level_dm"] != L:
                continue
            a, b = f["properties"]["hubs"]
            par[find(a)] = find(b)
            for h, (lon, lat) in ((a, f["geometry"]["coordinates"][0]), (b, f["geometry"]["coordinates"][-1])):
                x = C.global_cell(lon, lat, 14)[0] - x0
                (west if x < 150 else east if x > 362 else set()).add(h)
        return any(find(w) == find(e) for w in west for e in east)
    assert crosses(10) and crosses(13) and not crosses(25)


def test_router_plane_holds_the_least_depth_per_coarse_cell(built):
    """The z11 plane: 0 off the connectors; on them at least the lowest level (10) and never more than the deepest
    fine cell of the block; over the bank only the trough's value 20 (13 <= v <= 20) or the cut's 11."""
    tmp, rep, d = built
    from pmtiles.reader import MmapSource, Reader
    with (tmp / "out" / "connectors.pmtiles").open("rb") as fh:
        rd = Reader(MmapSource(fh))
        t = np.frombuffer(gzip.decompress(rd.get(11, TX >> 3, TY >> 3)), np.uint8).reshape(256, 256)
    ox, oy = (TX & 7) * 32, (TY & 7) * 32
    p = t[oy:oy + 64, ox:ox + 64]
    deepest = d.reshape(64, 8, 64, 8).max(axis=(1, 3))
    on = p > 0
    assert on.any()
    assert (p[on] >= 10).all() and (p[on] <= deepest[on]).all()
    bank = on[:, 20:44]                                  # coarse columns 20-43: fine 160-351, inside the bank
    vals = set(np.unique(p[:, 20:44][bank]).tolist())
    assert vals <= {11, 20} and 20 in vals, vals


def test_paths_are_four_connected_for_the_coarse_search():
    """four_connected inserts a side cell at every diagonal step (the deeper one), so consecutive cells share an
    edge; the coarse cells of the path then form a chain the router's coarse search (no corner cutting) can follow."""
    depth = np.array([[30, 10], [20, 30]], np.uint8)
    p = C.four_connected(np.array([[0, 0], [1, 1]]), depth)
    assert p.tolist() == [[0, 0], [1, 0], [1, 1]]
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(p[:-1], p[1:]))


def test_voronoi_joins_every_hub_of_a_water_body():
    """Hubs in one winding body of open water are all joined, however the lattice falls (the hub-pair search that
    preceded this left the Andros east-coast strip apart from the bank); hubs in another body are not joined to them."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    cost = np.full((60, 200), np.inf, np.float32)
    for x in range(200):                                  # a narrow winding strip
        y = int(20 + 12 * np.sin(x / 15))
        cost[y - 1:y + 2, x] = 1.0
    cost[50:58, 10:190] = 1.0                             # a second body, apart
    hubs = np.array([[int(20 + 12 * np.sin(x / 15)), x] for x in range(5, 200, 40)] + [[54, 20], [54, 180]])
    pl = C.voronoi_paths(cost, hubs)
    n = len(hubs)
    m = coo_matrix(([1] * len(pl), ([a for a, b, _ in pl], [b for a, b, _ in pl])), shape=(n, n))
    k, lab = connected_components(m, directed=False)
    assert len(set(lab[:5])) == 1 and lab[5] == lab[6] and lab[5] != lab[0]
    for _, _, p in pl:
        assert np.isfinite(cost[p[:, 0], p[:, 1]]).all()


# ---------------------------------------------------------------- whole region in blocks (item 32, pg-run #304)
def test_hub_lattice_is_global_so_overlapping_blocks_agree():
    """hubs(origin): a window cut from a larger array, given its global origin, puts the same hubs as the whole array
    away from its edges (the lattice and the shallow-bank sampling are laid in global cells)."""
    rng = np.random.default_rng(3)
    depth = rng.integers(5, 40, (400, 500)).astype(np.uint8)
    cost = (1 + rng.random((400, 500))).astype(np.float32)
    chan = np.zeros((400, 500), bool)
    chan[200, :] = True
    full = {tuple(h) for h in C.hubs(cost, depth, 40, chan, 16).tolist()}
    oy, ox = 37, 91
    win = C.hubs(cost[oy:oy + 250, ox:ox + 300], depth[oy:oy + 250, ox:ox + 300], 40, chan[oy:oy + 250, ox:ox + 300],
                 16, origin=(oy, ox))
    inner = lambda y, x: oy + 40 <= y < oy + 210 and ox + 40 <= x < ox + 260
    got = {(y + oy, x + ox) for y, x in win.tolist() if inner(y + oy, x + ox)}
    assert got and got == {h for h in full if inner(*h)}


def test_block_plan_partitions_the_box():
    bb = (-80.75, 20.80, -72.60, 27.60)
    plan = C.block_plan(bb, 1.0, 0.2)
    assert len(plan) == 9 * 7
    area = sum((b["core"][2] - b["core"][0]) * (b["core"][3] - b["core"][1]) for b in plan)
    assert area == pytest.approx((bb[2] - bb[0]) * (bb[3] - bb[1]), rel=1e-5)
    for b in plan:
        assert b["calc"][0] <= b["core"][0] and b["calc"][2] >= b["core"][2]
        assert bb[0] <= b["calc"][0] and b["calc"][2] <= bb[2] and bb[1] <= b["calc"][1] and b["calc"][3] <= bb[3]


@pytest.fixture(scope="module")
def blocks_built(tmp_path_factory):
    """The synthetic bank in 3 x 3 blocks with small margins (each block well under the bank's size)."""
    tmp = tmp_path_factory.mktemp("connb")
    d, hard = _bank()
    _write(tmp / "depth.pmtiles", d, hard)
    bb = _bbox()
    core = (bb[2] - bb[0]) / 3 + 1e-9
    rep = C.build_blocks(tmp / "depth.pmtiles", bb, tmp / "out", core_deg=core, margin_deg=core / 3, workers=2,
                         levels=(10, 13, 25), spacing_km=0.6, log=lambda *a: None)
    return tmp, rep, d


def test_blocks_join_at_their_seams(blocks_built):
    """Built in 9 blocks: the seam check finds one connector network per body of open water at every level, the
    network never runs on water under its level, and the trough still joins the two basins at 10 and 13 dm only."""
    tmp, rep, d = blocks_built
    assert rep["coverage"] == "region" and rep["blocks"]["n"] == 9
    assert rep["seams"]["pass"], rep["seams"]
    for lv in rep["seams"]["levels"]:
        assert lv["cells_on_closed"] == 0 and lv["extra_pieces"] == []
    g = json.loads((tmp / "out" / "connectors.geojson").read_text())
    x0 = TX * 256
    for L, want in ((10, True), (13, True), (25, False)):
        par = {}                                          # lines joined at shared ends (hubs: same cell in every block)

        def find(a):
            while par.setdefault(a, a) != a:
                a = par[a]
            return a
        west, east = set(), set()
        for f in g["features"]:
            if f["properties"]["level_dm"] != L:
                continue
            ends = [tuple(f["geometry"]["coordinates"][i]) for i in (0, -1)]
            par[find(ends[0])] = find(ends[1])
            for e in ends:
                x = C.global_cell(*e, 14)[0] - x0
                (west if x < 150 else east if x > 362 else set()).add(e)
        assert any(find(w) == find(e) for w in west for e in east) == want, L


def test_seam_check_finds_a_cut_network(blocks_built, tmp_path):
    """The check is not vacuous: with every block's path cells removed in a strip across the trough (a network cut
    where the water is not), the trough's body of water at 13 dm holds two network pieces."""
    import shutil
    tmp, rep, d = blocks_built
    bd = tmp_path / "blocks"
    shutil.copytree(tmp / "out" / "blocks", bd)
    plan = json.loads((bd / "plan.json").read_text())["blocks"]
    x0 = TX * 256 // 4                                    # work cells
    for b in plan:
        z = dict(np.load(bd / b["id"] / "cells.npz"))
        cut = (z["gx_13"] - x0 >= 60) & (z["gx_13"] - x0 < 64)
        z["gx_13"], z["gy_13"] = z["gx_13"][~cut], z["gy_13"][~cut]
        np.savez(bd / b["id"] / "cells.npz", **z)
    res = C.seam_check(bd / "raster.pmtiles", _bbox(), bd, plan, (13,), stitch=True, log=lambda *a: None)
    assert not res["pass"] and res["levels"][0]["extra_pieces"] and res["stitched"] >= 1
    # stitched: the pieces joined through water at the level only, and the check passes again
    again = C.seam_check(bd / "raster.pmtiles", _bbox(), bd, plan + [{"id": "stitch"}], (13,), log=lambda *a: None)
    assert again["pass"], again
    z = np.load(bd / "stitch" / "cells.npz")
    xs, ys = z["gx_13"] - x0, z["gy_13"] - TY * 64
    assert len(xs) and (d.reshape(128, 4, 128, 4).min(axis=(1, 3))[ys, xs] >= 13).all()
    ok = C.seam_check(tmp / "out" / "blocks" / "raster.pmtiles", _bbox(), tmp / "out" / "blocks", plan, (13,),
                      log=lambda *a: None)
    assert ok["pass"]


def _stage(tmp_path, monkeypatch, coverage, raster_bytes, staged_sha):
    import hashlib
    monkeypatch.setattr(C.paths, "DATA", tmp_path / "data")
    pack = tmp_path / "pack"
    (pack / "routing").mkdir(parents=True)
    (pack / "routing" / "depth.pmtiles").write_bytes(raster_bytes)
    wd = tmp_path / "data" / "work" / "bahamas" / "connectors"
    wd.mkdir(parents=True)
    (wd / "connectors.pmtiles").write_bytes(b"conn")
    sha = hashlib.sha256(raster_bytes).hexdigest() if staged_sha is None else staged_sha
    (wd / "report.json").write_text(json.dumps({"coverage": coverage, "raster_sha256": sha, "bbox": [0, 0, 1, 1],
                                                "levels_dm": [10]}))
    return pack


def test_ship_copies_the_whole_region_set_of_the_shipped_raster(tmp_path, monkeypatch):
    monkeypatch.delenv("GISNAV_CONNECTORS", raising=False)
    pack = _stage(tmp_path, monkeypatch, "region", b"raster", None)
    e = C.ship("bahamas", pack)
    assert e["file"] == C.PACK_PATH and (pack / C.PACK_PATH).read_bytes() == b"conn"
    assert C.for_pack("bahamas", pack) == pack / C.PACK_PATH


@pytest.mark.parametrize("coverage,sha,why", [("box", None, "box"), ("region", "0" * 64, "traced from raster")])
def test_ship_fails_loudly_on_the_pilot_or_another_raster(tmp_path, monkeypatch, coverage, sha, why):
    """pg-run #260 note 3: neither the pilot box nor connectors of another raster ship, and the assembly stops with
    what to rebuild instead of dropping them silently."""
    monkeypatch.delenv("GISNAV_CONNECTORS", raising=False)
    pack = _stage(tmp_path, monkeypatch, coverage, b"raster", sha)
    (pack / C.PACK_PATH).write_bytes(b"old")
    with pytest.raises(C.ConnectorsStale, match=why) as e:
        C.ship("bahamas", pack)
    assert "connectors blocks" in str(e.value)
    assert not (pack / C.PACK_PATH).exists()
    assert C.for_pack("bahamas", pack) is None


def test_ship_off_on_purpose(tmp_path, monkeypatch):
    pack = _stage(tmp_path, monkeypatch, "box", b"raster", "0" * 64)
    monkeypatch.setenv("GISNAV_CONNECTORS", "off")
    with pytest.warns(UserWarning, match="without bank connectors"):
        assert C.ship("bahamas", pack) is None


@pytest.mark.parametrize("max_cells", [1e9, 2000])
def test_join_keeps_to_water_at_the_level_also_on_a_pooled_grid(max_cells):
    """_join (the seam stitch): a path from one piece to another through cells >= L only, also when the window is
    searched on a min-pooled grid (max_cells small forces f > 1); None where the water does not join."""
    d = np.full((200, 300), 5, np.uint8)
    d[20:60, :] = 40                                       # a deep strip along the top
    d[20:180, 250:290] = 40                                # down the east side
    d[140:180, :] = 40                                     # back along the bottom
    W = 300
    src = np.array([150 * W + 10, 151 * W + 10])
    dst = np.array([30 * W + 10, 199 * W + 299])          # the second one is closed (and outside early windows)
    p = C._join(d, 25, src, dst, W, pad0=20, max_cells=max_cells)
    assert p is not None
    assert (d[p[:, 0], p[:, 1]] >= 25).all()
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(p[:-1], p[1:]))
    assert p[0][0] * W + p[0][1] in src.tolist() and p[-1][0] * W + p[-1][1] in dst.tolist()
    d[100:120, 250:290] = 5                                # cut the east side: no way
    assert C._join(d, 25, src, dst, W, pad0=20, max_cells=max_cells) is None
