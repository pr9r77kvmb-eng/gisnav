"""Decision 0057, step 1: the tide on the inner bank (gisnav.banktide, viewer/tides.js, plan.js, tracks.js).

Acceptance (set in docs/research/2026-12-25-bahamas-sources-review.md section 4 before the build): at the three inner
gauges the rms error is at most 0.12 m (0.33-0.48 before); the two Joulters gauges are unchanged; a table without the key
reads as before."""
import json
import math
import mimetypes

import pytest

from gisnav import banktide as B
from gisnav import paths
from gisnav import tides as T

VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
STAGED = B.staged_file("bahamas")
GAUGES = paths.DATA / "raw" / B.SOURCE
CHECK = paths.DATA / "raw" / T.SOURCE / "check" / "TEC4613"
built = pytest.mark.skipif(not (STAGED.exists() and (GAUGES / "911251.tab").exists() and CHECK.exists()),
                           reason="python -m gisnav.banktide build --region bahamas")


def test_acceptance_limits():
    if not (STAGED.exists() and CHECK.exists()):
        pytest.skip("bank tide not built")
    rep = B.check("bahamas", GAUGES, log=lambda *_: None)
    for i, r in rep.items():
        if i in B.INNER_GAUGES:
            assert r["before"]["rms"] > 0.3 and r["after"]["rms"] <= 0.12 and r["inner"], (i, r)
        else:
            assert r["after"] == r["before"] and r["shift"] is None and not r["inner"], (i, r)


@built
def test_inner_area_has_its_own_test():
    bank = B.staged("bahamas")
    st = json.loads(T.work_file("bahamas").read_text(encoding="utf-8"))["stations"]
    assert not [s["name"] for s in st if B.is_inner(bank, s["lon"], s["lat"]) or B.shift_at(bank, s["lon"], s["lat"])]
    # the 1877 pilot book: mid-bank on 25 N high water 2.6 h after the ocean side; west of Eleuthera 1.3 h; west Andros
    for lon, lat in ((-78.9, 25.0), (-76.40, 24.95), (-78.2, 24.1)):
        assert B.is_inner(bank, lon, lat), (lon, lat)
    for lon, lat in ((-77.35, 25.09), (-77.2, 24.5), (-79.31, 25.72), (-81.5, 25)):        # Nassau, ocean, Bimini, outside
        assert not B.is_inner(bank, lon, lat), (lon, lat)
    # the two tests agree on most of the mapped area (they are separate: lag map, and distance from the deep edge)
    g = bank["grid"]
    full = [(g["w"] + (k % g["nx"] + .5) * g["dx"], g["n"] - (k // g["nx"] + .5) * g["dy"])
            for k, w in enumerate(g["weight"]) if w == 100]
    share = sum(B.is_inner(bank, *p) for p in full) / len(full)
    assert share > 0.8, share


@built
def test_no_jump_at_the_edge():
    """Neighbouring grid cells on the water (about 500 m apart) differ by at most 40 % of the weight."""
    import geopandas as gpd
    import numpy as np
    import shapely
    g = B.staged("bahamas")["grid"]
    w = np.array(g["weight"]).reshape(g["ny"], g["nx"])
    x, y = np.meshgrid(g["w"] + (np.arange(g["nx"]) + .5) * g["dx"], g["n"] - (np.arange(g["ny"]) + .5) * g["dy"])
    sea = gpd.read_file(paths.mask_gpkg("bahamas"), layer="marine", bbox=(x.min(), y.min(), x.max(), y.max())).union_all()
    wet = shapely.contains_xy(sea, x, y)
    assert np.abs(np.diff(w, axis=0))[wet[1:] & wet[:-1]].max() <= 40
    assert np.abs(np.diff(w, axis=1))[wet[:, 1:] & wet[:, :-1]].max() <= 40


def _bank():
    nx, ny = 6, 5
    w = [0 if i == 0 else 50 if i == 1 else 100 for _ in range(ny) for i in range(nx)]
    return {"station": "F", "mean_mm": 400, "source": B.SOURCE, "attribution": B.ATTRIBUTION,
            "grid": {"w": -78.3, "n": 25.0, "dx": .02, "dy": .02, "nx": nx, "ny": ny, "lag": [240] * nx * ny,
                     "range": [50] * nx * ny, "weight": w},
            "inner": {"w": -78.4, "n": 25.1, "d": .1, "nx": 4, "ny": 3, "from_deep_km": 8,
                      "rows": [[], [1, 2], [0, 1, 3, 1]]}}


def _table(bank=True):
    t0 = T.minutes("2026-12-31 20:00")
    s = lambda i, name, lon, h: {"id": i, "name": name, "lon": lon, "lat": 24.95, "kind": "S", "ref": None, "t0": t0,   # noqa: E731
                                 "dt": [372] * 9, "h": [h if k % 2 == 0 else 0 for k in range(10)], "first": "H"}
    t = {"format": T.FORMAT, "datum": "MLLW", "window": ["2027-01-01", "2027-01-02"],
         "stations": [s("N", "Near", -78.0, 900), s("F", "Fresh Creek, Andros Island", -77.8, 800)]}
    if bank:
        t["bank"] = _bank()
    return t


pw = pytest.importorskip("playwright.sync_api")
PAGE = """<!doctype html><html><body><script type="module">
import * as TD from './tides.js'; import * as PL from './plan.js'; import * as TR from './tracks.js';
Object.assign(window, { TD, PL, TR }); window.ready = true;</script></body></html>"""


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://td.local/", 1)[1]
            f = VIEWER / name
            if name == "t.html":
                route.fulfill(status=200, body=PAGE, content_type="text/html")
            elif f.exists():
                route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            else:
                route.fulfill(status=404)
        pg.route("http://td.local/**", handler)
        pg.goto("http://td.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg
        br.close()


SAMPLE = "([tb, ps]) => { const td = new window.TD.Tides(tb); return ps.map(([x, y, t]) => td.sample(x, y, t)); }"


def test_viewer_shifts_fresh_creek_not_the_nearest_station(page):
    tb, m0 = _table(), T.minutes("2027-01-01 05:10")
    lon, lat = -78.215, 24.95                                       # full weight; the nearest station is "Near"
    r = page.evaluate(SAMPLE, [tb, [[lon, lat, m0 * 60000]]])[0]
    st = B.cosine_series([(t, h) for t, h, _ in T.decode_station(tb["stations"][1])])
    want = 400 + .5 * (float(st(m0 - 240)) - 400)
    assert r["name"].startswith("Fresh Creek") and r["bank"] == {"lag_min": 240, "range": .5, "w": 1}
    assert abs(r["h_m"] * 1000 - want) <= 1
    # highs and lows come 4 h later, half as far from the mean level: 600 and 200 mm (mean 400), not 800 and 0
    t0 = tb["stations"][1]["t0"] + 240
    nxt = min(t0 + 372 * k for k in range(10) if t0 + 372 * k > m0)
    k = (nxt - t0) // 372
    assert abs(r["next_t"] / 60000 - nxt) <= 2 and r["next_type"] == ("H" if k % 2 == 0 else "L")
    assert abs(r["next_h_m"] - (.6 if k % 2 == 0 else .2)) <= .002 and r["trend"] == ("rising" if k % 2 == 0 else "falling")


def test_viewer_blends_at_the_edge_and_agrees_with_python(page):
    tb = _table()
    near, fc = (B.cosine_series([(t, h) for t, h, _ in T.decode_station(s)]) for s in tb["stations"])
    ps = [(-78.29 + .005 * i, 24.95, T.minutes("2027-01-01 03:00") + 97 * i) for i in range(20)]
    r = page.evaluate(SAMPLE, [tb, [[x, y, m * 60000] for x, y, m in ps]])
    for (x, y, m), v in zip(ps, r):
        assert abs(v["h_m"] * 1000 - B.height(tb["bank"], x, y, lambda q: float(near(q)), lambda q: float(fc(q)), m)) <= 1
    assert 0 < r[2]["bank"]["w"] < 1


def test_viewer_inner_bank_word_and_table_without_the_key(page):
    ms = T.minutes("2027-01-01 05:10") * 60000
    ps = [[-78.25, 24.95, ms], [-78.15, 24.95, ms], [-78.05, 24.85, ms], [-78.35, 24.85, ms], [-77.5, 24.0, ms]]
    r = page.evaluate(SAMPLE, [_table(), ps])
    assert "bank" in r[0] and "inner" not in r[0]
    assert [bool(v.get("inner")) for v in r[2:]] == [True, True, False]
    old, new = page.evaluate(SAMPLE, [_table(False), ps]), r
    assert all("bank" not in v and "inner" not in v for v in old)
    assert {k: v for k, v in new[2].items() if k != "inner"} == old[2] and new[4] == old[4]


def test_words_on_the_line_details_track_and_gpx(page):
    ms = T.minutes("2027-01-01 05:10") * 60000
    bank, inner, ocean = page.evaluate(SAMPLE, [_table(), [[-78.215, 24.95, ms], [-78.35, 24.85, ms], [-77.5, 24.0, ms]]])
    now, det, shoal = (lambda *a: page.evaluate("(a) => window.PL.tideNowText(...a)", list(a)),
                       lambda *a: page.evaluate("(a) => window.PL.tideDetailText(...a)", list(a)),
                       lambda *a: page.evaluate("(a) => window.PL.tideShoalText(...a)", list(a)))
    assert now(bank).endswith("inner bank: Fresh Creek + 4.0 h")
    assert "4.0 h later" in det(bank) and "50 %" in det(bank) and "CC BY 4.0" in det(bank)
    assert now(inner).endswith("Near: ocean-side tide, may be hours later here")
    assert "ocean-side" not in now(ocean)
    # the shallowest leg gets its own word when point 1 is on the ocean side, and none when both read the same tide
    assert shoal(ocean, inner).startswith("At the shallowest place: tide ") and "may be hours later" in shoal(ocean, inner)
    assert "inner bank: Fresh Creek" in shoal(ocean, bank)
    assert shoal(bank, bank) == shoal(ocean, ocean) == shoal(bank, ocean) == shoal(ocean, None) == ""
    assert "inner bank: Fresh Creek + 4.0 h" in page.evaluate("(s) => window.TR.tideText(s)", bank)
    gpx = page.evaluate("(ss) => window.TR.gpx({name: 'x', start: 0, tide: {datum: 'MLLW', samples: ss}}, [])",
                        [dict(bank, lon=0, lat=0), dict(inner, lon=0, lat=0)])
    assert 'bank_lag_min="240"' in gpx and "Geyman and Maloof (2020)" in gpx and "may be hours later" in gpx
    gpx = page.evaluate("(ss) => window.TR.gpx({name: 'x', start: 0, tide: {datum: 'MLLW', samples: ss}}, [])", [dict(ocean, lon=0, lat=0)])
    assert 'source="NOAA CO-OPS predictions"' in gpx and "Geyman" not in gpx


def test_ship_adds_the_bank_key_only_where_staged(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    f = T.work_file("bahamas")
    f.write_text(json.dumps(dict(_table(False), retrieved="2026-12-25")))
    e = T.ship("bahamas", tmp_path / "p")
    assert "bank" not in e and (tmp_path / "p" / T.PACK_PATH).read_bytes() == f.read_bytes()
    B.staged_file("bahamas").write_text(json.dumps(_bank()))
    e = T.ship("bahamas", tmp_path / "p")
    t = json.loads((tmp_path / "p" / T.PACK_PATH).read_text())
    assert e["bank"] == B.SOURCE and t["bank"] == _bank() and t["stations"] == _table()["stations"]
    assert math.isclose(B.shift_at(t["bank"], -78.215, 24.95)["w"], 1)
