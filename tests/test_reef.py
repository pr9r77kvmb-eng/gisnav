"""gisnav.reef (decision 0055 amendment 2026-12-07, owner: motorboat routes stay inside the Andros reef; delete the
channel data not useful for routing; keep off the drying bank): the outside-the-reef zone and the reef front on a
synthetic coarse grid, the pruning of traced pieces against a small routing raster, the plane of the kept pieces and
the zone plane in the connector tiles. The real Andros zones and the owner's route cases on the built pack are in
tests/test_waterroute_reef_cases.py."""
import gzip
import json
import math

import numpy as np
import pytest

pytest.importorskip("pmtiles")
pytest.importorskip("scipy")

from gisnav import reef  # noqa: E402

T = reef.TILE


# ------------------------------------------------------------------------------------------------ zones
def test_outside_is_the_seaward_side_near_deep_water():
    """A lagoon strip (the reef system) between land (west) and the ocean (east): the outside zone is the water east of
    it near deep water, never the water west of it (behind the island) nor water far from the system."""
    depth = np.full((60, 200), 30, np.uint8)                   # 3 m bank everywhere
    depth[:, :20] = 0                                         # land
    depth[:, 20:40] = 30                                      # creek water behind the reef system, far from deep
    depth[:, 100:] = reef.DEEP_DM                             # the ocean
    depth[:, 80:100] = 120                                    # fore-reef terrace, 12 m
    inside = np.zeros(depth.shape, bool)
    inside[:, 40:80] = True                                   # lagoon and reef flats (the atlas classes)
    lat = 25.0
    out = reef.outside(depth, inside, lat)
    cm = reef.cell_m(lat, reef.ZC)
    assert out[:, 80:100].all()                              # terrace: outside
    band = int(reef.BAND_M // cm)
    assert out[:, 100:80 + band].all() and not out[:, 80 + band + 2:].any()   # the ocean within BAND_M of the system
    assert not out[:, :80].any()                             # creek, lagoon, land: never outside
    box = np.zeros(depth.shape, bool)
    box[:30] = True
    assert not reef.outside(depth, inside, lat, box)[30:].any()   # only inside the area's box


def test_reef_system_leaves_the_fore_reef_out_and_closes_cuts():
    from shapely.geometry import box as sbox
    x0, y0 = (int(v) for v in reef.px(-78.0, 25.0, reef.ZC))
    x0, y0 = x0 - 50, y0 - 50

    def cells(c0, r0, c1, r1):                                 # a polygon over coarse cells [c0, c1) x [r0, r1)
        (lo0, lo1), (la1, la0) = reef.lonlat([x0 + c0, x0 + c1], [y0 + r0, y0 + r1], reef.ZC)
        return sbox(lo0, la0, lo1, la1)
    geoms = [("Shallow Lagoon", cells(10, 10, 40, 60)), ("Shallow Lagoon", cells(41, 10, 60, 60)),   # 1-cell cut at 40
             ("Sheltered Reef Slope", cells(60, 10, 70, 60))]
    m = reef.reef_system(geoms, (100, 100), x0, y0)
    assert m[30, 40] and m[30, 15] and m[30, 55]              # the cut closed
    assert not m[30, 65]                                      # fore-reef class left out


def test_zone_plane_joins_the_connector_tiles():
    c = {(1, 1): np.ones((T, T), np.uint8)[None], (2, 1): np.stack([np.zeros((T, T), np.uint8), np.full((T, T), 13, np.uint8)])}
    z = {(2, 1): np.full((T, T), reef.ZONE_OUT, np.uint8), (3, 1): np.full((T, T), reef.ZONE_BANK, np.uint8),
         (4, 1): np.zeros((T, T), np.uint8)}
    t = reef.add_zone_plane(c, z)
    assert t[(1, 1)].shape == (1, T, T)                       # untouched tile: its planes byte for byte
    assert t[(2, 1)].shape == (3, T, T) and (t[(2, 1)][1] == 13).all() and (t[(2, 1)][2] == 1).all()
    assert t[(3, 1)].shape == (3, T, T) and not t[(3, 1)][:2].any() and (t[(3, 1)][2] == 2).all()
    assert (4, 1) not in t


def test_curated_drying_bank_is_the_joulter_bank():
    """The owner's photo 4: the bank north and west of the Joulter Cays (25.2-25.37 N, 78.27-78.07 W)."""
    (g,) = reef.bank_polygons("bahamas")
    w, s, e, n = g.bounds
    assert -78.30 < w < -78.24 and -78.09 < e < -78.05 and 25.19 < s < 25.22 and 25.35 < n < 25.38
    assert g.is_valid and g.contains(g.representative_point())
    from shapely.geometry import Point
    assert g.contains(Point(-78.17, 25.30)) and not g.contains(Point(-78.0312967, 25.1823015))   # Morgan's Bluff out
    assert reef.bank_polygons("salish-cascades") == []


# ------------------------------------------------------------------------------------------------ pruning
LON0, LAT0 = -78.0, 25.0


def _raster(tmp_path, deep=(), channel=(), base=20, lines=(), disc=3):
    """A z14 routing raster (3 x 3 tiles round LON0, LAT0): `base` dm everywhere, 60 dm at the `deep` lon/lat points (a
    disc of `disc` cells), `lines` [((lon, lat), (lon, lat), dm)] burned 3 cells wide, plane 4 (cells to a known channel)
    0 at the `channel` points, else 255."""
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    x, y = (int(v) for v in reef.px(LON0, LAT0, reef.ZF))
    tx0, ty0 = (x >> 8) - 1, (y >> 8) - 1
    a = np.zeros((5, 3 * T, 3 * T), np.uint8)
    a[0] = base
    a[4] = 255
    cell = lambda lon, lat: [int(c) - o * T for c, o in zip(reef.px(lon, lat, reef.ZF), (tx0, ty0))]
    for p, q, v in lines:
        (c0, r0), (c1, r1) = cell(*p), cell(*q)
        for t in np.linspace(0, 1, 4 * max(abs(c1 - c0), abs(r1 - r0), 1)):
            c, r = round(c0 + (c1 - c0) * t), round(r0 + (r1 - r0) * t)
            a[0, r - 1:r + 2, c - 1:c + 2] = v
    rr, cc = np.ogrid[:3 * T, :3 * T]
    for lon, lat in deep:
        cx, cy = cell(lon, lat)
        a[0][(rr - cy) ** 2 + (cc - cx) ** 2 <= disc * disc] = 60
    for lon, lat in channel:
        cx, cy = cell(lon, lat)
        a[4, cy - 3:cy + 4, cx - 3:cx + 4] = 0
    f = tmp_path / "depth.pmtiles"
    with f.open("wb") as fh:
        w = Writer(fh)
        for j in range(3):
            for i in range(3):
                t = np.ascontiguousarray(a[:, j * T:(j + 1) * T, i * T:(i + 1) * T])
                w.write_tile(zxy_to_tileid(14, tx0 + i, ty0 + j), gzip.compress(t.tobytes()))
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP, "min_zoom": 14, "max_zoom": 14,
                    "min_lon_e7": 0, "min_lat_e7": 0, "max_lon_e7": 0, "max_lat_e7": 0, "center_zoom": 14,
                    "center_lon_e7": 0, "center_lat_e7": 0}, {})
    return f


def _p(dx0, dy0, dx1, dy1, cls="B", strict=16, line=16, km=0.3):
    """A piece between two points given in metres east / north of LON0, LAT0."""
    k = 111320 * math.cos(math.radians(LAT0))
    c = [[LON0 + dx0 / k, LAT0 + dy0 / 110574], [LON0 + dx1 / k, LAT0 + dy1 / 110574]]
    return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": c},
            "properties": {"cls": cls, "strict_dm": strict, "line_dm": line, "km": km}}


def _m(dx, dy):
    k = 111320 * math.cos(math.radians(LAT0))
    return (LON0 + dx / k, LAT0 + dy / 110574)


def test_prune_keeps_chains_between_places_and_drops_loose_ends(tmp_path):
    """A 10 dm bank with a 20 dm trough along y = 0 into a 60 dm basin (a disc of 350 m round x = 450): pieces at their
    strict level 16 dm (verify #331 finding 2: ends judged at the piece's own level, not at 15 ft)."""
    feats = [_p(-800, 0, -500, 0, "A"),           # 0: starts on a known channel
             _p(-500, 0, -200, 0),                # 1: joined both ends
             _p(-200, 0, 100, 0),                 # 2: ends in the basin (open at 16 dm, > AREA_M2)
             _p(-350, 0, -350, 300),              # 3: spur off piece 1 into the 10 dm bank, loose end: dropped
             _p(-350, 300, -350, 500),            # 4: continues the spur, loose end: dropped (second round)
             _p(1400, 800, 1600, 800),            # 5: alone on the bank: dropped
             _p(-800, -900, 100, -900, line=60),  # 6: deep all along (no slider needs it): dropped
             _p(-800, 0, -800, -300, "C"),        # 7: class C: never routed
             _p(300, -1300, 500, -1300),          # 8: inside the drying bank: dropped
             _p(400, 100, 550, 100),              # 9: in the basin, ends join round it (redundant), no link: dropped
             _p(-900, 300, -900, 1100, line=40)]  # 10: a straight line along a column: a tile seam, dropped
    from shapely.geometry import box
    lo0, la0 = _m(250, -1400)
    lo1, la1 = _m(550, -1200)
    bank = [box(lo0, la0, lo1, la1)]
    cm = reef.cell_m(LAT0, reef.ZF)
    raster = _raster(tmp_path, deep=[_m(450, 0)], disc=int(350 / cm), channel=[_m(-800, 0)], base=10,
                     lines=[(_m(-900, 0), _m(450, 0), 20)])
    kept, rep = reef.prune(feats, raster, None, bank, log=lambda *_: None, jobs=1)
    keep = [feats.index(f) for f in kept]
    assert keep == [0, 1, 2], rep
    d = rep["dropped"]
    assert (d["class_c"], d["drying_bank"], d["deep"], d["seam"], d["loose_end"]) == (1, 1, 1, 1, 3), rep
    assert d["redundant_alone"] == 1 and d["rounds"] == 3
    assert rep["before"]["ab_pieces"] == 10 and rep["after"]["pieces"] == 3


def test_piece_role_at_its_own_level(tmp_path):
    """A trough through a bar is the way through (not redundant) with open ends; the same line in open water is not."""
    cm = reef.cell_m(LAT0, reef.ZF)
    raster = _raster(tmp_path, base=10, deep=[_m(-700, 0), _m(700, 0)], disc=int(300 / cm),
                     lines=[(_m(-700, 0), _m(700, 0), 25)])
    f = reef._Fine(raster)
    line = [_m(-150, 0), _m(150, 0)]
    assert f.role(line, 19) == (False, [True, True])
    assert f.role(line, 31)[1] == [False, False]                  # at 10 ft no water joins it
    assert f.role([_m(-700, 100), _m(-600, 100)], 19)[0]          # inside the basin: redundant
    f.close()


def test_prune_counts_a_poi_as_an_end(tmp_path):
    pack = tmp_path / "pack"
    (pack / "search").mkdir(parents=True)
    lon, lat = _m(500, 300)
    (pack / "search" / "names.json").write_text(json.dumps(
        {"version": 1, "kinds": [["place", "Place"], ["peak", "Peak"]], "names": [["Town", 0, lon, lat], ["Hill", 1, *_m(-900, 0)]]}))
    feats = [_p(-800, 0, -500, 0), _p(-500, 0, 400, 300)]
    raster = _raster(tmp_path)
    kept, rep = reef.prune(feats, raster, pack, [], log=lambda *_: None)
    assert kept == [] and rep["pois"] == 1                   # a peak is no POI; the west end joins nothing
    feats = [_p(-400, 0, 400, 300), _p(400, 300, 500, 300)]    # every end within 1 km of the town
    kept, _ = reef.prune(feats, raster, pack, [], log=lambda *_: None)
    assert len(kept) == 2


def test_plane_of_kept_pieces_is_a_four_connected_chain():
    f = _p(-2000, -1500, 2500, 1800, strict=19)
    t = reef.plane_of([f, _p(0, 0, 300, 0, strict=13)])
    cells = sorted((k[1] * T + r, k[0] * T + c) for k, a in t.items() for r, c in zip(*np.nonzero(a)))
    assert all(v in (13, 19) for k, a in t.items() for v in a[a > 0])
    s = set(cells)
    # every cell of the long piece has a 4-neighbour in the plane (a chain, no diagonal gaps)
    for r, c in s:
        assert {(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)} & s
