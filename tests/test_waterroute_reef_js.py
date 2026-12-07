"""The router's zone plane and channel network (decision 0055 amendment 2026-12-07; owner: "the router being built around
motorboaters should stay inside the reef of Andros [...] When our confidence level is high and inferred features are on
the route should look cleaner"). waterrouting.js on a synthetic raster in headless Chromium:
- a reef (land) with a gap between a lagoon and the outside: the way round outside is the shorter; with the zone
  plane the route keeps inside through the gap, without it (opt.zones false, or no plane) it goes round outside;
- the gap closed at the slider: the route still goes outside (the zone costs, it never closes);
- a stretch over loose satellite cells (routed under the need + 1.5 ft, owner item 42) on a traced piece open at the slider is not marked loose (yellow), and is
  marked where the piece is not open at the slider; red never changes."""
import mimetypes

import pytest

from gisnav import paths

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
window.WR = WR;
const ORG = WR.globalCell(-77.9, 24.9, 14).map((v) => (v >> 11) << 11);
ORG[0] += 1024; ORG[1] += 704;                         // whole coarse cells: fine offset 0 starts a coarse cell
function makeDepth(fine, zone, net) {
  const val = (gx, gy) => fine(gx - ORG[0], gy - ORG[1]);
  const d = new WR.Depth(async (z, x, y) => {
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
  if (zone || net) d.connectors(async (z, x, y) => {             // z11: plane 0 none, plane 1 net, plane 2 zone
    const t = new Uint8Array(3 * 65536);
    for (let j = 0; j < 256; j++) for (let i = 0; i < 256; i++) {
      const cx = (x * 256 + i) * 8 - ORG[0], cy = (y * 256 + j) * 8 - ORG[1], k = j * 256 + i;
      if (net) t[65536 + k] = net(cx, cy);
      if (zone) t[2 * 65536 + k] = zone(cx, cy);
    }
    return t;
  });
  return d;
}
const ll = (x, y) => WR.cellLonLat(ORG[0] + x + 0.5, ORG[1] + y + 0.5, 14);
const box = (x0, y0, x1, y1, f) => (x, y) => (x < x0 || x > x1 || y < y0 || y > y1 ? [0, 0] : f(x, y));
// water 0..800 x 0..400 at 4 m (37 dm, CATZOC B); a reef wall (0) along x = 384..415 from y = 0 to 263, open for
// y in [96, 128) (the gap: 40 dm, or 10 dm when closed); the outside strip y >= 264 is open all along.
// A at (100, 200), B at (700, 200): round the wall's end outside (y 264) is about 64 cells off the line, through the
// gap about 88: outside is shorter.
const reefWorld = (gap) => box(0, 0, 800, 400, (x, y) => {
  if (x >= 384 && x <= 415 && y < 264) return y >= 96 && y < 128 ? [gap, 3] : [0, 0];
  return [37, 3];
});
const outside = (cx, cy) => (cy >= 264 ? WR.ZONE_OUT : 0);
window.reefLeg = async (gap, zones, opt = {}) => {
  if (opt.weak) opt = { ...opt, cost: { ...WR.COST, zone: { out: 0.02, front: 0, bank: 0 } } };   // cost alone: outside
  const d = makeDepth(reefWorld(gap), zones ? outside : null, null);
  const r = await WR.routeLeg(d, ll(100, 200), ll(700, 200), 4, opt);
  const ys = (r.coords || []).map((c) => WR.globalCell(c[0], c[1], 14)[1] - ORG[1]);
  return { found: !!r.coords, km: r.coords ? WR.lineKm(r.coords) : 0, shallow_km: r.shallow_km, out_km: r.out_km ?? null,
           edge_km: r.edge_km ?? null, inside: r.stats.inside ?? null, ymin: Math.min(...ys), ymax: Math.max(...ys) };
};
// loose satellite cells (code 9) at 15 dm (4.9 ft: flagged at 4 ft, under 5.5 ft; owner item 42) in x 300..340, the rest 60 dm charted; a traced piece (plane 1) at the given
// level along y 192..207 over the whole width
window.netLeg = async (level) => {
  const fine = box(0, 0, 700, 400, (x, y) => (x >= 300 && x <= 340 ? [15, 9] : [60, 3]));
  const d = makeDepth(fine, null, level ? (cx, cy) => (cy >= 192 && cy < 208 ? level : 0) : null);
  const r = await WR.routeLeg(d, ll(100, 200), ll(600, 200), 4, { flag: false });
  return { found: !!r.coords, loose_km: r.loose_km, thin_km: r.thin_km, inf_km: r.inf_km, net_km: r.net_km, shallow_km: r.shallow_km };
};
window.ready = true;
</script></body></html>"""


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://reef.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://reef.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://reef.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg
        assert errors == []
        br.close()


def test_zone_keeps_the_route_inside_where_a_way_is_open(page):
    out = page.evaluate("() => window.reefLeg(40, false)")             # no zone plane: the shorter way, outside
    assert out["found"] and out["ymax"] >= 264, out
    ins = page.evaluate("() => window.reefLeg(40, true)")               # zone plane: through the gap
    assert ins["found"] and ins["ymax"] < 264 and ins["ymin"] < 128 and ins["out_km"] == 0, ins
    assert ins["km"] > out["km"] and ins["shallow_km"] == 0
    off = page.evaluate("() => window.reefLeg(40, true, { zones: false })")
    assert off["ymax"] >= 264 and off["km"] == pytest.approx(out["km"], abs=1e-9)


def test_inside_search_keeps_the_route_inside_where_costs_alone_do_not(page):
    """pg-run #332 (verify #331 finding 1): zone costs too weak to keep the route in; the inside search (the outside
    closed but near the ends) finds the way through the gap and takes it (no longer than INSIDE.max x)."""
    weak = page.evaluate("() => window.reefLeg(40, true, { weak: true, inside: false })")
    assert weak["ymax"] >= 264 and weak["edge_km"] > 0.2, weak
    ins = page.evaluate("() => window.reefLeg(40, true, { weak: true })")
    assert ins["inside"]["used"] and ins["inside"]["found"] == "closed", ins
    assert ins["ymax"] < 264 and ins["edge_km"] == 0 and ins["shallow_km"] == 0, ins
    shut = page.evaluate("() => window.reefLeg(10, true, { weak: true })")   # the gap closed at the slider: outside
    assert shut["found"] and shut["ymax"] >= 264 and shut["shallow_km"] == 0, shut
    assert (shut["inside"] or {}).get("found") in (None, False, "cost"), shut     # the closed search finds nothing


def test_zone_never_closes_the_way_outside(page):
    r = page.evaluate("() => window.reefLeg(10, true)")                 # gap under the slider: outside, no red
    assert r["found"] and r["ymax"] >= 264 and r["shallow_km"] == 0 and r["out_km"] > 0.2, r


def test_traced_piece_open_at_the_slider_is_not_marked_loose(page):
    none = page.evaluate("() => window.netLeg(0)")
    assert none["found"] and none["loose_km"] > 0.3 and none["net_km"] == 0, none
    on = page.evaluate("() => window.netLeg(16)")                       # piece open at 5 ft >= the 4 ft slider
    assert on["loose_km"] == 0 and on["thin_km"] == 0 and on["net_km"] > 4, on
    assert on["inf_km"] == pytest.approx(none["inf_km"]) and on["shallow_km"] == 0
    low = page.evaluate("() => window.netLeg(10)")                      # piece open at 3 ft only: still marked
    assert low["loose_km"] == pytest.approx(none["loose_km"]) and low["net_km"] == 0, low
