"""Decision 0049: depth inside wide chart bands. The owner's hard rule (2026-12-03): published depths win; an
inferred depth only fills a band whose figure is low confidence and stays inside the band's limits. Synthetic data."""
import geopandas as gpd
import numpy as np
import pyogrio
import pytest
from shapely.geometry import Point, box

from gisnav import depthconf as D
from gisnav import waterroute as W


def test_wide_band_rule():
    assert D.is_wide(0, 5.4) and D.is_wide(2.0, 5.0) and D.is_wide(0.0, 9.1)
    assert not D.is_wide(0, 1.8) and not D.is_wide(1.8, 3.6) and not D.is_wide(5.4, 9.1) and not D.is_wide(3.6, 9.1)
    assert not D.is_wide(None, 5.4) and not D.is_wide(-0.8, 5.4)
    # band 0-5.4 m: DRVAL1 reads 0 ft (value 1), DRVAL2 = 18 charted ft, never deeper
    assert D.band_values(0, 5.4) == (1, W.enc_ft(18))
    assert W.enc_ft(18) / 3.048 <= 18.1


def test_owner_values():
    assert D.owner_value({"kind": "channel", "depth_ft_min": 20}) == W.enc_ft(20)
    assert D.owner_value({"kind": "coral-heads", "depth_ft_min": 8, "depth_ft_max": 16}) == W.enc_ft(8)
    assert D.owner_value({"kind": "owner-channel", "depth_ft": 12.5}) == W.enc_ft(12)
    # never from a caution channel, a shifting shoal, drying flats or an undepthed feature
    assert D.owner_value({"kind": "caution-channel", "depth_ft_max_low_tide": 6}) is None
    assert D.owner_value({"kind": "shoal", "depth_ft_typical": 3, "shifting": True}) is None
    assert D.owner_value({"kind": "drying-flats"}) is None
    assert D.owner_value({"kind": "channel"}) is None


def test_fill_rule_property():
    """Random tiles: the fill only raises cells still at their wide band's DRVAL1, never past DRVAL2, a sounding or
    a hazard cap, never in a dredged area, never outside a band."""
    rng = np.random.default_rng(49)
    for _ in range(50):
        lo = np.where(rng.random((256, 256)) < 0.6, 1, 0).astype(np.int16)
        hi = np.where(lo > 0, W.enc_ft(18), 0).astype(np.int16)
        cur = np.where(lo > 0, rng.choice([0, 1, 1, 1, 10], (256, 256)), rng.integers(0, 256, (256, 256))).astype(np.uint8)
        zoc = rng.integers(0, 7, (256, 256)).astype(np.uint8)
        cand = rng.choice([0, 25, 61, 80], (256, 256)).astype(np.int16)
        src = np.where(rng.random((256, 256)) < 0.5, D.CONF_OWNER, D.CONF_SDB).astype(np.uint8)
        cap = np.where(rng.random((256, 256)) < 0.1, rng.integers(0, 40, (256, 256)), 32767).astype(np.int16)
        dredged = rng.random((256, 256)) < 0.05
        nd, nz, up = D.fill(cur, zoc, lo, hi, cand, src, cap, dredged)
        same = ~up
        assert (nd[same] == cur[same]).all() and (nz[same] == zoc[same]).all()
        assert (nd >= cur).all()                                   # never shoaler
        assert not up[lo == 0].any()                               # outside a wide band: untouched
        assert not up[cur != lo].any()                             # a sounding, hazard, land or dredged value: untouched
        assert not up[dredged].any()
        assert (nd[up] <= hi[up]).all() and (nd[up] <= cap[up]).all() and (nd[up] <= cand[up]).all()
        assert set(np.unique(nz[up])) <= {D.CONF_SDB, D.CONF_OWNER}


def _chart(tmp_path, lon0, lat0):
    """A wide band 0-5.4 m (west) beside a narrow 1.8-3.6 m band (east); inside the wide band a sounding of 2.7 m
    (9 ft), an obstruction of 1.2 m (4 ft), a wreck of unknown depth, a dredged area of 3.6 m and a drying patch."""
    d = 0.02
    p = tmp_path / "full.gpkg"
    cov = box(lon0 - d, lat0 - d, lon0 + d, lat0 + d)
    west, east = box(lon0 - d, lat0 - d, lon0, lat0 + d), box(lon0, lat0 - d, lon0 + d, lat0 + d)
    dry = box(lon0 - 0.004, lat0 + 0.012, lon0 - 0.002, lat0 + 0.014)
    lay = {
        "m_covr": gpd.GeoDataFrame({"band": [4]}, geometry=[cov], crs=4326),
        "depare": gpd.GeoDataFrame({"drval1_m": [0.0, 1.8, -0.8], "drval2_m": [5.4, 3.6, 0.0], "band": [4, 4, 4],
                                    "cell": ["US4XX"] * 3},
                                   geometry=[west.difference(dry), east, dry], crs=4326),
        "drgare": gpd.GeoDataFrame({"drval1_m": [3.6]}, geometry=[box(lon0 - 0.012, lat0 - 0.012, lon0 - 0.008,
                                                                      lat0 - 0.008)], crs=4326),
        "wrecks": gpd.GeoDataFrame({"valsou_m": [None], "watlev": ["3"]},
                                   geometry=[Point(lon0 - 0.01, lat0 + 0.005)], crs=4326),
        "obstrn": gpd.GeoDataFrame({"valsou_m": [1.2], "watlev": ["3"]},
                                   geometry=[Point(lon0 - 0.015, lat0 + 0.01)], crs=4326),
        "soundg": gpd.GeoDataFrame({"depth_m": [2.7]}, geometry=[Point(lon0 - 0.005, lat0 - 0.015)], crs=4326),
        "m_qual": gpd.GeoDataFrame({"catzoc": [5]}, geometry=[cov], crs=4326),
    }
    for k, g in lay.items():
        pyogrio.write_dataframe(g, p, layer=k)
    return p, cov


def test_fill_keeps_every_published_figure(tmp_path):
    lon0, lat0 = -79.3, 25.7
    p, cov = _chart(tmp_path, lon0, lat0)
    bbox = list(cov.bounds)
    enc = tmp_path / "d.pmtiles"
    W.build(p, bbox, enc, log=lambda *_: None)
    wb = D.wide_bands(p, bbox)
    assert wb["wide"].tolist() == [True, False, False]
    wide = wb[wb["wide"]].to_crs(3857).reset_index(drop=True)
    other = wb[~wb["wide"]].to_crs(3857).reset_index(drop=True)
    # the owner says 20 ft over the whole patch (more than the band's 18 ft)
    owner = gpd.GeoDataFrame({"v": [W.enc_ft(20)], "id": ["x"]}, geometry=[cov], crs=4326).to_crs(3857)
    inp = W.load_inputs(p, bbox)
    r = W.Raster(enc)
    before, after = {}, {}
    for x, y in W.tiles_for_bbox(W.Z_FINE, bbox):
        t = r.tile(W.Z_FINE, x, y)
        if t is None:
            continue
        dep, zoc = t[0].copy(), t[1].copy()
        before[(x, y)] = dep
        ti = D.tile_inputs(x, y, wide, owner, inp, None, other)
        if ti is None:
            after[(x, y)] = dep
            continue
        lo, hi, cand, src, cap, dredged = ti
        after[(x, y)] = D.fill(dep, zoc, lo, hi, cand, src, cap, dredged)[0]
    r.close()
    assert before

    def at(lon, lat, which):
        gx, gy = W.global_cell(lon, lat, W.Z_FINE)
        return int(which[(gx >> 8, gy >> 8)][gy & 255, gx & 255])

    def nb(lon, lat, which):
        gx, gy = W.global_cell(lon, lat, W.Z_FINE)
        return [int(which[((gx + i) >> 8, (gy + j) >> 8)][(gy + j) & 255, (gx + i) & 255])
                for i in (-1, 0, 1) for j in (-1, 0, 1)]

    v18 = W.enc_ft(18)
    # open water of the wide band: read 0 ft, now the owner's 20 ft held to the band's 18 ft
    assert at(lon0 - 0.015, lat0 - 0.005, before) == 1 and at(lon0 - 0.015, lat0 - 0.005, after) == v18
    # the narrow band (1.8-3.6 m) is a usable published figure: unchanged
    assert at(lon0 + 0.01, lat0, after) == at(lon0 + 0.01, lat0, before) == W.enc_ft(6)
    # the 9 ft sounding caps its cell and its 8 neighbours
    assert max(nb(lon0 - 0.005, lat0 - 0.015, after)) == W.enc_ft(9)
    # a cell on the edge with the narrow band touches it: it read 0 ft (the wide band's floor, shoalest wins); filled,
    # but never deeper than the narrow band's published shoal limit (6 ft) (pg-run #308: no 0 ft wall on the seam)
    gx, gy = W.global_cell(lon0 - 1e-7, lat0 - 0.005, W.Z_FINE)
    lo_e, la_e = W.cell_lonlat(gx + 0.5, gy + 0.5, W.Z_FINE)
    assert at(lo_e, la_e, before) == 1 and at(lo_e, la_e, after) == W.enc_ft(6)
    # the wreck of unknown depth still blocks its cell and the 8 neighbours
    assert nb(lon0 - 0.01, lat0 + 0.005, after) == [W.LAND] * 9
    # the 4 ft obstruction still caps its neighbourhood
    assert max(nb(lon0 - 0.015, lat0 + 0.01, after)) <= W.enc_ft(4)
    # the dredged area keeps its charted 12 ft; the drying patch stays land
    assert at(lon0 - 0.01, lat0 - 0.01, after) == at(lon0 - 0.01, lat0 - 0.01, before) == W.enc_ft(12)
    assert at(lon0 - 0.003, lat0 + 0.013, after) == W.LAND
    for k in before:
        b, a = before[k].astype(int), after[k].astype(int)
        assert (a >= b).all() and (a[a != b] <= v18).all()
        assert ((a == b) | (b == 1)).all()                       # only cells at the band's DRVAL1 value moved


def test_owner_coral_heads_are_hard_bottom_where_the_atlas_has_none(tmp_path):
    import json
    from gisnav import bottom as B
    sq = box(-79.30, 25.70, -79.28, 25.72)
    f = tmp_path / "obs.geojson"
    f.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": sq.__geo_interface__, "properties": {"kind": "coral-heads", "id": "c"}},
        {"type": "Feature", "geometry": box(-79.2, 25.7, -79.19, 25.71).__geo_interface__,
         "properties": {"kind": "shoal", "id": "s"}}]}), encoding="utf-8")
    atlas = gpd.GeoDataFrame({"bottom": ["Rock"]}, geometry=[box(-79.30, 25.70, -79.29, 25.72)], crs=4326)
    own = B.owner_hard(atlas, f)
    assert set(own["bottom"]) == {"Coral/Algae"} and set(own["source"]) == {"owner"}
    u = own.geometry.union_all()
    assert abs(u.area - sq.area / 2) < 1e-9                 # the atlas's own polygon is left as it is
    assert len(B.owner_hard(atlas.iloc[:0], tmp_path / "missing.geojson")) == 0


JS = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as DI from './depthinfo.js';
window.cases = () => {
  const band = DI.bandOf({ drval1_m: 0, drval2_m: 5.4 }), narrow = DI.bandOf({ drval1_m: 1.8, drval2_m: 3.6 });
  return {
    band: [band.d1, band.d2, DI.isWide(band), DI.isWide(narrow), DI.chartedFt(3.6)],
    bandOnly: DI.describe(1, 5, band),
    owner: DI.describe(55, DI.CONF_OWNER, band),
    sdbIn: DI.describe(37, DI.CONF_SDB, band),
    sdbOut: DI.describe(37, 4, null),
    surveyA: DI.describe(37, 1, narrow),
    none: DI.describe(255, 0, null),
    land: DI.describe(0, 5, band),
    html: DI.html(DI.describe(55, DI.CONF_OWNER, band), (s) => String(s)),
    htmlSdb: DI.html(DI.describe(37, DI.CONF_SDB, band), (s) => String(s)),
  };
};
window.ready = true;
</script></body></html>"""


def test_tap_readout_says_depth_source_and_confidence():
    pw = pytest.importorskip("playwright.sync_api")
    import mimetypes
    from gisnav import paths
    viewer = paths.REPO / "src" / "gisnav" / "viewer"
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://di.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=JS, content_type="text/html")
            f = viewer / name
            return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0]) \
                if f.exists() else route.fulfill(status=404)
        pg.route("http://di.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://di.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        r = pg.evaluate("window.cases()")
        br.close()
    assert not errors
    assert r["band"] == [0, 18, True, False, 12]
    assert r["bandOnly"]["confidence"] == "low" and "0 to 18 ft" in r["bandOnly"]["depth"]
    assert "not known" in r["bandOnly"]["source"]
    assert r["owner"]["depth"] == "18 ft" and r["owner"]["confidence"] == "high" and "owner" in r["owner"]["source"]
    assert r["sdbIn"]["depth"] == "12 ft" and r["sdbIn"]["confidence"] == "medium" and "0-18 ft" in r["sdbIn"]["source"]
    assert "no chart" in r["sdbOut"]["source"]
    assert r["surveyA"]["confidence"] == "high" and "A1" in r["surveyA"]["source"]
    assert r["none"] is None and r["land"]["depth"].startswith("none")
    assert "Depth here" in r["html"]
    # 0049 owner direction: the readout names the source; inferred values (satellite) read in orange, published and
    # the owner's own in the usual ink.
    assert [c["inferred"] for c in (r["bandOnly"], r["owner"], r["sdbIn"], r["sdbOut"], r["surveyA"])] ==         [False, False, True, True, False]
    assert r["sdbIn"]["source"].startswith("inferred") and r["sdbOut"]["source"].startswith("inferred")
    assert "#9a3d00" not in r["html"] and 'data-inferred="1"' not in r["html"]
    assert r["htmlSdb"].count("#9a3d00") == 2 and 'data-inferred="1"' in r["htmlSdb"]


def test_filled_raster_is_skipped_when_an_input_is_newer(tmp_path, monkeypatch):
    import os
    from gisnav import paths
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    monkeypatch.setattr(paths, "REPO", tmp_path / "repo")
    wr = paths.work("bahamas", "waterroute")
    wr.mkdir(parents=True, exist_ok=True)
    base, fl = wr / "depth.pmtiles", wr / W.FILLED
    base.write_bytes(b"a")
    fl.write_bytes(b"b")
    os.utime(base, (1000, 1000))
    os.utime(fl, (2000, 2000))
    assert W.depth_source("bahamas")[0] == fl and W.depth_source("bahamas", filled=False)[0] == base
    owner = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
    owner.parent.mkdir(parents=True)
    owner.write_text("{}")
    os.utime(owner, (3000, 3000))                     # the owner changed a line after the fill
    assert W.depth_source("bahamas")[0] == base


# ---------------------------------------------------------------- owner depths over satellite-only water

def test_lift_rule_property():
    """Random tiles: the lift only raises cells with no chart coverage and no published figure, inside a corridor,
    to the owner value; never lowers, never touches land; a no-data cell moves only where speck_ok holds."""
    rng = np.random.default_rng(50)
    for _ in range(50):
        cur = rng.choice([0, 1, 4, 7, 10, 13, 30, 255], (256, 256)).astype(np.uint8)
        zoc = rng.integers(0, 8, (256, 256)).astype(np.uint8)
        enc = np.where(rng.random((256, 256)) < 0.5, 255, cur).astype(np.uint8)
        corr = np.where(rng.random((256, 256)) < 0.4, W.enc_ft(4), 0).astype(np.int16)
        pub = rng.random((256, 256)) < 0.2
        speck = rng.random((256, 256)) < 0.3
        nd, nz, up = D.lift(cur, zoc, enc, corr, pub, speck)
        assert (nd[~up] == cur[~up]).all() and (nz[~up] == zoc[~up]).all()
        assert not up[(enc != 255) | pub | (corr == 0) | (cur == 0)].any()
        assert not up[(cur == 255) & ~speck].any()
        lifted = up & (cur != 255)
        assert (nd[lifted] > cur[lifted]).all()                    # never lowers
        assert (nd[up] == corr[up]).all() and (nz[up] == D.CONF_OWNER).all()


def test_speck_needs_water_at_both_ends_and_a_short_run():
    v = np.full((9, 12), 7, np.uint8)
    v[4, 3] = 255                                   # one-cell speck on the line (row 4, west-east)
    v[4, 6:10] = 255                                # a four-cell run: longer than SPECK_RUN
    v[2, 3] = 255
    v[2, 4] = 0                                     # speck against land on one side
    cand = v == 255
    dirs = np.zeros(v.shape + (2,))
    dirs[..., 0] = 1.0                              # the line runs along the rows
    ok = D.speck_mask(v, cand, dirs, run=3)
    assert ok[4, 3] and not ok[4, 6:10].any() and not ok[2, 3]


def _lift_fixture(tmp_path):
    """West: charted (band 4, DEPARE 1.8-3.6 m). East: no chart coverage, satellite depth 2 ft (value 7, code 7)
    everywhere, with along the owner's 4 ft line (west-east at one cell row): a one-cell no-data speck, a 30-cell
    no-data run (longer than SPECK_RUN), a land polygon over satellite water, a sounding, an obstruction, a depth
    contour, a cell deeper than the owner (30), a not-water cell (0) and a 12-cell no-data gap, 40 cells apart."""
    from pmtiles.reader import MmapSource, Reader, all_tiles
    from pmtiles.tile import zxy_to_tileid
    from pmtiles.writer import Writer
    from shapely.geometry import LineString
    lon0, lat0 = -77.80, 24.74
    gx0, gy0 = W.global_cell(lon0, lat0, W.Z_FINE)
    lat_l = W.cell_lonlat(gx0, gy0 + 0.5, W.Z_FINE)[1]
    ll = lambda gx: W.cell_lonlat(gx + 0.5, gy0 + 0.5, W.Z_FINE)          # noqa: E731
    g = {k: gx0 + 40 * (i + 1) for i, k in enumerate(["speck", "run", "land", "sound", "obst", "cnt", "deep", "dry",
                                                      "gap"])}
    p = tmp_path / "full.gpkg"
    west = box(lon0 - 0.02, lat0 - 0.01, lon0 - 0.0005, lat0 + 0.01)
    lx0, lx1 = W.cell_lonlat(g["land"] + 0.2, gy0, W.Z_FINE)[0], W.cell_lonlat(g["land"] + 2.8, gy0, W.Z_FINE)[0]
    lay = {
        "m_covr": gpd.GeoDataFrame({"band": [4]}, geometry=[west], crs=4326),
        "depare": gpd.GeoDataFrame({"drval1_m": [1.8], "drval2_m": [3.6], "band": [4], "cell": ["US4XX"]},
                                   geometry=[west], crs=4326),
        "m_qual": gpd.GeoDataFrame({"catzoc": [4], "band": [4]}, geometry=[west], crs=4326),
        "lndare": gpd.GeoDataFrame({"band": [4]}, geometry=[box(lx0, lat_l - 0.0003, lx1, lat_l + 0.0003)], crs=4326),
        "soundg": gpd.GeoDataFrame({"depth_m": [0.6], "band": [4]}, geometry=[Point(*ll(g["sound"]))], crs=4326),
        "obstrn": gpd.GeoDataFrame({"valsou_m": [3.0], "watlev": ["3"], "band": [4]},
                                   geometry=[Point(*ll(g["obst"]))], crs=4326),
        "depcnt": gpd.GeoDataFrame({"band": [4]}, geometry=[LineString([(ll(g["cnt"])[0], lat_l - 0.0002),
                                                                         (ll(g["cnt"])[0], lat_l + 0.0002)])], crs=4326),
    }
    for k, gg in lay.items():
        pyogrio.write_dataframe(gg, p, layer=k)
    bbox = [lon0 - 0.02, lat0 - 0.01, lon0 + 0.045, lat0 + 0.01]
    enc = tmp_path / "enc.pmtiles"
    W.build(p, bbox, enc, log=lambda *_: None)
    with enc.open("rb") as fh:
        rd = Reader(MmapSource(fh))
        header, meta = rd.header(), rd.metadata()
        tiles = {k: bytes(v) for k, v in all_tiles(MmapSource(fh))}
    import gzip
    for x, y in W.tiles_for_bbox(W.Z_FINE, bbox):
        bl = tiles.get((W.Z_FINE, x, y))
        if bl is None:
            dep, zoc = np.full((256, 256), 255, np.uint8), np.zeros((256, 256), np.uint8)
        else:
            raw = gzip.decompress(bl)
            dep = np.frombuffer(raw[:65536], np.uint8).reshape(256, 256).copy()
            zoc = np.frombuffer(raw[65536:131072], np.uint8).reshape(256, 256).copy()
        east = dep == 255                                    # every cell the chart leaves uncovered
        dep[east], zoc[east] = 7, 7
        for (gx, gy, v) in [(g["speck"], gy0, 255), (g["deep"], gy0, 30), (g["dry"], gy0, 0)] + \
                [(g["run"] + i, gy0 + j, 255) for i in range(30) for j in (-2, -1, 0, 1, 2)] +                 [(g["gap"] + i, gy0 + j, 255) for i in range(12) for j in (-2, -1, 0, 1, 2)]:
            if gx >> 8 == x and gy >> 8 == y:
                dep[gy & 255, gx & 255] = v
                zoc[gy & 255, gx & 255] = 7 if v not in (0, 255) else 0
        tiles[(W.Z_FINE, x, y)] = W.pack_tile(dep, zoc)
    merged = tmp_path / "merged.pmtiles"
    with merged.open("wb") as fh:
        w = Writer(fh)
        for (z, x, y), data in sorted(tiles.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
            w.write_tile(zxy_to_tileid(z, x, y), data)
        w.finalize(header, meta)
    line = LineString([(lon0 - 0.01, lat_l), (lon0 + 0.042, lat_l)])
    feats = [{"type": "Feature", "geometry": line.__geo_interface__,
              "properties": {"id": "x", "kind": "channel", "depth_ft_min": 4}}]
    lines = D.owner_lines(feats, owner={"features": []})
    return p, bbox, enc, merged, lines, g, gy0


def test_owner_lift_keeps_every_published_figure(tmp_path):
    p, bbox, enc, merged, lines, g, gy0 = _lift_fixture(tmp_path)
    o0, o1 = tmp_path / "base.pmtiles", tmp_path / "lift.pmtiles"
    D.routing_build("test", log=lambda *_: None, use_sdb=False, out=o0, src=merged, enc=enc, lines=lines[:0],
                    full=p, bbox=bbox)
    st = D.routing_build("test", log=lambda *_: None, use_sdb=False, out=o1, src=merged, enc=enc, lines=lines,
                         full=p, bbox=bbox)
    assert st["cells_lift"] > 0 and st["cells_lift_speck"] == 1 + 12 * 3     # the speck, the gap's corridor rows
    r0, r1, re = W.Raster(o0), W.Raster(o1), W.Raster(enc)
    v13 = W.enc_ft(4)

    def at(r, gx, gy):
        t = r.tile(W.Z_FINE, gx >> 8, gy >> 8)
        return (255, 0) if t is None else (int(t[0][gy & 255, gx & 255]), int(t[1][gy & 255, gx & 255]))
    gxw = W.global_cell(bbox[0] + 0.012, 0, W.Z_FINE)[0]
    moved = 0
    for x, y in W.tiles_for_bbox(W.Z_FINE, bbox):
        a, b, e = r0.tile(W.Z_FINE, x, y), r1.tile(W.Z_FINE, x, y), re.tile(W.Z_FINE, x, y)
        if a is None:
            assert b is None
            continue
        ev = e[0] if e is not None else np.full((256, 256), 255, np.uint8)
        ch = (a[0] != b[0]) | (a[1] != b[1])
        assert not ch[ev != 255].any()                       # charted water and land: never touched
        assert (b[0][ch] == v13).all() and (b[1][ch] == D.CONF_OWNER).all()
        wet = a[0] != 255
        assert (b[0][wet].astype(int) >= a[0][wet].astype(int)).all()   # never lowers a value
        moved += int(ch.sum())
    assert moved == st["cells_lift"]
    # satellite water along the line: lifted to 4 ft; the speck too; the long no-data run stays
    assert at(r1, g["speck"] - 5, gy0) == (v13, D.CONF_OWNER) and at(r1, g["speck"], gy0) == (v13, D.CONF_OWNER)
    assert at(r1, g["run"] + 2, gy0)[0] == 255 and at(r1, g["run"] + 15, gy0)[0] == 255
    assert all(at(r1, g["gap"] + i, gy0) == (v13, D.CONF_OWNER) for i in range(12))
    # published figures: land, a sounding (its cell and 8 neighbours), a hazard cap, a contour; not water; deeper
    assert at(r1, g["land"] + 1, gy0) == at(r0, g["land"] + 1, gy0)
    assert all(at(r1, g["sound"] + i, gy0 + j) == (7, 7) for i in (-1, 0, 1) for j in (-1, 0, 1))
    assert at(r1, g["obst"], gy0) == (7, 7) and at(r1, g["cnt"], gy0) == (7, 7)
    assert at(r1, g["dry"], gy0)[0] == 0 and at(r1, g["deep"], gy0)[0] == 30
    # outside the corridor: unchanged; the charted west part of the line: unchanged
    assert at(r1, g["speck"] - 5, gy0 + 4) == (7, 7)
    assert at(r1, gxw, gy0) == at(r0, gxw, gy0) and at(re, gxw, gy0)[0] != 255
    for r in (r0, r1, re):
        r.close()


def test_owner_warnings_are_never_lifted(tmp_path):
    """A shoal the owner drew over the line keeps its satellite value; the rest of the line is still lifted."""
    import geopandas as gpd
    from shapely.geometry import box
    p, bbox, enc, merged, lines, g, gy0 = _lift_fixture(tmp_path)
    x0, y0 = W.cell_lonlat(g["speck"] - 8, gy0 - 3, W.Z_FINE)
    x1, y1 = W.cell_lonlat(g["speck"] - 2, gy0 + 4, W.Z_FINE)
    warn = gpd.GeoDataFrame(geometry=[box(x0, y1, x1, y0)], crs=4326).to_crs(3857)
    o = tmp_path / "warn.pmtiles"
    st = D.routing_build("test", log=lambda *_: None, use_sdb=False, out=o, src=merged, enc=enc, lines=lines,
                         full=p, bbox=bbox, warn=warn)
    r = W.Raster(o)

    def at(gx, gy):
        t = r.tile(W.Z_FINE, gx >> 8, gy >> 8)
        return int(t[0][gy & 255, gx & 255]), int(t[1][gy & 255, gx & 255])
    assert at(g["speck"] - 5, gy0) == (7, 7)
    assert at(g["speck"] + 5, gy0) == (W.enc_ft(4), D.CONF_OWNER) and st["cells_lift"] > 0
    w = D.owner_warnings([{"geometry": {"type": "Point", "coordinates": [-77.8, 24.7]},
                           "properties": {"kind": "shoal"}},
                          {"geometry": {"type": "Point", "coordinates": [-77.8, 24.7]},
                           "properties": {"kind": "channel"}}])
    assert len(w) == 1 and w.geometry.iloc[0].area > 0


def test_loose_satellite_pixels_0051():
    """0051: band 3 on, the estimate (code 7); band 3 off over water in a gated tile, the estimate less the extra 1 ft
    (code 9, so 2 ft under the estimate once route_values takes its 1 ft); not water stays 0; an ungated tile gives
    nothing outside band 3."""
    from gisnav.sdb import grid as G, layers as L
    N = G.NODATA
    est = np.array([[300, 300, 0, N]], np.int16)
    route = np.array([[250, N, 0, N]], np.int16)
    d, c = L.route_pixels(est, route, loose=True)
    assert d.tolist() == [[300, 269, 0, N]] and c.tolist() == [[7, 9, 7, 0]]       # 300 - 30.48, floored
    v = L.route_values(d)
    assert v[0, 1] == int(np.floor((300 - 2 * 30.48) / 10 + 1e-9))       # estimate less 2 ft, dm rounded down
    d2, c2 = L.route_pixels(est, route, loose=False)
    assert d2.tolist() == [[300, N, 0, N]] and c2.tolist() == [[7, 0, 7, 0]]
    shallow = L.route_pixels(np.array([[20]], np.int16), np.array([[N]], np.int16), loose=True)[0]
    assert shallow[0, 0] == 1                                              # never below 1 cm: water, not land


def test_bad_band_floor_lifts_the_readings_rule_0051():
    """0051: a satellite candidate stays where readings are missing, or where the cell's only figure is a wide band
    charted from 0 ft (lo == 1); a band from 3 ft (lo 10) near a reading keeps the 0049 rule."""
    s = np.array([[40, 40, 40, 40]], np.int16)
    missing = np.array([[True, False, False, False]])
    lo = np.array([[1, 1, 10, 0]], np.int16)
    assert D.sat_candidates(s, missing, lo).tolist() == [[40, 40, 0, 0]]
    # and the fill still respects the sounding cap and DRVAL2 (published figures win)
    cur = np.array([[1, 1]], np.uint8)
    zoc = np.zeros_like(cur)
    out, oz, up = D.fill(cur, zoc, np.array([[1, 1]]), np.array([[18, 18]]), np.array([[40, 40]], np.int16),
                         np.array([[9, 7]], np.uint8), np.array([[32767, 12]], np.int16))
    assert out.tolist() == [[18, 12]] and oz.tolist() == [[9, 7]]


def test_gebco_deep_water_keeps_clear_of_depths_0051():
    """0051 item 5: a no-data cell over GEBCO deep water becomes DEEP, code 10; a cell within CLEAR_M of a cell with a
    value (charted or satellite) stays no data, and cells with a value never change."""
    from gisnav import deepwater as DW
    from gisnav import paths

    class G:
        def at(self, lon, lat):
            return np.ones(lon.shape, bool)
    P = 70
    vals = np.full((256 + 2 * P, 256 + 2 * P), W.NODATA, np.uint8)
    vals[P:P + 10, P:P + 256] = 40                         # a band of satellite depth along the tile's north edge
    m = DW.cell_mask(G(), vals, 4500, 7000, P)
    assert not m[:10].any()                                # cells with a value are never touched
    cell_m = W.WORLD / 2 ** W.Z_FINE / W.TILE * np.cos(np.radians(W.cell_lonlat(0, 7000 * 256, 14)[1]))
    near = int(DW.CLEAR_M / cell_m)
    assert not m[10:10 + near - 1].any() and m[10 + near + 2:].all()
    assert DW.CONF_GEBCO == 10
    js = (paths.REPO / "src" / "gisnav" / "viewer" / "depthinfo.js").read_text(encoding="utf-8")
    assert f"CONF_GEBCO = {DW.CONF_GEBCO}" in js


def test_owner_validated_lbb_tiles_route_0051():
    """Owner, 2026-12-04 (docs/screenshots/owner-validate): 17RQL routed from a routing-only raster until
    it passed on its own (decision 0058); 17RQK, drawn but
    short of its routing gate, routes as a tile through it (band 3 written, loose pixels allowed)."""
    from gisnav.sdb import grid
    assert grid.ROUTE_ONLY == ("17RPJ",)
    assert grid.routes("17RQK", {"routing": False}) and grid.routes("17XXX", {"routing": True})
    assert not grid.routes("17RPH", {"routing": False})


def _fill_tiles(p, bbox, sv, enc):
    """ENC raster of chart p over bbox, then the 0049 fill with satellite candidate sv (256 x 256) in every tile."""
    W.build(p, bbox, enc, log=lambda *_: None)
    wb = D.wide_bands(p, bbox)
    wide = wb[wb["wide"]].to_crs(3857).reset_index(drop=True)
    other = wb[~wb["wide"]].to_crs(3857).reset_index(drop=True)
    inp = W.load_inputs(p, bbox)
    r = W.Raster(enc)
    before, after = {}, {}
    for x, y in W.tiles_for_bbox(W.Z_FINE, bbox):
        t = r.tile(W.Z_FINE, x, y)
        if t is None:
            continue
        dep, zoc = t[0].copy(), t[1].copy()
        before[(x, y)] = dep
        ti = D.tile_inputs(x, y, wide, None, inp, sdb=lambda *_: sv, other=other)
        after[(x, y)] = dep if ti is None else D.fill(dep, zoc, *ti)[0]
    r.close()
    return before, after


def _at(tiles, gx, gy):
    return int(tiles[(gx >> 8, gy >> 8)][gy & 255, gx & 255])


@pytest.mark.parametrize("lon_e", [-78.166662, -78.16666])
def test_fill_reaches_the_band_edge_cell(tmp_path, lon_e):
    """US3FL1CH at 78.1667 W (owner 2026-12-06: "Fix the 40m, there's a way around"): the cell's 0-18 ft DEPARE and
    its M_COVR end at a meridian inside a z14 cell, east of it the charts give nothing (satellite depths only). The
    routing raster burns the band all-touched, so the edge cell reads charted 0 ft (1); the fill must reach it too, or
    a 1-cell wall at 0 ft stands between metres of water on both sides."""
    lat0 = 25.475
    band = box(lon_e - 0.02, lat0 - 0.02, lon_e, lat0 + 0.02)
    p = tmp_path / "full.gpkg"
    lay = {"m_covr": gpd.GeoDataFrame({"band": [3]}, geometry=[band], crs=4326),
           "depare": gpd.GeoDataFrame({"drval1_m": [0.0], "drval2_m": [5.4], "band": [3], "cell": ["US3XX"]},
                                      geometry=[band], crs=4326),
           "m_qual": gpd.GeoDataFrame({"catzoc": [5]}, geometry=[band], crs=4326)}
    for k, g in lay.items():
        pyogrio.write_dataframe(g, p, layer=k)
    bbox = [lon_e - 0.02, lat0 - 0.02, lon_e + 0.01, lat0 + 0.02]
    sv = np.full((256, 256), 45, np.uint8)
    before, after = _fill_tiles(p, bbox, sv, tmp_path / "d.pmtiles")
    gx, gy = W.global_cell(lon_e, lat0, W.Z_FINE)
    # the edge cell holds the band's edge: its centre lies outside the band, the band only touches it
    assert W.cell_lonlat(gx, gy, W.Z_FINE)[0] < lon_e < W.cell_lonlat(gx + 0.5, gy, W.Z_FINE)[0] or \
        W.cell_lonlat(gx + 0.5, gy, W.Z_FINE)[0] <= lon_e
    assert _at(before, gx, gy) == 1 and _at(before, gx - 3, gy) == 1 and _at(before, gx + 1, gy) == W.NODATA
    # after the fill the band and its edge cell read the satellite depth: no wall
    assert _at(after, gx - 3, gy) == 45 and _at(after, gx, gy) == 45
    # every cell the band touches is filled, none outside it changes
    for k in before:
        b, a = before[k], after[k]
        assert ((a == 45) == (b == 1)).all()
        assert (a[b != 1] == b[b != 1]).all()


def test_fill_edge_cell_keeps_the_smaller_band_limit(tmp_path):
    """Two wide bands meeting inside a cell (a seam between ENC cells): the cell takes the smaller DRVAL2 and is filled
    only while it still reads the smaller DRVAL1; a sounding beside the seam still caps it."""
    lon_e, lat0 = -78.166662, 25.475
    west, east = box(lon_e - 0.02, lat0 - 0.02, lon_e, lat0 + 0.02), box(lon_e, lat0 - 0.02, lon_e + 0.02, lat0 + 0.02)
    cov = box(lon_e - 0.02, lat0 - 0.02, lon_e + 0.02, lat0 + 0.02)
    p = tmp_path / "full.gpkg"
    lay = {"m_covr": gpd.GeoDataFrame({"band": [3]}, geometry=[cov], crs=4326),
           "depare": gpd.GeoDataFrame({"drval1_m": [0.0, 0.9], "drval2_m": [3.6, 9.1], "band": [3, 3],
                                       "cell": ["US3XX", "US3YY"]}, geometry=[west, east], crs=4326),
           "soundg": gpd.GeoDataFrame({"depth_m": [1.5]}, geometry=[Point(lon_e + 0.0002, lat0 + 0.01)], crs=4326),
           "m_qual": gpd.GeoDataFrame({"catzoc": [5]}, geometry=[cov], crs=4326)}
    for k, g in lay.items():
        pyogrio.write_dataframe(g, p, layer=k)
    bbox = [lon_e - 0.02, lat0 - 0.02, lon_e + 0.02, lat0 + 0.02]
    sv = np.full((256, 256), 120, np.uint8)
    before, after = _fill_tiles(p, bbox, sv, tmp_path / "d.pmtiles")
    gx, gy = W.global_cell(lon_e, lat0, W.Z_FINE)
    v12, v30 = W.enc_ft(12), W.enc_ft(30)
    assert _at(before, gx, gy) == 1                                  # the seam cell reads the shoaler band's 0 ft
    assert _at(after, gx - 3, gy) == v12 and _at(after, gx + 3, gy) == v30
    assert _at(after, gx, gy) == v12                                 # the smaller DRVAL2 (12 ft), never 30 ft
    gs, gys = W.global_cell(lon_e + 0.0002, lat0 + 0.01, W.Z_FINE)
    assert _at(after, gs, gys) == W.enc_ft(5)                        # the 5 ft sounding still caps its cell


def test_fill_seam_with_a_narrow_band_takes_its_shoal_limit(tmp_path):
    """US3FL1CH at 25.6347 N: the 0-18 ft band (wide, satellite-filled) meets an 18-30 ft band (narrow) along a parallel
    inside a z14 row. The seam row read the wide band's 0 ft, a 1-cell wall across the bank; now it takes the satellite
    depth held to the narrow band's DRVAL1 (18 ft), never deeper; a sounding still caps it."""
    lat_e, lon0 = 25.63475, -78.2
    south, north = box(lon0 - 0.02, lat_e - 0.02, lon0 + 0.02, lat_e), box(lon0 - 0.02, lat_e, lon0 + 0.02, lat_e + 0.02)
    cov = box(lon0 - 0.02, lat_e - 0.02, lon0 + 0.02, lat_e + 0.02)
    p = tmp_path / "full.gpkg"
    lay = {"m_covr": gpd.GeoDataFrame({"band": [3]}, geometry=[cov], crs=4326),
           "depare": gpd.GeoDataFrame({"drval1_m": [0.0, 5.4], "drval2_m": [5.4, 9.1], "band": [3, 3],
                                       "cell": ["US3XX"] * 2}, geometry=[south, north], crs=4326),
           "soundg": gpd.GeoDataFrame({"depth_m": [2.1]}, geometry=[Point(lon0 + 0.01, lat_e)], crs=4326),
           "m_qual": gpd.GeoDataFrame({"catzoc": [5]}, geometry=[cov], crs=4326)}
    for k, g in lay.items():
        pyogrio.write_dataframe(g, p, layer=k)
    bbox = [lon0 - 0.02, lat_e - 0.02, lon0 + 0.02, lat_e + 0.02]
    sv = np.full((256, 256), 70, np.uint8)                    # the satellite reads 23 ft: deeper than both limits
    before, after = _fill_tiles(p, bbox, sv, tmp_path / "d.pmtiles")
    v18 = W.enc_ft(18)
    gx, gy = W.global_cell(lon0, lat_e, W.Z_FINE)
    seam = [r for r in (gy - 1, gy, gy + 1) if _at(before, gx, r) == 1 and _at(before, gx, r - 1) == v18]
    assert len(seam) == 1, [_at(before, gx, r) for r in (gy - 2, gy - 1, gy, gy + 1, gy + 2)]
    r = seam[0]
    assert _at(after, gx, r) == v18                           # no wall; held to the narrow band's 18 ft
    assert _at(after, gx, r + 3) == v18 and _at(after, gx, r - 3) == v18   # the band (DRVAL2) and the narrow band
    gs, gys = W.global_cell(lon0 + 0.01, lat_e, W.Z_FINE)
    assert _at(after, gs, gys) == W.enc_ft(7)                 # the 7 ft sounding on the seam still caps it
    for k in before:                                          # nothing deeper than the band limits anywhere
        assert (after[k][before[k] != 255] <= v18).all()
