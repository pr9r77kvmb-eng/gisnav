"""Decision 0027 step 4: tide table (gisnav.tides) and viewer interpolation (viewer/tides.js).

Fast tests use a synthetic NOAA (a fake `get`); slow tests compare the built tables with fresh NOAA API calls and the
viewer's cosine interpolation with NOAA's 6-minute predictions at Settlement Point (9710441)."""
import datetime as dt
import json
import math
import mimetypes
import urllib.parse

import jsonschema
import pytest

from gisnav import paths
from gisnav import tides as T

VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
PERIOD = 745.2                       # minutes, M2 (12.42 h)
OFFSET = 30                          # synthetic subordinate offset, minutes


def _synthetic(limit_days=400):
    """A fake NOAA hilo endpoint: extremes every PERIOD / 2 minutes. Like NOAA: an extreme is dropped unless both it
    and its reference time (OFFSET earlier) fall inside the request window; times depend on the request (+1 min for
    requests starting in December); requests over limit_days fail with a gateway page."""
    calls = []

    def get(u):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query))
        a = dt.datetime.strptime(q["begin_date"], "%Y%m%d").replace(tzinfo=dt.timezone.utc)
        b = dt.datetime.strptime(q["end_date"], "%Y%m%d").replace(tzinfo=dt.timezone.utc) + dt.timedelta(
            minutes=1439)
        calls.append((q["begin_date"], q["end_date"]))
        if (b - a).days > limit_days:
            return b"<html><head><title>504 Gateway Time-out</title></head></html>"
        if q.get("interval") == "h":                     # hourly: the same M2 curve as the extremes below
            t0 = (a - T.EPOCH).total_seconds() / 60
            out = [{"t": (a + dt.timedelta(hours=k)).strftime("%Y-%m-%d %H:%M"),
                    "v": f"{_m2(t0 + 60 * k):.3f}"} for k in range(int((b - a).total_seconds() // 3600) + 1)]
            return json.dumps({"predictions": out}).encode()
        lo, hi = (a - T.EPOCH).total_seconds() / 60, (b - T.EPOCH).total_seconds() / 60
        k0, k1 = math.ceil(lo / (PERIOD / 2)), math.floor(hi / (PERIOD / 2))
        jit = 1 if a.month == 12 else 0
        out = []
        for k in range(k0, k1 + 1):
            t = round(k * PERIOD / 2) + jit
            if not (lo <= t - OFFSET and t <= hi):
                continue
            s = (T.EPOCH + dt.timedelta(minutes=t)).strftime("%Y-%m-%d %H:%M")
            out.append({"t": s, "v": "0.800" if k % 2 == 0 else "0.050", "type": "H" if k % 2 == 0 else "L"})
        return json.dumps({"predictions": out}).encode()
    get.calls = calls
    return get


def _m2(t):
    """Synthetic tide (m) at minute t: highs 0.800 at k * PERIOD, lows 0.050 half way."""
    return 0.425 + 0.375 * math.cos(2 * math.pi * t / PERIOD)


@pytest.fixture
def raw_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(T.paths, "DATA", tmp_path)
    monkeypatch.setattr(T.time, "sleep", lambda s: None)
    return tmp_path


def test_chunks_are_calendar_years():
    c = T.chunks(dt.date(2026, 11, 30), dt.date(2032, 1, 1))
    assert c[0] == (dt.date(2026, 11, 30), dt.date(2026, 12, 31)) and c[-1] == (dt.date(2032, 1, 1),) * 2
    assert all(b + dt.timedelta(days=1) == a2 for (_, b), (a2, _) in zip(c, c[1:])) and len(c) == 7


def test_extremes_fill_boundary_drops_and_alternate(raw_tmp):
    """Year boundaries lose a subordinate extreme in plain requests; the overlap margin fills it, near-duplicates
    (1 min apart, from requests of different length) are not added twice."""
    get = _synthetic()
    win = (dt.date(2027, 12, 1), dt.date(2028, 1, 31))
    ex = T.extremes("X", get, win)
    ts = [t for t, _, _ in ex]
    gaps = {b - a for a, b in zip(ts, ts[1:])}
    assert max(gaps) <= PERIOD / 2 + 2 and min(gaps) >= PERIOD / 2 - 2, sorted(gaps)
    types = "".join(ty for _, _, ty in ex)
    assert all(a != b for a, b in zip(types, types[1:]))
    lo, hi = T.minutes("2027-11-30 00:00"), T.minutes("2028-02-01 23:59")
    assert ts[0] - lo < PERIOD / 2 + OFFSET and hi - ts[-1] < PERIOD / 2 + 1


def test_refused_request_is_split_and_cached(raw_tmp):
    get = _synthetic(limit_days=200)
    pieces = T.fetch_range("X", dt.date(2027, 1, 1), dt.date(2027, 12, 31), get)
    assert len(pieces) == 2 and pieces[0][1] + dt.timedelta(days=1) == pieces[1][0]
    n = len(get.calls)
    T.fetch_range("X", dt.date(2027, 1, 1), dt.date(2027, 12, 31), get)
    assert len(get.calls) == n + 4          # the refused year is asked again, retried 3 times; its halves come from disk
    assert len(list((raw_tmp / "raw" / "noaa-coops" / "predictions" / "X").glob("*.json"))) == 2


def test_bad_dates_are_final_but_no_data_is_retried(raw_tmp):
    """A date error is not asked again; "No Predictions data" is retried and split like a gateway failure (NOAA sent it
    transiently for 8723044 on 2026-12-01)."""
    calls = []

    def bad_dates(u):
        calls.append(u)
        return b'{"error": {"message": "Wrong Date: The requested begin/end date or range are not valid."}}'
    with pytest.raises(T.ChunkError):
        T.fetch_range("X", dt.date(2027, 1, 1), dt.date(2027, 12, 31), bad_dates)
    assert len(calls) == 1
    syn, n = _synthetic(), {"k": 0}

    def flaky(u):
        n["k"] += 1
        if n["k"] == 1:
            return b'{"error": {"message": "No Predictions data was found. Please make sure the Datum input is valid."}}'
        return syn(u)
    pieces = T.fetch_range("Y", dt.date(2027, 1, 1), dt.date(2027, 12, 31), flaky)
    assert n["k"] == 2 and len(pieces) == 1 and len(pieces[0][2]) > 1000


def test_encode_decode_round_trip():
    meta = {"id": "S1", "name": "One", "lng": -80.1, "lat": 25.5, "type": "S", "reference_id": "R1"}
    ex = [(100, 800, "H"), (472, 50, "L"), (845, 790, "H")]
    rec = T.encode_station(meta, ex)
    assert rec["first"] == "H" and "types" not in rec and rec["dt"] == [372, 373] and rec["ref"] == "R1"
    assert T.decode_station(rec) == ex
    odd = [(100, 800, "H"), (472, 50, "L"), (845, 60, "L")]
    rec = T.encode_station(meta, odd)
    assert rec["types"] == "HLL" and T.decode_station(rec) == odd


def test_hourly_encoding_and_cubic():
    hs = [round(1000 * _m2(60 * k)) for k in range(30)]
    rec = T.encode_hourly(0, hs)
    assert T.decode_hourly(rec) == (0, 60, hs)
    assert T.hourly_at(0, 60, hs, 60 * 5) == hs[5]                     # on a sample: the sample
    worst = max(abs(T.hourly_at(0, 60, hs, m) - 1000 * _m2(m)) for m in range(60, 60 * 27, 6))
    assert worst < 2.5, worst                                          # mm, M2 sampled hourly (rounding included)
    assert T.hourly_at(0, 60, hs, 30) is None and T.hourly_at(0, 60, hs, 60 * 28.5) is None   # no neighbour


def test_hourly_gap_is_reported_not_fatal(raw_tmp, monkeypatch):
    """A station whose hourly series has a hole keeps its extremes (cosine in the viewer) and is reported."""
    monkeypatch.setattr(T, "station_list", lambda: [
        {"id": "R1", "name": "Ref", "lng": -80.2, "lat": 25.5, "type": "R", "reference_id": ""}])
    good = _synthetic()

    def holey(u):
        body = good(u)
        if "interval=h" in u:
            d = json.loads(body)
            del d["predictions"][5]
            body = json.dumps(d).encode()
        return body
    win = (dt.date(2027, 1, 1), dt.date(2027, 1, 31))
    rep = T.build("x", [-81, 25, -80, 26], None, T.work_file("x"), log=lambda *_: None, get=holey, window=win)
    assert rep["stations"] == 1 and rep["hourly"] == 0 and "R1" in rep["no_hourly"]


def test_select_stations_near_marine(tmp_path):
    import geopandas as gpd
    from shapely.geometry import box
    g = tmp_path / "mask.gpkg"
    gpd.GeoDataFrame(geometry=[box(-80.3, 25.5, -80.2, 25.6)], crs=4326).to_file(g, layer="marine_clip")
    st = [{"id": "in", "lng": -80.25, "lat": 25.55}, {"id": "near", "lng": -80.19, "lat": 25.55},   # ~1 km east
          {"id": "far", "lng": -80.10, "lat": 25.55}, {"id": "out", "lng": -79.0, "lat": 25.55}]
    got = [s["id"] for s in T.select_stations(st, [-80.5, 25.0, -79.5, 26.0], g)]
    assert got == ["in", "near"]
    assert [s["id"] for s in T.select_stations(st, [-80.5, 25.0, -79.5, 26.0], None)] == ["far", "in", "near"]


def test_build_and_ship_manifest_entry(raw_tmp, tmp_path, monkeypatch):
    monkeypatch.setattr(T, "station_list", lambda: [
        {"id": "R1", "name": "Ref", "lng": -80.2, "lat": 25.5, "type": "R", "reference_id": ""}])
    win = (dt.date(2027, 1, 1), dt.date(2027, 1, 31))
    rep = T.build("x", [-81, 25, -80, 26], None, T.work_file("x"), log=lambda *_: None, get=_synthetic(), window=win)
    assert rep["stations"] == 1 and not rep["failed"] and not rep["not_alternating"] and not rep["window_not_covered"]
    assert rep["hourly"] == 1 and not rep["no_hourly"] and rep["hourly_values"] == 33 * 24   # padded a day each side, 00:00-23:00
    st = json.loads(T.work_file("x").read_text(encoding="utf-8"))["stations"][0]
    t0, step, hs = T.decode_hourly(st["hourly"])
    assert t0 == T.minutes("2026-12-31 00:00") and step == 60
    assert all(abs(h - round(_m2(t0 + 60 * k) * 1000)) <= 1 for k, h in enumerate(hs))
    pack = tmp_path / "pack"
    e = T.ship("x", pack)
    assert (pack / T.PACK_PATH).read_bytes() == T.work_file("x").read_bytes()
    assert e["stations"] == 1 and e["window"] == ["2027-01-01", "2027-01-31"] and e["datum"] == "MLLW"
    schema = json.loads(paths.SCHEMA.read_text(encoding="utf-8"))
    jsonschema.validate({"tides": e}, schema["properties"]["routing"], format_checker=jsonschema.FormatChecker())
    T.work_file("x").unlink()
    assert T.ship("x", pack) is None and not (pack / T.PACK_PATH).exists()


# ---------------------------------------------------------------- viewer (Playwright Chromium)

pw = pytest.importorskip("playwright.sync_api")

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as TD from './tides.js';
window.TD = TD;
window.ready = true;
</script></body></html>"""


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://td.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://td.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://td.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg, errors
        br.close()


def _table():
    t0 = T.minutes("2027-01-01 03:00")
    return {"format": T.FORMAT, "datum": "MLLW", "window": ["2027-01-01", "2027-01-02"], "stations": [
        {"id": "A", "name": "Alpha", "lon": -80.2, "lat": 25.5, "kind": "R", "ref": None, "t0": t0,
         "dt": [360, 370, 380], "h": [800, 100, 900, -50], "first": "H"},
        {"id": "B", "name": "Bravo", "lon": -79.0, "lat": 25.5, "kind": "S", "ref": "A", "t0": t0,
         "dt": [360, 370], "h": [100, 200, 900], "types": "LLH"}]}


def test_js_interpolation_on_synthetic_table(page):
    pg, errors = page
    ms = lambda s: T.minutes(s) * 60000
    r = pg.evaluate("""([tb, ts]) => { const td = new window.TD.Tides(tb);
        return ts.map(([lon, lat, t]) => td.sample(lon, lat, t)); }""",
                    [_table(), [[-80.21, 25.5, ms("2027-01-01 03:00")],      # at the first high
                                [-80.21, 25.5, ms("2027-01-01 06:00")],      # half way down: cosine mid-point
                                [-80.21, 25.5, ms("2027-01-01 09:00")],      # at the low
                                [-80.21, 25.5, ms("2027-01-01 10:00")],      # rising after the low
                                [-79.01, 25.5, ms("2027-01-01 12:00")],      # station B (types string, L -> L)
                                [-79.01, 25.5, ms("2027-01-01 06:00")],      # B between its two lows: rising
                                [-80.21, 25.5, ms("2026-12-31 23:00")],      # before the window
                                [-80.21, 25.5, ms("2027-01-03 01:00")]]])    # after the window
    assert errors == []
    a0, mid, low, up, b, b2, before, after = r
    assert a0["station"] == "A" and a0["h_m"] == 0.8 and a0["trend"] == "falling" and a0["next_h_m"] == 0.1
    assert mid["h_m"] == 0.45 and mid["next_t"] == ms("2027-01-01 09:00")
    assert low["h_m"] == 0.1 and low["trend"] == "rising" and low["next_h_m"] == 0.9
    want = 100 + 800 * (1 - math.cos(math.pi * 60 / 370)) / 2
    assert up["h_m"] == round(want) / 1000 and 0 < up["distance_m"] < 2000
    assert b["station"] == "B" and b["trend"] == "rising" and b["next_h_m"] == 0.9 and b["next_type"] == "H"
    assert b2["trend"] == "rising" and b2["next_type"] == "L" and b2["h_m"] == 0.15   # NOAA double low (8723970)
    assert before is None and after is None


def test_js_hourly_series_used_between_extremes(page):
    """Owner 2026-12-01: a station with an hourly series interpolates it (Catmull-Rom); extremes stay exact."""
    pg, errors = page
    t0 = T.minutes("2027-01-01 00:00")
    ex = [(t0 + round(k * PERIOD / 2), 800 if k % 2 == 0 else 50) for k in range(6)]
    hs = [round(1000 * _m2(60 * k)) for k in range(40)]
    tb = {"format": T.FORMAT, "datum": "MLLW", "window": ["2027-01-01", "2027-01-02"], "stations": [
        {"id": "A", "name": "Alpha", "lon": -80.2, "lat": 25.5, "kind": "R", "ref": None, "t0": ex[0][0],
         "dt": [b[0] - a[0] for a, b in zip(ex, ex[1:])], "h": [h for _, h in ex], "first": "H",
         "hourly": T.encode_hourly(t0, hs)}]}
    ms = [(t0 + m) * 60000 for m in (0, 100, 200, 333, 500, ex[1][0] - t0)]
    r = pg.evaluate("""([tb, ms]) => { const td = new window.TD.Tides(tb); return ms.map((t) => td.at(0, t)); }""",
                    [tb, ms])
    assert errors == []
    assert r[0]["h_m"] == 0.8 and r[5]["h_m"] == 0.05                  # extremes exact
    for (m, v) in zip((100, 200, 333, 500), r[1:5]):
        want = T.hourly_at(t0, 60, hs, t0 + m) / 1000
        assert abs(v["h_m"] - round(want * 1000) / 1000) <= 0.001, (m, v, want)   # JS cubic = Python cubic
        assert abs(v["h_m"] - _m2(m)) < 0.003, (m, v)
    assert r[1]["trend"] == "falling" and r[4]["trend"] == "rising"


def test_js_load_caches_per_pack(page):
    pg, errors = page
    n = pg.evaluate("""async (tb) => { let n = 0; const txt = async () => { n++; return JSON.stringify(tb); };
        const a = await window.TD.load(txt, 'p1@1'); const b = await window.TD.load(txt, 'p1@1');
        const c = await window.TD.load(async () => null, 'p2@1');
        return [n, a === b, c === null, a.stations.length]; }""", _table())
    assert n == [1, True, True, 2] and errors == []


# ---------------------------------------------------------------- real tables (slow: network and built data)

def _table_for(region):
    f = T.work_file(region)
    if not f.exists():
        pytest.skip(f"no tide table for {region}: python -m gisnav build --region {region} --layers marine")
    return json.loads(f.read_text(encoding="utf-8"))


TIME_TOL_MIN, H_TOL_MM = 5, 2


@pytest.mark.slow
@pytest.mark.parametrize("station", ["9710441", "TEC4623"])
def test_table_matches_fresh_api_call(station):
    """0027 step 4: the shipped table equals a fresh NOAA call (July 2029), one extreme for one, within 5 min and 2 mm.
    Not exact: NOAA's hilo times depend on the request window by up to 3 min with at most 1 mm in height (year vs
    month request, 9710441, 2026-12-01); the table is built from calendar-year requests."""
    t = _table_for("bahamas")
    rec = next(r for r in t["stations"] if r["id"] == station)
    a, b = dt.date(2029, 7, 1), dt.date(2029, 7, 31)
    fresh = None
    for _ in range(3):
        try:
            fresh = T._parse(T._get(T.url(station, a, b)))
            break
        except T.ChunkError:
            continue
    assert fresh, "NOAA API did not answer"
    got = [(T.minutes(r["t"]), round(float(r["v"]) * 1000), r["type"][-1]) for r in fresh]
    lo, hi = got[0][0] - TIME_TOL_MIN, got[-1][0] + TIME_TOL_MIN
    have = [e for e in T.decode_station(rec) if lo <= e[0] <= hi]
    assert len(have) == len(got)
    for (t1, h1, y1), (t2, h2, y2) in zip(have, got):
        assert y1 == y2 and abs(t1 - t2) <= TIME_TOL_MIN and abs(h1 - h2) <= H_TOL_MM, ((t1, h1, y1), (t2, h2, y2))


SIX_MIN_MONTHS = [(dt.date(2026, 12, 1), dt.date(2026, 12, 31)), (dt.date(2027, 3, 1), dt.date(2027, 3, 28)),
                  (dt.date(2027, 6, 1), dt.date(2027, 6, 28)), (dt.date(2027, 9, 1), dt.date(2027, 9, 28))]
SIX_MIN_BUDGET_M = 0.03     # pilot 2026-12-01: max 0.015 m over these months; 0027 allows 0.10 m
HOURLY_BUDGET_M = 0.01      # hourly series + Catmull-Rom: max 0.0034 m at the 35 SF harmonic stations (2026-12-01)


@pytest.mark.slow
def test_js_matches_noaa_extremes_and_six_minute_values(page):
    """0027 step 4: the viewer returns NOAA's heights at the extremes, and NOAA's 6-minute predictions at 9710441
    within SIX_MIN_BUDGET_M over four months (cached in data/raw/noaa-coops/check/)."""
    pg, errors = page
    t = _table_for("bahamas")
    i = next(k for k, r in enumerate(t["stations"]) if r["id"] == "9710441")
    six = []
    for a, b in SIX_MIN_MONTHS:
        six += [[T.minutes(r["t"]) * 60000, float(r["v"])]
                for r in T.fetch_chunk("9710441", a, b, interval=None, sub="check")]
    r = pg.evaluate("""([tb, i, six]) => { const td = new window.TD.Tides(tb); const s = td.series(i);
        let exBad = 0, n = 0;
        for (let k = 0; k < s.t.length; k++) { const ms = s.t[k] * 60000;
          if (ms < td.start || ms >= td.end) continue; n++;
          if (Math.round(td.at(i, ms).h_m * 1000) !== s.h[k]) exBad++; }
        let worst = 0;
        for (const [ms, v] of six) worst = Math.max(worst, Math.abs(td.at(i, ms).h_m - v));
        return { n, exBad, worst }; }""", [t, i, six])
    assert errors == []
    assert r["n"] > 7000 and r["exBad"] == 0
    assert r["worst"] <= SIX_MIN_BUDGET_M, r


@pytest.mark.slow
def test_js_hourly_matches_noaa_six_minute_values_at_every_harmonic_station(page):
    """Owner ruling 2026-12-01 (0027): with the hourly series, the viewer's tide at every south-florida harmonic station
    is within HOURLY_BUDGET_M of NOAA's 6-minute predictions (2027-07 and 2028-01, cached in
    data/raw/noaa-coops/check/<station>/). The cosine alone was up to 0.21 m off (8724493)."""
    pg, errors = page
    t = _table_for("south-florida")
    check = paths.raw(T.SOURCE) / "check"
    worst = {}
    for i, rec in enumerate(t["stations"]):
        if rec["kind"] != "R":
            continue
        assert "hourly" in rec, rec["id"]
        six = []
        for f in sorted((check / rec["id"]).glob("*-6min.json")):
            six += [[T.minutes(r["t"]) * 60000, float(r["v"])] for r in T._parse(f.read_bytes())]
        if not six:
            continue
        worst[rec["id"]] = pg.evaluate("""([tb, i, six]) => { const td = new window.TD.Tides(tb); let w = 0;
            for (const [ms, v] of six) { const a = td.at(i, ms); if (a) w = Math.max(w, Math.abs(a.h_m - v)); }
            return w; }""", [t, i, six])
    assert errors == []
    assert len(worst) >= 30, worst
    bad = {k: v for k, v in worst.items() if v > HOURLY_BUDGET_M}
    assert not bad, bad


def test_throttled_403_is_retried(raw_tmp):
    """NOAA answered bursts of hourly requests with 403 (2026-12-01): retried with a longer wait, not given up."""
    good, n, waits = _synthetic(), {"k": 0}, []
    T.time.sleep = lambda s: waits.append(s)              # raw_tmp already stubs sleep; record the waits here

    def get(u):
        n["k"] += 1
        if n["k"] <= 2:
            raise T.ChunkError("HTTPError: HTTP Error 403: Forbidden")
        return good(u)
    preds = T.fetch_chunk("R1", dt.date(2027, 1, 1), dt.date(2027, 1, 31), get, interval="h", sub="hourly")
    assert n["k"] == 3 and len(preds) == 31 * 24 and waits == [20, 40]
