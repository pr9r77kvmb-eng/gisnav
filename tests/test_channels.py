"""Decision 0047: the Channels layer and the router's channel plane (gisnav.channels), the dredged-area rule of the
depth raster (gisnav.waterroute), and the channel term of the router (viewer/waterrouting.js) on synthetic tiles."""
import base64
import gzip
import json
import mimetypes
import os

import geopandas as gpd
import numpy as np
import pyogrio
import pytest
import shapely
from shapely.geometry import Point, box

from gisnav import channels as CH
from gisnav import paths
from gisnav import style as S
from gisnav import waterroute as W

DEEP = 100


# ---------------------------------------------------------------- planes

def test_fine_plane_distance_and_cap():
    pad = CH.NEAR_F + 1
    m = np.zeros((256 + 2 * pad, 256 + 2 * pad), bool)
    m[pad + 100, pad + 50:pad + 60] = True
    p = CH.fine_plane(m, pad)
    assert p.shape == (256, 256)
    assert p[100, 55] == 0 and p[101, 55] == 1 and p[103, 55] == 3
    assert p[100 + 70, 55] == CH.NEAR_F                     # capped
    assert CH.fine_plane(np.zeros_like(m), pad).min() == CH.NEAR_F


def test_coarse_plane_from_fine():
    f = np.full((256, 256), CH.NEAR_F, np.uint8)
    f[0:8, 0:8] = 0                                         # block (0, 0) of z11 tile (0, 0) holds a channel cell
    f[0:8, 16:24] = 20                                      # block (0, 2): nearest channel cell 20 fine cells away
    c = CH.coarse_plane({(0, 0): f}, 0, 0)
    assert c[0, 0] == 0 and c[0, 2] == 2 and c[5, 5] == CH.NEAR_C
    assert CH.coarse_plane({(0, 0): np.full((256, 256), CH.NEAR_F, np.uint8)}, 0, 0) is None


def test_pad_planes_keeps_bottom_and_defaults_the_rest():
    n = 65536
    two = bytes([5]) * n + bytes([4]) * n
    p14, p11 = CH._pad_planes(two, 14), CH._pad_planes(two, 11)
    assert len(p14) == 4 * n and p14[2 * n] == 7 and p14[3 * n] == 0   # no hard bottom (0044 code 7)
    assert p11[2 * n] == 0 and p11[3 * n] == 0
    three = two + bytes([2]) * n
    assert CH._pad_planes(three, 14)[2 * n] == 2                       # an existing bottom plane is kept


def test_routed_geoms_buffer_tracks_and_skip_positions():
    lon, lat = -80.3, 25.5
    g = gpd.GeoDataFrame({"kind": ["track", "position", "dredged"]},
                         geometry=[shapely.LineString([(lon, lat), (lon + 0.01, lat)]), Point(lon, lat),
                                   box(lon, lat, lon + 0.001, lat + 0.001)], crs=4326)
    out = CH.routed_geoms(g)
    assert len(out) == 2
    width_m = (out[0].bounds[3] - out[0].bounds[1]) * np.cos(np.radians(lat))
    assert width_m == pytest.approx(2 * CH.TRACK_M, rel=0.02)


def test_gates_pair_marks_across_a_channel_only(tmp_path):
    lon, lat = -80.3, 25.5
    p = tmp_path / "full.gpkg"
    d = 0.0012                                               # about 120 m
    marks = gpd.GeoDataFrame({"catlam": ["1", "2", "1", "2"], "band": [5] * 4},
                             geometry=[Point(lon, lat), Point(lon + d, lat),                    # across the fairway
                                       Point(lon + 0.05, lat), Point(lon + 0.05 + d, lat)],     # no channel there
                             crs=4326)
    pyogrio.write_dataframe(marks, p, layer="bcnlat")
    fw = box(lon + 0.0004, lat - 0.01, lon + 0.0008, lat + 0.01)
    rows = CH.gate_rows(p, (lon - 0.1, lat - 0.1, lon + 0.1, lat + 0.1), [fw])
    assert len(rows) == 1 and rows[0]["kind"] == "gate" and rows[0]["source"] == "noaa-enc"
    assert rows[0]["geometry"].intersects(fw)


# ---------------------------------------------------------------- dredged-area rule of the depth raster

def test_narrow_dredged_channel_stays_open_at_its_depth(tmp_path):
    """A 7 ft dredged channel 3 cells wide through 0 ft water: all-touched, shoalest-wins alone leaves about one cell
    open, and none where it bends; by cell centre every cell inside reads 7 ft, the banks still 0 ft."""
    lon0, lat0 = -80.2, 25.5
    d = 0.02
    cov = box(lon0 - d, lat0 - d, lon0 + d, lat0 + d)
    cw = 3 * 8.7 / 111320 / np.cos(np.radians(lat0))         # 3 cells, in degrees of longitude
    ch = box(lon0, lat0 - 0.01, lon0 + cw, lat0 + 0.01)
    p = tmp_path / "full.gpkg"
    for k, g in {"m_covr": gpd.GeoDataFrame({"band": [5]}, geometry=[cov], crs=4326),
                 "depare": gpd.GeoDataFrame({"drval1_m": [0.0]}, geometry=[cov.difference(ch)], crs=4326),
                 "drgare": gpd.GeoDataFrame({"drval1_m": [2.1]}, geometry=[ch], crs=4326)}.items():
        pyogrio.write_dataframe(g, p, layer=k)
    out = tmp_path / "d.pmtiles"
    W.build(p, list(cov.bounds), out, log=lambda *_: None)
    r = W.Raster(out)
    gx0, gy = W.global_cell(lon0, lat0, 14)
    gx1, _ = W.global_cell(lon0 + cw, lat0, 14)
    inside = [x for x in range(gx0 - 2, gx1 + 3)
              if ch.contains(Point(*W.cell_lonlat(x + 0.5, gy + 0.5, 14)))]
    vals = [r.cell(*W.cell_lonlat(x + 0.5, gy + 0.5, 14))[0] for x in range(gx0 - 2, gx1 + 3)]
    r.close()
    assert len(inside) >= 2
    seven = W.enc_ft(7)
    assert sum(v == seven for v in vals) == len(inside)       # exactly the cells whose centre is in the channel
    assert all(v in (seven, 1) for v in vals)                 # the rest stays charted 0 ft


def test_dredged_area_never_opens_a_drying_cell(tmp_path):
    """A drying depth area charted across part of a dredged channel (overlapping cells, or a band edge) keeps its
    cells closed: the DRGARE rule deepens water cells only."""
    lon0, lat0 = -80.2, 25.5
    d = 0.02
    cov = box(lon0 - d, lat0 - d, lon0 + d, lat0 + d)
    ch = box(lon0, lat0 - 0.01, lon0 + 0.002, lat0 + 0.01)
    dry = box(lon0 - 0.001, lat0 + 0.005, lon0 + 0.003, lat0 + 0.01)
    p = tmp_path / "full.gpkg"
    for k, g in {"m_covr": gpd.GeoDataFrame({"band": [5]}, geometry=[cov], crs=4326),
                 "depare": gpd.GeoDataFrame({"drval1_m": [0.0, -0.5]}, geometry=[cov.difference(ch), dry], crs=4326),
                 "drgare": gpd.GeoDataFrame({"drval1_m": [2.1]}, geometry=[ch], crs=4326)}.items():
        pyogrio.write_dataframe(g, p, layer=k)
    out = tmp_path / "d.pmtiles"
    W.build(p, list(cov.bounds), out, log=lambda *_: None)
    r = W.Raster(out)
    wet, dried = r.cell(lon0 + 0.001, lat0 - 0.005)[0], r.cell(lon0 + 0.001, lat0 + 0.0075)[0]
    r.close()
    assert wet == W.enc_ft(7)
    assert dried == W.LAND


# ---------------------------------------------------------------- routing raster and shipping

def _depth_archive(path, tiles):
    from pmtiles.tile import Compression, TileType, zxy_to_tileid
    from pmtiles.writer import Writer
    with path.open("wb") as fh:
        w = Writer(fh)
        for (z, x, y), raw in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(z, x, y), gzip.compress(raw, mtime=0))
        w.finalize({"tile_type": TileType.UNKNOWN, "tile_compression": Compression.GZIP, "min_zoom": 11,
                    "max_zoom": 14, "min_lon_e7": -810000000, "min_lat_e7": 250000000, "max_lon_e7": -800000000,
                    "max_lat_e7": 260000000, "center_zoom": 11, "center_lon_e7": -805000000,
                    "center_lat_e7": 255000000}, {"name": "test", "format": W.FORMAT})


def test_routing_build_adds_plane_4_near_channels_and_ship_takes_it(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    region = "south-florida"
    lon, lat = -80.3, 25.5
    gx, gy = W.global_cell(lon, lat, 14)
    tx, ty = gx // 256, gy // 256
    far = (tx + 16, ty)                                      # another z11 tile, no channel near
    two = lambda v: np.full(65536, v, np.uint8).tobytes() + np.full(65536, 4, np.uint8).tobytes()
    tiles = {(14, tx, ty): two(DEEP), (14, *far): two(DEEP), (11, tx >> 3, ty >> 3): two(DEEP),
             (11, far[0] >> 3, far[1] >> 3): two(DEEP)}
    wd = paths.work(region, "waterroute")
    _depth_archive(wd / "depth.pmtiles", tiles)
    (wd / "depth-report.json").write_text(json.dumps({"cells": {}, "non_mllw": []}), encoding="utf-8")
    os.utime(wd / "depth.pmtiles", (1, 1))
    c = W.cell_lonlat(gx + 0.5, gy + 0.5, 14)
    s = 2e-5
    g = gpd.GeoDataFrame([CH._row("dredged", "Test channel", 2.1, "noaa-enc", "official",
                                  box(c[0] - s, c[1] - s, c[0] + s, c[1] + s))], geometry="geometry", crs=4326)
    pyogrio.write_dataframe(g, CH.workdir(region) / "channels.gpkg", layer=CH.SOURCE_LAYER)
    rep = CH.routing_build(region, log=lambda *_: None, jobs=1)
    assert rep["fine_tiles"] == 2 and rep["fine_tiles_with_channels"] == 1 and rep["coarse_tiles_with_channels"] == 1
    out = wd / CH.ROUTING_RASTER
    r = W.Raster(out)
    assert r.cell(lon, lat) == (DEEP, 4)                     # depth and CATZOC unchanged
    t = r.tile(14, tx, ty)
    assert t[2] is not None and int(t[2][gy % 256, gx % 256]) == 7   # bottom plane padded: no hard bottom
    raw = gzip.decompress(r._rd.get(14, tx, ty))
    assert len(raw) == 5 * 65536
    ch = np.frombuffer(raw[4 * 65536:], np.uint8).reshape(256, 256)
    assert ch[gy % 256, gx % 256] == 0 and ch[gy % 256, (gx % 256) + 10] == 10
    assert len(gzip.decompress(r._rd.get(14, *far))) == 2 * 65536    # no plane where no channel is near
    r.close()
    pack = tmp_path / "pack"
    pack.mkdir()
    e = W.ship(region, pack)
    assert (pack / W.PACK_PATH).read_bytes() == out.read_bytes() and e["channels"] == W.CHANNEL_NOTE
    schema = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    import jsonschema
    jsonschema.validate({"depth": e}, schema["properties"]["routing"])
    gp = CH.workdir(region) / "channels.gpkg"
    t = out.stat().st_mtime
    os.utime(gp, (t + 10, t + 10))                           # a rebuilt channel layer: the plane is stale
    with pytest.warns(UserWarning, match="stale"):
        e = W.ship(region, pack)
    assert "channels" not in e and (pack / W.PACK_PATH).read_bytes() == (wd / "depth.pmtiles").read_bytes()
    os.utime(gp, (t - 10, t - 10))
    assert W.ship(region, pack)["channels"] == W.CHANNEL_NOTE
    _depth_archive(wd / "depth.pmtiles", tiles)              # a rebuilt depth raster: the channel raster is stale
    with pytest.warns(UserWarning, match="stale"):
        e = W.ship(region, pack)
    assert "channels" not in e and (pack / W.PACK_PATH).read_bytes() == (wd / "depth.pmtiles").read_bytes()


def test_channels_group_in_the_boating_preset_only():
    st = S.compose("South Florida", "day", {"channels": {}, "marine": {}}, center=[-80.3, 25.5], zoom=8)
    ids = [lyr["id"] for lyr in st["layers"] if lyr.get("source") == "channels"]
    assert {"channels-fill", "channels-track", "channels-gate", "channels-label"} <= set(ids)
    pre = {p["id"]: p["groups"] for p in st["metadata"]["gisnav:presets"]}
    assert "Channels" in pre["boating"] and all("Channels" not in g for k, g in pre.items() if k != "boating")
    night = S.compose("South Florida", "night", {"channels": {}}, center=[-80.3, 25.5], zoom=8)
    fill = next(lyr for lyr in night["layers"] if lyr["id"] == "channels-fill")
    assert fill["paint"]["fill-color"] == "#8a2a8a"
    assert set(CH.ATTRIBUTION) == CH.REGIONS
    assert "National Channel Framework" in CH.ATTRIBUTION["south-florida"]
    assert "OpenStreetMap" in CH.ATTRIBUTION["bahamas"]


# ---------------------------------------------------------------- router channel term (Chromium)

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
TX, TY = 4500, 7000


def _enc(d, chan=None):
    """Fixture tiles: depth d; chan = boolean channel mask (fine) for plane 4, or None for a pack without it."""
    z = np.zeros_like(d)
    c = W.coarse_from_fine({(TX, TY): d}, TX >> 3, TY >> 3)
    e = lambda *a: base64.b64encode(b"".join(x.tobytes() for x in a)).decode()
    if chan is None:
        return {f"14/{TX}/{TY}": e(d, z), f"11/{TX >> 3}/{TY >> 3}": e(c, z)}
    pad = CH.NEAR_F + 1
    m = np.zeros((256 + 2 * pad, 256 + 2 * pad), bool)
    m[pad:pad + 256, pad:pad + 256] = chan
    f = CH.fine_plane(m, pad)
    cp = CH.coarse_plane({(TX, TY): f}, TX >> 3, TY >> 3)
    seven = np.full_like(d, 7)
    return {f"14/{TX}/{TY}": e(d, z, seven, z, f), f"11/{TX >> 3}/{TY >> 3}": e(c, z, z, z, cp)}


def _ll(row, col):
    return list(W.cell_lonlat(TX * W.TILE + col + 0.5, TY * W.TILE + row + 0.5, W.Z_FINE))


PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
const dec = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
window.run = async (tiles, a, b, d, opt) => {
  const depth = new WR.Depth(async (z, x, y) => (tiles[`${z}/${x}/${y}`] ? dec(tiles[`${z}/${x}/${y}`]) : null));
  const r = await WR.routeLeg(depth, a, b, d, opt);
  const nd = WR.need(d);
  const deep = (x, y) => { const v = depth.v(14, x, y); return v !== 255 && v >= nd; };
  const water = (x, y) => { const v = depth.v(14, x, y); return v !== 255 && v >= 1; };
  const cell = ([lon, lat]) => WR.globalCell(lon, lat, 14);
  const bad = [], touched = [];
  for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++) {
    if (!WR.clear(p.shallow ? water : deep, cell(p.coords[i - 1]), cell(p.coords[i]))) bad.push([p.shallow, i]);
    WR.walk((x, y) => { touched.push([y - __TY__ * 256, x - __TX__ * 256]); return true; }, cell(p.coords[i - 1]), cell(p.coords[i]));
  }
  return { found: !!r.coords, coords: r.coords, fallback: !!r.stats.fallback, bad, touched,
           km: r.coords ? WR.lineKm(r.coords) : 0, shallow_km: r.shallow_km };
};
window.ready = true;
</script></body></html>""".replace("__TX__", str(TX)).replace("__TY__", str(TY))


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://wrc.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://wrc.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://wrc.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg, errors
        br.close()


def _run(page, d, a, b, dft, opt=None, chan=None):
    pg, errors = page
    r = pg.evaluate("([t, a, b, d, o]) => window.run(t, a, b, d, o)", [_enc(d, chan), a, b, dft, opt or {}])
    assert errors == []
    return r


def _bay(v_open=DEEP):
    """One open bay (rows 60-200, cols 10-246) at v_open; a marked channel 6 cells wide (rows 150-155), 10-16 cells
    south of the straight line between the ends (row 140)."""
    d = np.zeros((W.TILE, W.TILE), np.uint8)
    d[60:200, 10:246] = v_open
    chan = np.zeros((W.TILE, W.TILE), bool)
    chan[150:156, 20:236] = True
    return d, chan, _ll(140, 24), _ll(140, 232)


def test_pack_without_the_plane_routes_as_before(page):
    d, chan, a, b = _bay()
    base = _run(page, d, a, b, 4, {"channels": False})
    for opt, ch in (({}, None), ({"channels": False}, chan)):
        assert _run(page, d, a, b, 4, opt, ch)["coords"] == base["coords"]


def test_route_follows_a_nearby_channel(page):
    """Open water both sides; the channel lies 10-16 cells (90-140 m) off the straight line. With the plane the route
    runs in the channel; without it, straight."""
    d, chan, a, b = _bay()
    old = _run(page, d, a, b, 4, {}, None)
    new = _run(page, d, a, b, 4, {}, chan)
    for r in (old, new):
        assert r["found"] and not r["fallback"] and r["bad"] == []
    mid = lambda r: [row for row, col in r["touched"] if 60 <= col <= 196]
    assert all(row < 150 for row in mid(old))
    inside = [150 <= row < 156 for row in mid(new)]
    assert sum(inside) >= 0.95 * len(inside)
    assert new["km"] <= 1.1 * old["km"]


def test_least_shallow_route_follows_the_channel_too(page):
    """Everything charted shallower than the slider (3 ft at 4 ft): the channel term still holds the route in the
    marked channel (it only prices open cells; what may be routed does not change)."""
    d, chan, a, b = _bay(W.enc_ft(3))
    new = _run(page, d, a, b, 4, {}, chan)
    assert new["found"] and new["fallback"] and new["bad"] == []
    mid = [row for row, col in new["touched"] if 60 <= col <= 196]
    assert sum(150 <= row < 156 for row in mid) >= 0.95 * len(mid)


def test_far_channel_is_left_alone(page):
    """A channel beyond twice the reach (CR) of the term does not move the route."""
    d, _, a, b = _bay()
    chan = np.zeros((W.TILE, W.TILE), bool)
    chan[196:199, 20:236] = True                           # 56 cells (about 490 m) off the line; reach 2 x 32 = 64
    far = _run(page, d, a, b, 4, {"cost": {"a": 0.25, "band": 10, "b": 1, "r": 4, "c": 1, "cr": 16}}, chan)
    base = _run(page, d, a, b, 4, {"channels": False})
    assert far["coords"] == base["coords"]


def test_sources_only_the_channel_layer_brings_validate():
    """usace-ncf and nga-pub147 reach the manifest only through the channel layer, so their entries must carry every
    field the manifest schema requires (the first South Florida 0.1.24 assemble failed on usace-ncf without edition).
    noaa-enc and osm-seamarks are completed by the marine and coast parts when assemble merges the sources."""
    import jsonschema
    schema = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    for sid in ("usace-ncf", "nga-pub147"):
        jsonschema.validate(CH.SOURCES[sid], schema["properties"]["sources"]["items"])


# ---------------------------------------------------------------- offshore passages (owner, 2026-12-04)

def _rhumb_deg(lo1, la1, lo2, la2):
    p1, p2 = np.radians(la1), np.radians(la2)
    dpsi = np.log(np.tan(np.pi / 4 + p2 / 2) / np.tan(np.pi / 4 + p1 / 2))
    return float(np.degrees(np.arctan2(np.radians(lo2 - lo1), dpsi)) % 360)


def test_passages_file_courses_agree_with_the_lines():
    """curated/passages.geojson: each passage's courses are the rhumb bearing of its line (true), its reciprocal, and
    true less the variation (magnetic, west negative); the label says the magnetic courses."""
    feats = json.loads(CH.PASSAGES.read_text(encoding="utf-8"))["features"]
    assert {f["properties"]["name"] for f in feats} >= {"Bakers Haulover Inlet - Bimini",
                                                        "Bakers Haulover Inlet - West End"}
    for f in feats:
        p, c = f["properties"], f["geometry"]["coordinates"]
        assert p["kind"] == "passage"
        brg = _rhumb_deg(*c[0], *c[-1])
        east, west = (brg, (brg + 180) % 360) if 0 < brg < 180 else ((brg + 180) % 360, brg)
        assert abs((p["course_east_true"] - east + 180) % 360 - 180) <= 0.5
        assert abs((p["course_west_true"] - west + 180) % 360 - 180) <= 0.5
        for k in ("east", "west"):
            mag = (p[f"course_{k}_true"] - p["variation_deg"]) % 360
            assert abs((p[f"course_{k}_mag"] - mag + 180) % 360 - 180) <= 1
        assert f"E {p['course_east_mag']:03d}°M" in p["label"] and f"W {p['course_west_mag']:03d}°M" in p["label"]
        assert -9 < p["variation_deg"] < -6                      # WMM2025, Straits of Florida: about 7-8 degrees W


def test_passage_rows_reach_both_packs_whole_and_are_routed(tmp_path):
    line = [[-80.11, 25.899], [-79.316, 25.729]]
    f = {"type": "Feature", "geometry": {"type": "LineString", "coordinates": line},
         "properties": {"id": "p", "kind": "passage", "name": "A - B", "label": "A - B: E 111°M · W 291°M · 44 nm",
                        "course_east_true": 103, "course_east_mag": 111, "course_west_true": 283,
                        "course_west_mag": 291, "distance_nm": 44.1, "variation_deg": -7.7}}
    p = tmp_path / "passages.geojson"
    p.write_text(json.dumps({"type": "FeatureCollection", "features": [f]}), encoding="utf-8")
    sf = CH.passage_rows((-83.15, 24.35, -79.95, 26.35), p)          # South Florida stops at -79.95: the line is whole
    bh = CH.passage_rows((-80.75, 20.8, -72.6, 27.6), p)
    assert len(sf) == len(bh) == 1
    assert sf[0]["geometry"].bounds[2] == pytest.approx(-79.316)
    assert sf[0]["label"].startswith("A - B") and sf[0]["course_west_mag"] == 291 and sf[0]["kind"] == "passage"
    assert CH.passage_rows((-70, 20, -69, 21), p) == []
    g = gpd.GeoDataFrame([{k: v for k, v in sf[0].items() if k != "geometry"}], geometry=[sf[0]["geometry"]], crs=4326)
    out = CH.routed_geoms(g)
    assert len(out) == 1 and out[0].area > 0                     # routed like a track: buffered TRACK_M


def test_passage_style_is_thick_and_labelled():
    frag = json.loads((paths.REPO / "src/gisnav/style/fragments/channels.json").read_text(encoding="utf-8"))
    L = {l["id"]: l for l in frag["layers"]}
    w = L["channels-passage"]["paint"]["line-width"]
    owner_w = L["channels-owner"]["paint"]["line-width"]
    assert w[3::2] == owner_w[3::2] and all(a >= 2 * b for a, b in zip(w[4::2], owner_w[4::2]))   # twice as thick
    assert L["channels-label-passage"]["layout"]["text-field"] == ["get", "label"]
    assert L["channels-passage"]["metadata"]["gisnav:order"] < 900   # under the planned route (plan.raise)


def test_clip_to_box_cuts_all_but_passages():
    import geopandas as gpd
    from shapely.geometry import LineString
    from gisnav.channels import clip_to_box
    g = gpd.GeoDataFrame({"kind": ["ncf", "passage", "track"]},
                         geometry=[LineString([(0.5, 0.5), (0.5, -1)]), LineString([(0.5, 0.5), (3, 3)]),
                                   LineString([(0.2, 0.2), (0.8, 0.8)])], crs=4326)
    out = clip_to_box(g, [0, 0, 1, 1])
    assert list(out["kind"]) == ["ncf", "passage", "track"]
    assert out.geometry.iloc[0].bounds[1] == 0 and out.geometry.iloc[1].bounds[2] == 3
    assert out.geometry.iloc[2].equals(g.geometry.iloc[2])
