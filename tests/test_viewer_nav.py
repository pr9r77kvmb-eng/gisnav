"""Navigation-safety texts and symbols of the viewer (Fable app critique 2026-12-05, pg-run #92; fix pass 1): the
modules (depthinfo.js, plan.js, waterrouting.js) run in Playwright Chromium on a blank page, as in
test_route_summary_js.py. The app-level faults (in-place pack update, failed re-route, no-passage leg, fix age) are in
test_viewer.py.

Findings covered here: 5 (route notes never call satellite estimates charted; the headline names the shallowest
figure's source), 6 (satellite depth areas orange, not the chart's blue), 7 (an unknown source code never reads as
chart), 8 (no-passage headline, left out of the distance), 10 (route texts by cause: code 9 under the need + 1.5 ft (owner item 42), GEBCO, no 250 m
clause), 14 (the tap readout says when the band was not read), 20 (a not-water cell names its source)."""
import colorsys
import json
import mimetypes

import pytest

from gisnav import paths

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as DI from './depthinfo.js';
import * as PL from './plan.js';
import * as WR from './waterrouting.js';
window.DI = DI; window.PL = PL; window.WR = WR;
const ORG = WR.globalCell(-78.5, 25.5, 14).map((v) => (v >> 11) << 11);
ORG[0] += 1000; ORG[1] += 700;
function makeDepth(fine) {
  const val = (gx, gy) => fine(gx - ORG[0], gy - ORG[1]);
  return new WR.Depth(async (z, x, y) => {
    const t = new Uint8Array(2 * 65536);
    for (let j = 0; j < 256; j++) for (let i = 0; i < 256; i++) {
      const k = j * 256 + i;
      if (z === 14) { const r = val(x * 256 + i, y * 256 + j); t[k] = r[0]; t[65536 + k] = r[1]; continue; }
      let m = -1;
      for (let b = 0; b < 8; b++) for (let a = 0; a < 8; a++) {
        const v = val((x * 256 + i) * 8 + a, (y * 256 + j) * 8 + b)[0]; if (v !== 255 && v > m) m = v;
      }
      t[k] = m < 0 ? 255 : m;
    }
    return t;
  });
}
const ll = (x, y) => WR.cellLonLat(ORG[0] + x + 0.5, ORG[1] + y + 0.5, 14);
const box = (x0, y0, x1, y1, f) => (x, y) => (x < x0 || x > x1 || y < y0 || y > y1 ? [0, 0] : f(x, y));
const WORLDS = {
  // 12 ft charted water (B) with a 3 ft satellite flat (code 7) across the whole way: red only by the estimate
  sat_flat: [box(0, 0, 700, 400, (x, y) => [x >= 300 && x <= 320 ? 10 : 37, x >= 300 && x <= 320 ? 7 : 3]), [100, 200], [600, 200], 4],
  // 38 ft by a loose satellite estimate (code 9) in the middle: over the need + 1.5 ft, not flagged (owner item 42)
  loose_deep: [box(0, 0, 700, 400, (x, y) => [x >= 300 && x <= 340 ? 116 : 60, x >= 300 && x <= 340 ? 9 : 3]), [100, 200], [600, 200], 4],
  // 5.2 ft (16 dm) by a loose estimate at 4 ft: under 5.5 ft, flagged for range, not for a thin margin
  loose_thin: [box(0, 0, 700, 400, (x, y) => [x >= 300 && x <= 340 ? 16 : 60, x >= 300 && x <= 340 ? 9 : 3]), [100, 200], [600, 200], 4],
  // 5.6 ft (17 dm) by a loose estimate at 4 ft: just over 5.5 ft, not flagged
  loose_edge: [box(0, 0, 700, 400, (x, y) => [x >= 300 && x <= 340 ? 17 : 60, x >= 300 && x <= 340 ? 9 : 3]), [100, 200], [600, 200], 4],
  // GEBCO deep water (code 10) in the middle, CATZOC B elsewhere
  gebco: [box(0, 0, 700, 400, (x, y) => [251, x >= 300 && x <= 340 ? 10 : 3]), [100, 200], [600, 200], 4],
  // a bridged gap (code 11): 32 ft, and 5.2 ft (under the need + 1.5 ft)
  bridge: [box(0, 0, 700, 400, (x, y) => [x >= 300 && x <= 340 ? 97 : 251, x >= 300 && x <= 340 ? 11 : 3]), [100, 200], [600, 200], 4],
  bridge_thin: [box(0, 0, 700, 400, (x, y) => [x >= 300 && x <= 340 ? 16 : 251, x >= 300 && x <= 340 ? 11 : 3]), [100, 200], [600, 200], 4],
};
window.leg = async (name) => {
  const [fine, a, b, d] = WORLDS[name];
  const r = await WR.routeLeg(makeDepth(fine), ll(...a), ll(...b), d, { flag: false });
  return { found: !!r.coords, shallow_km: r.shallow_km, shallow_inf_km: r.shallow_inf_km, shoalest: r.shoalest,
           shoalest_code: r.shoalest_code, thin_km: r.thin_km, thin7_km: r.thin7_km, loose_km: r.loose_km,
           zoc_km: r.zoc_km, gebco_km: r.gebco_km, inf_km: r.inf_km, bridge_km: r.bridge_km,
           bridge_thin_km: r.bridge_thin_km };
};
window.ready = true;
</script></body></html>"""


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://nav.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://nav.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://nav.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg, errors
        assert errors == []
        br.close()


def _ev(page, js, arg=None):
    return page[0].evaluate(js, arg)


# ------------------------------------------------------------------------------------------------- tap readout

def test_unknown_source_code_is_never_chart(page):
    """Finding 7: a plane-1 code this viewer does not know (a newer pack) reads as inferred, low, 'update the app', and
    the route draws its orange inferred edge there; the known codes keep their meaning."""
    for code in (12, 42, 200):
        d = _ev(page, "(c) => window.DI.describe(37, c, null)", code)
        assert d["inferred"] is True and d["confidence"] == "low", (code, d)
        assert "chart" not in d["source"] and "update the app" in d["source"], d
        assert _ev(page, "(c) => window.WR.inferredCode(c)", code) is True
        assert _ev(page, "(c) => window.DI.describe(0, c, null)", code)["inferred"] is True
    for code in (1, 2, 3, 4, 5, 6, 8, 10):
        assert _ev(page, "(c) => window.WR.inferredCode(c)", code) is False, code
    assert _ev(page, "() => window.DI.describe(37, 3, null)")["source"] == "chart, survey zone B"


def test_bridged_water_is_inferred_never_the_owners(page):
    """Owner item 30 (2026-12-28, 0051 amendment): the gap bridged along a known line holds a depth copied from the bank
    end. Tap card, route marking, route panel, legend and Symbols page say bridged, inferred, not measured; it carries
    the warnings of inferred water (amber edge, yellow near the slider, low confidence) and is never read as the
    owner's observation."""
    from gisnav import deepwater as DW, depthconf as D
    assert DW.CONF_BRIDGE == 11 != D.CONF_OWNER and D.CONF_NAMES[11].startswith("bridged, inferred")
    assert _ev(page, "() => [window.DI.CONF_BRIDGE, window.WR.CONF_BRIDGE, window.DI.KNOWN_MAX, window.WR.KNOWN_MAX]") == [11] * 4
    for v, depth in ((97, "31 ft"), (251, "more than 82 ft (25 m)")):
        d = _ev(page, "(v) => window.DI.describe(v, 11, null)", v)
        assert d["depth"] == depth and d["confidence"] == "low" and d["inferred"] is True, d
        assert d["source"].startswith("bridged, inferred") and "Not measured" in d["source"] and "owner" not in d["source"]
    assert _ev(page, "() => window.DI.describe(37, 8, null)")["source"] == "owner's observation"     # the owner's own stay
    assert _ev(page, "() => [window.WR.inferredCode(11), window.WR.zocLow(11), window.WR.zocLow(8)]") == [True, True, False]
    r = _ev(page, "() => window.leg('bridge')")
    assert r["found"] and r["bridge_km"] > 0.3 and r["zoc_km"] == pytest.approx(r["bridge_km"]) and r["inf_km"] == 0
    assert r["thin_km"] == 0 and r["shoalest_code"] == 11
    r = _ev(page, "() => window.leg('bridge_thin')")
    assert r["found"] and r["thin_km"] == pytest.approx(r["bridge_thin_km"]) and r["bridge_thin_km"] > 0.3 and r["loose_km"] == 0
    t = _text(page, zoc_m=1500, bridge_m=1500, shoalest_code=11, shoalest_ft=31)
    assert t["head"].endswith("shallowest 31 ft (bridged)") and t["notes"] == []
    assert "Amber: 0.81 nm (1.50 km) bridged, inferred: the depth is copied from the bank end, not measured." in t["details"], t
    assert "survey zone" not in _all(t) and "owner" not in _all(t).lower()
    t = _text(page, zoc_m=1500, bridge_m=1500, bridge_thin_m=900, thin_m=900)
    assert "Bridged, not measured (yellow): 0.49 nm (0.90 km) under 5.5 ft" in t["notes"], t
    t = _text(page, shallow_m=800, shallow_inf_m=800, bridge_m=800)
    assert any("(inferred)" in n and "satellite" not in n for n in t["notes"]), t
    assert any("bridged" in x[1] for x in _ev(page, "() => window.PL.legend(true, true)"))
    page_json = (VIEWER / "glossary.json").read_text(encoding="utf-8")
    assert "bridged gap (inferred: the depth is copied from the bank end, not measured)" in page_json


def test_not_water_cell_names_its_source(page):
    """Finding 20: a zero cell from the satellite mask is not 'chart, high'."""
    for code in (7, 9):
        d = _ev(page, "(c) => window.DI.describe(0, c, null)", code)
        assert d["inferred"] is True and "satellite" in d["source"] and d["confidence"] != "high", d
    d = _ev(page, "() => window.DI.describe(0, 4, null)")
    assert d["inferred"] is False and d["source"] == "chart, survey zone C"
    assert _ev(page, "() => window.DI.describe(0, 0, null)")["source"] == "chart"


def test_tap_readout_says_when_the_band_was_not_read(page):
    """Finding 14 (wording): zoomed out past the finest band, the readout says the band was not read instead of
    reading as a plain charted depth; with the band it keeps the band wording."""
    d = _ev(page, "() => window.DI.describe(1, 5, null, { bandUnread: true, chartHere: true })")
    assert d["source"].startswith("chart, survey zone D") and "zoom in to 12" in d["source"], d
    assert d["inferred"] is False
    d = _ev(page, "() => window.DI.describe(1, 5, null, { bandUnread: true, chartHere: false })")   # pre-0049 raster,
    assert d["inferred"] is True                                                                     # no chart: satellite
    band = {"m1": 0, "m2": 5.4, "d1": 0, "d2": 18}
    d = _ev(page, "(b) => window.DI.describe(1, 5, b, { bandUnread: false })", band)
    assert "chart depth band only" in d["source"] and "zoom in" not in d["source"]
    # review #147 finding 1: satellite codes 7 and 9 inside a chart band, zoomed out: the routed value only (the cell
    # may be held at the band's limit), the same figure as zoomed in, and "zoom in", never "no chart here"
    band6 = {"m1": 1.8288, "m2": 3.6576, "d1": 6, "d2": 12}
    for code in (7, 9):
        near = _ev(page, "([c, b]) => window.DI.describe(19, c, b, { bandUnread: false, chartHere: true })", [code, band6])
        far = _ev(page, "(c) => window.DI.describe(19, c, null, { bandUnread: true, chartHere: true })", code)
        assert near["depth"] == "6 ft" and far["depth"] == "6 ft", (code, near, far)
        assert "about" not in far["depth"] and "no chart here" not in far["source"], (code, far)
        assert "zoom in to 12 or closer for the chart's depth band" in far["source"], (code, far)
        assert far["inferred"] is True and far["confidence"] == near["confidence"], (code, far)
        # no depth area of any band under the tap: the satellite estimate wording and "no chart here" stay
        none = _ev(page, "(c) => window.DI.describe(19, c, null, { bandUnread: true, chartHere: false })", code)
        assert none["depth"].startswith("about ") and "no chart here" in none["source"], (code, none)
        assert "zoom in" not in none["source"], (code, none)
    d = _ev(page, "() => window.DI.describe(20, 7, null)")                   # finding 10: no 250 m clause
    assert "250 m" not in d["source"] and d["inferred"] is True


# ------------------------------------------------------------------------------------------------- inferred tint

def _hue(c):
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def _colours(expr):
    return [x for x in json.dumps(expr).replace('"', " ").split() if x.startswith("#")]


def test_satellite_depth_areas_are_orange_not_the_chart_blue(page):
    """Finding 6: the satellite depth-area fills are an orange ramp on the chart's band edges, in new packs (the
    generated fragment) and in packs built before (the viewer's override); none is a chart depth colour."""
    from gisnav.marine import bands
    from gisnav.sdb import style as SS
    js = _ev(page, "() => window.DI.INFERRED_AREA_FILL")
    assert js == SS.area_fill("day")
    frag = json.loads((paths.REPO / "src" / "gisnav" / "style" / "fragments" / "sdb.json").read_text(encoding="utf-8"))
    day = {l["id"]: l for l in frag["layers"]}
    for lid in ("sdb-area", "sdb-hd-area"):
        assert day[lid]["paint"]["fill-color"] == js
    d = bands.depth_config()
    chart = {c.lower() for c in d["day"] + [d["drying"]["day"]]}
    cols = _colours(js)
    assert len(cols) == 6 and not chart & {c.lower() for c in cols}
    assert all(15 <= _hue(c) <= 40 for c in cols), [(c, _hue(c)) for c in cols]     # the orange family
    out = _ev(page, """() => ['sdb-area', 'sdb-hd-area', 'marine-depare', 'sdb-contour'].map((id) =>
        window.DI.inferredAreaPaint({ id, type: id === 'sdb-contour' ? 'line' : 'fill', paint: { 'fill-color': '#5d8fc9' } }))""")
    assert [o["paint"]["fill-color"] == js for o in out] == [True, True, False, False]


def _norm(layers):
    """Layers without empty layout objects (the viewer may add one where the fragment has none)."""
    return [{k: v for k, v in l.items() if not (k == "layout" and not v)} for l in layers]


def test_inferred_layers_declutter_new_and_old_packs(page):
    """Owner, 2026-12-07: "at intermediate/higher zoom levels the inferred coral and other features are way too busy".
    New packs (the generated fragment) and packs built before (the viewer's declutterInferred) draw the same
    satellite-depth layers: contours by zoom, a halo under 3 and 6 ft only, figures further apart and a 0-3 ft shoal
    fill marked to draw over the imagery. Only sdb-* layers change; a pack already carrying the rule is unchanged."""
    from gisnav.sdb import style as SS
    frag = json.loads((paths.REPO / "src" / "gisnav" / "style" / "fragments" / "sdb.json").read_text(encoding="utf-8"))
    new = frag["layers"]
    # an old pack: the pre-2026-12-07 layers (no shoal fill; every level from z12, halo under every line)
    old = []
    for l in json.loads(json.dumps(new)):
        if l["id"].endswith("shoal") or l["id"] == "sdb-overview-spot":      # neither was in those packs
            continue
        if l["id"].endswith(("contour", "contour-halo")):
            l["filter"] = ["any", [">=", ["zoom"], 12], ["in", ["get", "depth_ft"], ["literal", [6, 12, 30]]]]
            l["paint"]["line-width"] = ["interpolate", ["linear"], ["zoom"], 11, 0.6, 14, 1.3, 17, 1.8]
            l["paint"]["line-opacity"] = 0.9
        if l["id"].endswith("contour-label"):
            del l["filter"]
            l["layout"]["symbol-spacing"] = 220
        if l["id"].endswith("spot"):
            l["layout"]["text-padding"] = 2
        old.append(l)
    other = {"id": "marine-depcnt", "type": "line", "source": "marine", "source-layer": "depcnt",
             "filter": ["==", 1, 1], "paint": {"line-width": 1}}
    js_old = _ev(page, "(ls) => window.DI.declutterInferred(ls)", old + [other])
    js_new = _ev(page, "(ls) => window.DI.declutterInferred(ls)", new)
    assert _norm(js_old[:-1]) == _norm([l for l in new if l["id"] != "sdb-overview-spot"]) and js_old[-1] == other
    assert _norm(js_new) == _norm(new)
    # the viewer's constants are the generator's
    js = _ev(page, """() => [window.DI.SDB_CONTOUR_FILTER, window.DI.SDB_HALO_FILTER, window.DI.SDB_SPOT_PADDING,
                             window.DI.SDB_SHOAL_FILTER, window.DI.OVER_IMAGERY]""")
    assert js == [SS.CONTOUR_FILTER, SS.HALO_FILTER, SS.SPOT_PADDING, SS.SHOAL_FILTER, SS.OVER_IMAGERY]
    day = {l["id"]: l for l in new}
    for pre in ("", "hd-"):
        sh = day[f"sdb-{pre}shoal"]
        assert sh["metadata"][SS.OVER_IMAGERY] is True and sh["metadata"]["gisnav:inferred"] is True
        assert sh["paint"]["fill-color"] == SS.INK["day"]
        assert frag["night"][f"sdb-{pre}shoal"]["fill-color"] == SS.INK["night"]


def _drawn(flt, depth_ft, zoom):
    """Evaluate the contour filter (its [">=", zoom, match] form) for one level at one zoom."""
    op, _, (m, _, *pairs) = flt
    assert op == ">=" and m == "match"
    table = dict(zip(pairs[:-1:2], pairs[1:-1:2]))
    return zoom >= table.get(depth_ft, pairs[-1])


def test_inferred_contour_levels_by_zoom():
    """The contour rule in words: 6 and 12 ft from the first zoom, 3 ft from z13, 9 ft from z14, every level (the
    10 m layer's every foot, 18-30 ft) from z15; the halo only under 3 and 6 ft."""
    from gisnav.sdb import style as SS
    want = {11: {6, 12}, 12: {6, 12}, 13: {3, 6, 12}, 14: {3, 6, 9, 12},
            15: {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 18, 24, 30}}
    for z, lv in want.items():
        got = {d for d in [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 18, 24, 30] if _drawn(SS.CONTOUR_FILTER, d, z)}
        assert got == lv, (z, got)
    assert SS.HALO_FILTER[1] == SS.CONTOUR_FILTER and SS.HALO_FILTER[2][2] == ["literal", [3, 6]]


# ------------------------------------------------------------------------------------------------- route texts

BASE = {"dist_m": 18300, "shallow_m": 0, "shallow_inf_m": 0, "shoalest_ft": 12, "shoalest_code": 3, "zoc_m": 0,
        "gebco_m": 0, "inf_m": 0, "thin_m": 0, "thin7_m": 0, "loose_m": 0, "hard_m": 0, "hard_max_ft": 0, "no_route": []}


def _text(page, n=2, dft=4, **kw):
    return _ev(page, "([t, n, d]) => window.PL.waterText(t, n, d)", [{**BASE, **kw}, n, dft])


def _all(t):
    """Notes and details (behind the Details tap) together."""
    return " ".join(t["notes"] + t["details"])


def test_route_notes_never_call_satellite_estimates_charted(page):
    """Finding 5: red over satellite estimates says so; the headline's shallowest figure names its source."""
    t = _text(page, shallow_m=800, shallow_inf_m=800, shoalest_ft=3, shoalest_code=7)
    notes = " ".join(t["notes"])
    assert "charted" not in notes and "Too shallow (red): 0.43 nm (0.80 km) under 4 ft (satellite)" in notes, notes
    assert t["head"].endswith("shallowest 3 ft (satellite)"), t["head"]
    assert "Shallowest 3 ft: routed depth (satellite less 1 ft)." in t["details"], t
    assert "satellite estimate" not in t["head"] + notes, (t, "Q1: route texts show the routed value, not the estimate")
    t = _text(page, shallow_m=800, shallow_inf_m=300, shoalest_ft=2, shoalest_code=4)
    assert "0.16 nm (0.30 km) of it satellite" in " ".join(t["notes"]) and t["head"].endswith("shallowest 2 ft (charted)")
    for code, short, full in [(9, "satellite", "routed depth (satellite less 2 ft)"), (10, "GEBCO", "by the GEBCO grid"),
                              (8, "owner's", "by the owner's depth"), (23, "unknown source", "source unknown to this app version")]:
        t = _text(page, shoalest_code=code)
        assert t["head"].endswith(f"({short})") and f"Shallowest 12 ft: {full}." in t["details"], (code, t)
    t = _text(page, hard_m=2000, hard_max_ft=6)
    assert "Coral or rock: 1.08 nm (2.00 km) with 6 ft or less" in t["notes"] and "charted" not in " ".join(t["notes"])
    assert "Coral and rock: Allen Coral Atlas, and coral heads found in Sentinel-2 pictures where marked." in t["details"]


def test_route_texts_follow_the_router(page):
    """Finding 10: code-9 stretches are flagged for the model's range, under the need + 1.5 ft (owner item 42; not
    'under 1.5 ft below keel'); GEBCO is not
    a survey zone; the inferred note has no 250 m clause."""
    notes = _all(_text(page, loose_m=900, thin_m=900))
    assert "Outside checked range (yellow): 0.49 nm (0.90 km) under 5.5 ft" in notes and "under 1.5 ft" not in notes, notes
    notes = _all(_text(page, thin7_m=900, thin_m=900))
    assert "Thin water (yellow): 0.49 nm (0.90 km) under 1.5 ft below keel" in notes and "checked range" not in notes
    notes = _all(_text(page, zoc_m=5000, gebco_m=5000))
    assert "GEBCO global grid" in notes and "survey zone" not in notes, notes
    notes = _all(_text(page, zoc_m=7000, gebco_m=5000))
    assert "1.08 nm (2.00 km) over survey zone C, D or U" in notes and "GEBCO" in notes, notes
    notes = _all(_text(page, inf_m=5000))
    assert "Satellite depths: 2.70 nm (5.00 km)." in notes and "250 m" not in notes and "orange" not in notes
    # and the router gives the figures by cause
    r = _ev(page, "() => window.leg('loose_thin')")
    assert r["found"] and r["loose_km"] > 0.3 and r["thin7_km"] == 0 and r["thin_km"] == pytest.approx(r["loose_km"])
    for name in ("loose_deep", "loose_edge"):                # owner item 42: not under 5.5 ft, not flagged
        r = _ev(page, f"() => window.leg('{name}')")
        assert r["found"] and r["loose_km"] == 0 and r["thin_km"] == 0 and r["inf_km"] > 0.3, (name, r)
    r = _ev(page, "() => window.leg('gebco')")
    assert r["found"] and r["gebco_km"] > 0.3 and r["zoc_km"] >= r["gebco_km"] - 1e-9


def test_route_notes_hold_only_what_to_act_on(page):
    """Owner, 2026-12-07: "too busy with explainer text and colors", then "much shorter and only important info is
    called out". The notes: no route, red, thin water, outside the checked range, coral or rock, one short line each;
    everything else (amber, the satellite share, the shallowest depth's source) is in the details; no orange edge is
    named anywhere."""
    t = _text(page, thin7_m=500, loose_m=1352, thin_m=1852, inf_m=18000, net_m=4000, zoc_m=3000, hard_m=2000,
              hard_max_ft=6)
    assert t["notes"] == ["Thin water (yellow): 0.27 nm (0.50 km) under 1.5 ft below keel",
                          "Outside checked range (yellow): 0.73 nm (1.35 km) under 5.5 ft",
                          "Coral or rock: 1.08 nm (2.00 km) with 6 ft or less"], t
    d = " ".join(t["details"])
    assert "survey zone C, D or U" in d and "on channels traced from the imagery" in d and "orange" not in d
    t = _text(page, shallow_m=800, inf_m=18000)
    assert t["notes"] == ["Too shallow (red): 0.43 nm (0.80 km) under 4 ft"], t
    assert _text(page, inf_m=18000)["notes"] == []                     # all on good satellite depths: no note
    assert _text(page, shoalest_ft=6, shoalest_code=7)["head"].endswith("shallowest 6 ft (satellite)")


def test_router_reports_red_over_satellite_and_the_shoalest_source(page):
    """Finding 5 at the router: the red stretch over a code-7 flat is counted as inferred and the shoalest cell's code
    comes back with it."""
    r = _ev(page, "() => window.leg('sat_flat')")
    assert r["found"] and r["shallow_km"] > 0.1
    assert r["shallow_inf_km"] == pytest.approx(r["shallow_km"], rel=0.15), r
    assert r["shoalest"] == 10 and r["shoalest_code"] == 7


def test_no_passage_leg_headline_and_distance(page):
    """Finding 8: a leg with no passage gives a 'No passage on leg N' headline and is left out of the distance."""
    legs = [{"water": True, "dist_m": 2000, "shallow_m": 0, "shoalest_ft": 12, "shoalest_code": 3},
            {"water": True, "noRoute": True, "dist_m": 25000, "shallow_m": 0, "reason": "no passage through charted water"}]
    t = _ev(page, "(legs) => window.PL.totals(legs)", legs)
    assert t["dist_m"] == 2000 and t["no_route"] == [2]
    w = _ev(page, "([t]) => window.PL.waterText({ ...t, reason: 'x' }, 3, 4)", [t])
    assert w["head"].startswith("No passage on leg 2") and "1.08 nm" in w["head"], w
    assert w["notes"][0].startswith("No passage on leg 2 (x)") and "left out of the distance" in w["notes"][0]


def test_search_limit_leg_is_not_called_no_passage(page):
    """Router review 2026-12-05 (fix batch B, item 2): a leg the search gave up on (limit) reads 'No route found',
    with the advice to add a point between; 'No passage' stays for the legs where a route was ruled out."""
    legs = [{"water": True, "noRoute": True, "limit": True, "dist_m": 25000, "shallow_m": 0, "reason": "search limit reached"},
            {"water": True, "dist_m": 2000, "shallow_m": 0, "shoalest_ft": 12, "shoalest_code": 3}]
    t = _ev(page, "(legs) => window.PL.totals(legs)", legs)
    assert t["no_route"] == [1] and t["limit"] == [1] and t["dist_m"] == 2000
    w = _ev(page, "([t]) => window.PL.waterText(t, 3, 4)", [t])
    assert w["head"].startswith("No route found on leg 1") and "No passage" not in w["head"], w
    assert len(w["notes"]) == 1 and "search limit reached" in w["notes"][0] and "Add a point between" in w["notes"][0]
    assert "left out of the distance" in w["notes"][0]
    legs.append({"water": True, "noRoute": True, "dist_m": 900, "shallow_m": 0, "reason": "no passage through charted water"})
    t = _ev(page, "(legs) => window.PL.totals(legs)", legs)
    w = _ev(page, "([t]) => window.PL.waterText({ ...t, reason: 'no passage through charted water' }, 4, 4)", [t])
    assert w["head"].startswith("No passage on leg 3 · No route found on leg 1"), w
    assert w["notes"][0].startswith("No passage on leg 3 (no passage through charted water)")
    assert w["notes"][1].startswith("No route found on leg 1") and w["notes"][1].endswith("Drawn the same way.")


def test_leg_over_the_memory_ceiling_says_too_long(page):
    """Decision 0053: a leg the router did not search because it would pass its memory ceiling (mem) reads 'Too long',
    with the advice to add a point between; it is neither 'No passage' nor a search that gave up, and it is left
    out of the distance like them."""
    legs = [{"water": True, "dist_m": 2000, "shallow_m": 0, "shoalest_ft": 12, "shoalest_code": 3},
            {"water": True, "noRoute": True, "limit": True, "mem": True, "dist_m": 783000, "shallow_m": 0,
             "reason": "leg too long for this device: add a point between"}]
    t = _ev(page, "(legs) => window.PL.totals(legs)", legs)
    assert t["no_route"] == [2] and t["mem"] == [2] and t["limit"] == [] and t["dist_m"] == 2000
    w = _ev(page, "([t]) => window.PL.waterText(t, 3, 4)", [t])
    assert w["head"].startswith("Too long: leg 2") and "No passage" not in w["head"] and "No route found" not in w["head"], w
    assert len(w["notes"]) == 1 and w["notes"][0].startswith("Leg 2 too long for this device to search in one piece"), w
    assert "add a point between" in w["notes"][0] and "left out of the distance" in w["notes"][0]
