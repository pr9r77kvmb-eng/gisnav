"""Preferred owner lines (decision 0069; owner item 33, 2026-12-28: "route along your Bimini to Andros crossing"): the
router (viewer/waterrouting.js, preferLines) on a synthetic flat, and the manifest entry (gisnav.channels.prefer_entry).
The flat is open water, 10 m deep; the shortest way is straight along row 200; the preferred line leaves it at x 300,
bulges 120 cells (about 1 km) south and comes back at x 1100."""
import json
import mimetypes

import pytest

from gisnav import channels as C
from gisnav import paths

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
const ORG = WR.globalCell(-78.5, 25.5, 14).map((v) => (v >> 11) << 11);
const ll = ([x, y]) => WR.cellLonLat(ORG[0] + x + 0.5, ORG[1] + y + 0.5, 14);
const at = ([lon, lat]) => WR.globalCell(lon, lat, 14).map((v, i) => v - ORG[i]);
// c: {walls: [[x0, y0, x1, y1, v], ...], a, b, line, unless, opt}; cells outside the walls hold 100 (10.0 m)
window.run = async (c) => {
  const val = (gx, gy) => {
    const x = gx - ORG[0], y = gy - ORG[1];
    if (x < 0 || y < 0 || x > 1400 || y > 700) return 0;
    for (const [x0, y0, x1, y1, v] of c.walls || []) if (x >= x0 && x <= x1 && y >= y0 && y <= y1) return v;
    return 100;
  };
  const depth = new WR.Depth(async (z, X, Y) => {
    const t = new Uint8Array(2 * 65536).fill(3, 65536);
    for (let j = 0; j < 256; j++) for (let i = 0; i < 256; i++) {
      const gx = X * 256 + i, gy = Y * 256 + j;
      if (z === 14) { t[j * 256 + i] = val(gx, gy); continue; }
      let m = 0; for (let b = 0; b < 8; b++) for (let a = 0; a < 8; a++) m = Math.max(m, val(gx * 8 + a, gy * 8 + b));
      t[j * 256 + i] = m;
    }
    return t;
  });
  if (c.line) depth.prefer([{ id: 'p', coords: c.line.map(ll), unless: c.unless ? c.unless.map(ll) : null }]);
  const d = 4, r = await WR.routeLeg(depth, ll(c.a), ll(c.b), d, c.opt || {});
  const nd = WR.need(d), v = (x, y) => depth.v(14, x + ORG[0], y + ORG[1]);
  let bad = 0, maxY = 0, len = 0; const off = [];
  for (const p of r.pieces) for (let i = 1; i < p.coords.length; i++) {
    const A = at(p.coords[i - 1]), B = at(p.coords[i]);
    WR.walk((x, y) => { const w = v(x, y); if (p.shallow ? w < 1 : w < nd) bad++; maxY = Math.max(maxY, y);
      if (c.line && x > 330 && x < 1070) off.push(WR.lineDist(c.line, [x, y])); return true; }, A, B);
  }
  return { found: !!r.coords, bad, maxY, off: Math.max(0, ...off), km: r.coords ? WR.lineKm(r.coords) : 0, shallow_km: r.shallow_km,
           coords: r.coords, how: (r.stats.prefer || []).map((q) => q.used) };
};
window.ready = true;
</script></body></html>"""

LINE = [[300, 200], [700, 320], [1100, 200]]
A, B = [100, 200], [1300, 200]


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://pf.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0]) \
                if f.exists() else route.fulfill(status=404)
        pg.route("http://pf.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://pf.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg
        assert errors == []
        br.close()


def _run(page, **kw):
    return page.evaluate("(c) => window.run(c)", {"a": A, "b": B, "line": LINE, **kw})


@pytest.mark.parametrize("a,b", [(A, B), (B, A), (LINE[0], LINE[-1])], ids=["west-east", "east-west", "line-ends"])
def test_a_route_past_both_ends_takes_the_line(page, a, b):
    plain = _run(page, a=a, b=b, line=None)
    r = _run(page, a=a, b=b)
    assert plain["found"] and plain["maxY"] < 210 and plain["how"] == []
    assert r["how"] == ["taken"] and r["bad"] == 0 and r["shallow_km"] == 0
    # the corridor: 3 coarse cells (24) and the line's own block, both ways at a bend: at most 46 cells
    assert r["off"] < 46 and r["maxY"] > 275                       # inside the line's corridor, not smoothed back
    assert plain["km"] < r["km"] < 1.1 * plain["km"]
    assert _run(page, a=a, b=b, opt={"prefer": False})["coords"] == plain["coords"]


def test_the_other_lines_own_trip_is_left_alone(page):
    plain = _run(page, line=None)
    for a, b in ((A, B), (B, A)):
        assert _run(page, a=a, b=b, unless=[A, B])["how"] == ["unless"]
    assert _run(page, unless=[A, B])["coords"] == plain["coords"]
    assert _run(page, unless=[A, [1300, 600]])["how"] == ["taken"]        # one end of that trip only: 3.5 km away


def test_a_route_past_one_end_only_is_unchanged(page):
    for a, b in (([100, 200], [800, 200]), ([400, 200], [1300, 200]), ([300, 200], [300, 600])):
        r = _run(page, a=a, b=b)
        assert r["how"] == [] and r["coords"] == _run(page, a=a, b=b, line=None)["coords"]


@pytest.mark.parametrize("walls,how", [([[690, 260, 710, 400, 0]], "closed"),            # land across the line
                                       ([[690, 260, 710, 400, 10]], "closed"),           # 3 ft across it at 4 ft
                                       ([[690, 260, 710, 400, 255]], "closed")],         # no depth across it
                         ids=["land", "shallow", "no-data"])
def test_depth_rules_hold_on_the_line(page, walls, how):
    """The line opens nothing: closed anywhere across its corridor, the route stays as it was."""
    r = _run(page, walls=walls)
    assert r["how"] == [how] and r["bad"] == 0
    assert r["coords"] == _run(page, walls=walls, line=None)["coords"]


def test_red_is_never_added(page):
    """Least-shallow route (3 ft bar across the whole flat at 4 ft): the line is taken with the same red, not with more."""
    bar = [[900, 0, 905, 700, 10]]
    r, plain = _run(page, walls=bar), _run(page, walls=bar, line=None)
    assert plain["shallow_km"] > 0 and r["how"] == ["taken"] and r["bad"] == 0
    assert r["shallow_km"] <= plain["shallow_km"] * 1.2                      # the same bar, crossed at a slant
    wide = bar + [[600, 260, 700, 400, 10]]                                  # and a shoal on the line itself
    r = _run(page, walls=wide)
    assert r["how"] == ["red"] and r["coords"] == _run(page, walls=wide, line=None)["coords"]


def test_a_long_way_round_is_not_taken(page):
    r = _run(page, line=[[300, 200], [700, 500], [1100, 200]])
    assert r["how"] == ["longer"] and r["maxY"] < 210


def test_bahamas_entry_and_schema():
    """The owner's preference as shipped: the crossing over the Morgan's Bluff line, and the schema takes the entry."""
    import jsonschema
    e = C.prefer_entry("bahamas")
    own = {f["id"]: f["geometry"]["coordinates"] for f in
           json.loads((paths.REPO / "curated" / "bahamas-channels-owner.geojson").read_text(encoding="utf-8"))["features"]}
    assert [x["id"] for x in e["lines"]] == ["own-bimini-andros-crossing"]
    assert e["lines"][0]["coords"] == own["own-bimini-andros-crossing"]
    mb = own["own-bimini-morgans-bluff"]
    assert e["lines"][0]["unless"] == [mb[0], mb[-1]]
    sch = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(e, {**sch["properties"]["routing"]["properties"]["prefer"], "$defs": sch["$defs"]})
    assert C.prefer_entry("everglades") is None


def test_unknown_line_is_refused(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"preferences": [{"line": "no-such-line", "over": "own-bimini-morgans-bluff"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="no-such-line"):
        C.prefer_entry("bahamas", p)
