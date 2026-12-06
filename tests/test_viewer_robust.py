"""Robustness of the viewer (Fable app critique 2026-12-05, pg-run #92; fix pass 2): the modules (waterrouting.js,
plan.js, compass.js) run in Playwright Chromium on a blank page, as in test_viewer_nav.py. The stalled and cancelled
pack download (finding 16) runs against the full app in test_viewer.py
(test_stalled_or_cancelled_download_keeps_old_version).

Findings covered here: 15 (depth tiles bounded and released; routing gives the screen back), 17 (planner races: a stale
result never lands; taps during routing wait; Plan twice restores once), 18 (compass limits shown)."""
import mimetypes

import pytest

from gisnav import paths

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as WR from './waterrouting.js';
import * as PL from './plan.js';
import * as CO from './compass.js';
window.WR = WR; window.PL = PL; window.CO = CO;
const ORG = WR.globalCell(-78.5, 25.5, 14).map((v) => (v >> 11) << 11);
// Open water 40 dm (13 ft) with walls every 300 cells, each with a gap at its top: a leg across makes the search work.
window.W = 3000;
const fine = (x, y) => { if (x < 0 || y < 0 || x > window.W || y > 1500) return 0;
  if (x % 300 > 280 && y % 600 > 60) return 0; return 40 + ((x * 7 + y * 13) % 40); };
function tile(z, x, y) {
  const t = new Uint8Array(2 * 65536);
  for (let j = 0; j < 256; j++) for (let i = 0; i < 256; i++) {
    const k = j * 256 + i, gx = x * 256 + i - (z === 14 ? ORG[0] : ORG[0] / 8), gy = y * 256 + j - (z === 14 ? ORG[1] : ORG[1] / 8);
    if (z === 14) { t[k] = fine(gx, gy); t[65536 + k] = 3; continue; }
    let m = 0; for (let b = 0; b < 8; b += 2) for (let a = 0; a < 8; a += 2) m = Math.max(m, fine(gx * 8 + a, gy * 8 + b));
    t[k] = m;
  }
  return t;
}
window.ll = (x, y) => WR.cellLonLat(ORG[0] + x + 0.5, ORG[1] + y + 0.5, 14);
window.tile = tile;
window.loads = 0;
window.delay = 0;
window.makeDepth = (cap) => new WR.Depth(async (z, x, y) => { window.loads++; return tile(z, x, y); }, cap);

// plan.js against a stub map and DOM: the pack's depth raster is `tile`, read after `delay` ms per tile.
const els = {};
const $ = (id) => els[id] || (els[id] = Object.assign(document.createElement(id === 'pl-depth' ? 'input' : 'div'), { id }));
window.$ = $;
window.statuses = [];
const map = new Proxy({ getSource: (id) => (id === 'gisnav-plan' ? { setData() {} } : undefined),
                        getCenter: () => ({ lat: 25.5, lng: -78.5 }), getZoom: () => 12, getStyle: () => ({ layers: [] }) },
                      { get: (t, k) => (k in t ? t[k] : () => undefined) });
window.trailsDelay = 0;
window.manifest = { pack_version: '1', routing: { depth: { file: 'routing/depth.pmtiles' } } };
await PL.init({ map, $, status: (m) => window.statuses.push(m), manifest: () => window.manifest,
  packArchive: () => ({ getZxy: async (z, x, y) => { if (window.delay) await new Promise((r) => setTimeout(r, window.delay));
                                                     if (window.readFail) throw new DOMException('test read failure', 'NotReadableError');
                                                     return { data: tile(z, x, y).buffer }; } }),
  packText: async () => { await new Promise((r) => setTimeout(r, window.trailsDelay)); return null; },
  saveRoute: async () => {}, download: () => {} });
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


# ------------------------------------------------------------------------------------------------ finding 15

def test_depth_cache_is_bounded_and_a_running_leg_keeps_its_tiles(page):
    r = _ev(page, """async () => {
      const big = makeDepth(10000), small = makeDepth(4);
      const a = await WR.routeLeg(big, ll(20, 30), ll(2950, 1400), 4);
      const b = await WR.routeLeg(small, ll(20, 30), ll(2950, 1400), 4);
      const sizeAfter = small.c.size;
      // the tap readout path (load, no leg running) trims at once
      await small.load(14, [[0, 0], [1, 1], [2, 2], [3, 3], [4, 4], [5, 5]]);
      const after2 = small.c.size, newest = small.c.has(small.key(14, 5, 5)), oldest = small.c.has(small.key(14, 0, 0));
      small.clear();
      return { same: JSON.stringify(a.coords) === JSON.stringify(b.coords), found: !!a.coords, bigSize: big.c.size,
               sizeAfter, after2, newest, oldest, cleared: small.c.size, cap: WR.DEPTH_CAP };
    }""")
    assert r["found"] and r["same"], r              # a cap far below one leg's need never changes the route
    assert r["bigSize"] > 4 and r["sizeAfter"] == 4, r
    assert r["after2"] == 4 and r["newest"] and not r["oldest"], r
    assert r["cleared"] == 0 and r["cap"] == 150


def test_routing_gives_the_screen_back_and_stops_when_superseded(page):
    r = _ev(page, """async () => {
      window.W = 18000;                                                  // a long leg: some hundred ms of search
      const dep = makeDepth(10000);
      await WR.routeLeg(dep, ll(20, 30), ll(17950, 1400), 4);          // tiles loaded: the rest is search
      let ticks = 0, gap = 0, last = performance.now();
      const iv = setInterval(() => { const n = performance.now(); gap = Math.max(gap, n - last); last = n; ticks++; }, 5);
      const t0 = performance.now();
      const res = await WR.routeLeg(dep, ll(20, 30), ll(17950, 1400), 4);
      const ms = performance.now() - t0;
      clearInterval(iv);
      window.W = 3000;
      let err = null;
      try { await WR.routeLeg(dep, ll(20, 30), ll(2950, 1400), 4, { cancelled: () => true }); } catch (e) { err = e.name; }
      return { ms, ticks, gap, found: !!res.coords, err, pins: dep.pins };
    }""")
    assert r["found"] and r["ms"] > 250, r           # long enough to have frozen the page (0.42 s since 0053)
    assert r["ticks"] >= 5 and r["gap"] < 0.5 * r["ms"], r      # timers ran all through the search
    assert r["err"] == "AbortError" and r["pins"] == 0, r


# ------------------------------------------------------------------------------------------------ finding 17

def _reset(page, mode="water", saved=None):
    _ev(page, """async ([mode, saved]) => {
      window.delay = 0; window.trailsDelay = 0; window.statuses.length = 0; window.readFail = false;
      localStorage.clear();
      localStorage.setItem('gisnav:plan:mode:p' + (++window.__n || (window.__n = 1)), mode);
      const id = 'p' + window.__n;
      if (saved) localStorage.setItem('gisnav:plan:' + id, JSON.stringify(saved));
      await PL.setOn(false);
      PL.onPack(id, 'v1');
    }""", [mode, saved])


def test_planner_tap_during_routing_waits_and_pack_switch_drops_the_stale_leg(page):
    _reset(page)
    r = _ev(page, """async () => {
      const P = PL._state;
      await PL.setOn(true);
      await PL.add(...ll(100, 200));
      window.delay = 30;                                 // each depth tile takes 30 ms: the leg runs a while
      const run = PL.add(...ll(2900, 1300));
      await new Promise((r) => setTimeout(r, 60));
      const during = { busyThen: P.busy, stats: $('pl-stats').textContent, tap: await PL.add(...ll(500, 500)) };
      const stillOne = P.pts.length;
      PL.onPack('other', 'v1');                          // a pack switch while the leg routes
      const res = await run;
      return { ...during, stillOne, res, pts: P.pts.length, legs: P.legs.length, busy: P.busy,
               said: window.statuses.some((s) => s.startsWith('Still routing')), packId: P.packId };
    }""")
    assert r["busyThen"] and r["stats"] == "Routing ...", r
    assert r["tap"] is None and r["said"] and r["stillOne"] == 1, r
    assert r["res"] is None and r["packId"] == "other", r
    assert r["pts"] == 0 and r["legs"] == 0 and not r["busy"], r    # nothing of the old pack's leg in the new plan


def test_planner_slider_change_during_a_leg_routes_every_leg_at_the_new_depth(page):
    _reset(page)
    r = _ev(page, """async () => {
      const P = PL._state;
      await PL.setOn(true);
      await PL.add(...ll(100, 200));
      await PL.add(...ll(600, 250));
      window.delay = 30;
      const run = PL.add(...ll(2900, 1300));
      await new Promise((r) => setTimeout(r, 40));
      const re = PL.setDepth(6);                          // supersedes the running leg
      const res = await run;
      await re;
      return { res, pts: P.pts.length, legs: P.legs.length, dft: P.dft, busy: P.busy, failed: P.failed };
    }""")
    assert r["res"] is None, r                            # the stale leg never lands ...
    # ... but the tap is not dropped: the re-route takes it along (review #147 finding 7)
    assert r["pts"] == 3 and r["legs"] == 2 and r["dft"] == 6 and not r["busy"] and r["failed"] is None, r


# ------------------------------------------------------------------------------------------------ review #147 finding 3

def _saved4(page):
    pts = _ev(page, "() => [ll(100, 200), ll(600, 250), ll(2900, 1300), ll(2950, 1400)]")
    _reset(page, saved=pts)
    return pts


def test_planner_restore_never_saves_a_part_of_the_route(page):
    """An app kill while the saved route is being restored keeps every saved tap (the list is not rewritten point by
    point), and the restore ends with every tap routed."""
    _saved4(page)
    r = _ev(page, """async () => {
      const P = PL._state, k = 'gisnav:plan:' + P.packId;
      window.delay = 30; const run = PL.setOn(true);
      await new Promise((r) => setTimeout(r, 150));
      const mid = { busy: P.busy, saved: JSON.parse(localStorage.getItem(k)).length };
      await run;
      return { mid, pts: P.pts.length, legs: P.legs.length, saved: JSON.parse(localStorage.getItem(k)).length };
    }""")
    assert r["mid"] == {"busy": True, "saved": 4}, r
    assert r["pts"] == 4 and r["legs"] == 3 and r["saved"] == 4, r


def test_planner_slider_change_during_restore_reroutes_every_saved_tap(page):
    _saved4(page)
    r = _ev(page, """async () => {
      const P = PL._state, k = 'gisnav:plan:' + P.packId;
      window.delay = 30; const run = PL.setOn(true);
      await new Promise((r) => setTimeout(r, 150));
      await PL.setDepth(6); await run;
      return { pts: P.pts.length, legs: P.legs.length, saved: JSON.parse(localStorage.getItem(k)).length,
               failed: P.failed, dft: P.dft };
    }""")
    assert r == {"pts": 4, "legs": 3, "saved": 4, "failed": None, "dft": 6}, r


def test_planner_read_error_during_restore_shows_the_route_incomplete(page):
    """One failed depth read mid-restore: every saved tap is kept (shown and saved), the legs are not shown as a
    complete route, and the sheet says the route was not recalculated."""
    _saved4(page)
    r = _ev(page, """async () => {
      const P = PL._state, k = 'gisnav:plan:' + P.packId;
      window.delay = 40; let err = null;      // slow reads: the restore is still loading tiles at 60 ms
      const run = PL.setOn(true).catch((e) => { err = e.name; });
      await new Promise((r) => setTimeout(r, 60));
      window.readFail = true; await run; window.readFail = false;
      return { err, pts: P.pts.length, legs: P.legs.length, failed: P.failed, busy: P.busy,
               head: $('pl-stats').textContent, saved: JSON.parse(localStorage.getItem(k)).length };
    }""")
    assert r["pts"] == 4 and r["saved"] == 4 and r["legs"] == 0 and not r["busy"], r
    assert r["failed"] and r["head"].startswith("Route not recalculated"), r
    assert "nm" not in r["head"] and "points" not in r["head"], r


def test_planner_plan_twice_while_trails_load_restores_once(page):
    _reset(page, mode="land", saved=[[-78.50, 25.50], [-78.49, 25.51], [-78.48, 25.52]])
    r = _ev(page, """async () => {
      window.trailsDelay = 150;
      await Promise.all([PL.setOn(true), PL.setOn(true)]);
      return { pts: PL._state.pts.length, legs: PL._state.legs.length };
    }""")
    assert r == {"pts": 3, "legs": 2}, r


def test_planner_clear_stops_a_running_leg(page):
    _reset(page)
    r = _ev(page, """async () => {
      const P = PL._state;
      await PL.setOn(true);
      await PL.add(...ll(100, 200));
      window.delay = 30;
      const run = PL.add(...ll(2900, 1300));
      await new Promise((r) => setTimeout(r, 40));
      PL.clear();
      const res = await run;
      window.delay = 0;
      const next = await PL.add(...ll(100, 200));         // the planner works again at once
      return { res, pts: P.pts.length, busy: P.busy, next: !!next };
    }""")
    assert r == {"res": None, "pts": 1, "busy": False, "next": True}, r


# ------------------------------------------------------------------------------------------------ pg-run #245: stop a running leg

_LONG = """
      const P = PL._state, k = 'gisnav:plan:' + P.packId, shot = () => ({ busy: P.busy, stats: $('pl-stats').textContent,
        stopHidden: $('pl-stop').hidden, undoOff: $('pl-undo').disabled, clearOff: $('pl-clear').disabled,
        saveOff: $('pl-save').disabled });
      window.W = 18000;                                  // a 155 km leg: a second or more of search
      await PL.setOn(true);
      await PL.add(...ll(20, 30));
      const saved0 = localStorage.getItem(k);
      let landed = 0; const run = PL.add(...ll(17950, 1400)).then((p) => { landed++; return p; });
      await new Promise((r) => setTimeout(r, 200));
      const during = shot(), t0 = performance.now();
"""
_LONG_END = """
      const now = shot(), res = await run, ms = performance.now() - t0;
      await new Promise((r) => setTimeout(r, 400));      // nothing lands later
      window.W = 3000;
      return { during, now, res, ms, pts: P.pts.length, legs: P.legs.length, pending: P.pending, failed: P.failed,
               busy: P.busy, same: localStorage.getItem(k) === saved0, pins: P.depth ? P.depth.pins : 0, after: shot(),
               said: window.statuses[window.statuses.length - 1] };
"""


@pytest.mark.parametrize("how", ["$('pl-stop').click()", "$('pl-undo').click()", "PL.stop()"])
def test_planner_stop_and_undo_end_a_running_leg_and_leave_the_plan_as_it_was(page, how):
    """Owner, 2026-12-06: a running leg can be stopped. While the leg routes, Stop shows and Undo and Clear are on.
    Stop (and Undo: the tap being routed is the last point) ends the search within half a second; the tap is not
    added, points, legs and the saved list are what they were, and nothing lands afterwards."""
    _reset(page)
    r = _ev(page, "async () => {" + _LONG + how + ";" + _LONG_END + "}")
    d, now = r["during"], r["now"]
    assert d["busy"] and d["stats"] == "Routing ..." and not d["stopHidden"] and not d["undoOff"] and not d["clearOff"], r
    assert d["saveOff"], r                               # Save and GPX stay off while the route is not whole
    assert not now["busy"] and now["stopHidden"] and now["stats"] != "Routing ...", r      # the sheet resets at once
    assert r["res"] is None and r["ms"] < 500, r         # the search ended at its next pause
    assert r["pts"] == 1 and r["legs"] == 0 and r["pending"] is None and r["failed"] is None and not r["busy"], r
    assert r["same"] and r["pins"] == 0 and r["said"].startswith("Stopped"), r
    assert r["after"] == now, r                          # no late result changed the sheet


def test_planner_clear_button_ends_a_running_leg(page):
    """Clear is on while a leg routes and ends it: no points, no legs, and the search stops within half a second."""
    _reset(page)
    r = _ev(page, "async () => {" + _LONG + "$('pl-clear').click();" + _LONG_END + "}")
    assert r["during"]["busy"] and not r["during"]["clearOff"], r
    assert r["res"] is None and r["ms"] < 500 and r["pts"] == 0 and r["legs"] == 0 and not r["busy"], r
    assert r["now"]["stopHidden"] and r["pins"] == 0, r


def test_planner_stop_during_a_reroute_keeps_the_taps_without_legs(page):
    """Stop while the slider change re-routes: every tap is kept and saved, the legs (not checked at the new depth)
    are gone, the sheet says the route was not recalculated, and the next change routes them all."""
    _reset(page)
    r = _ev(page, """async () => {
      const P = PL._state, k = 'gisnav:plan:' + P.packId;
      await PL.setOn(true);
      for (const [x, y] of [[100, 200], [600, 250], [2900, 1300]]) await PL.add(...ll(x, y));
      const legs0 = P.legs.length;
      P.depth.clear(); window.delay = 30;
      const re = PL.setDepth(6);
      await new Promise((r) => setTimeout(r, 40));
      const busy = P.busy, pending = P.pending, shown = !$('pl-stop').hidden;
      $('pl-stop').click();
      const mid = { busy: P.busy, pts: P.pts.length, legs: P.legs.length, failed: P.failed, head: $('pl-stats').textContent,
                    saved: JSON.parse(localStorage.getItem(k)).length, saveOff: $('pl-save').disabled };
      await re; await new Promise((r) => setTimeout(r, 200));
      const late = { pts: P.pts.length, legs: P.legs.length, failed: P.failed };
      window.delay = 0;
      await PL.setDepth(8);
      return { legs0, busy, pending, shown, mid, late, pts: P.pts.length, legs: P.legs.length, failed: P.failed, dft: P.dft };
    }""")
    assert r["legs0"] == 2 and r["busy"] and r["pending"] is None and r["shown"], r
    assert r["mid"] == {"busy": False, "pts": 3, "legs": 0, "failed": "stopped", "saved": 3, "saveOff": True,
                        "head": "Route not recalculated: stopped"}, r
    assert r["late"] == {"pts": 3, "legs": 0, "failed": "stopped"}, r
    assert r["pts"] == 3 and r["legs"] == 2 and r["failed"] is None and r["dft"] == 8, r


def test_planner_undo_during_a_reroute_drops_the_last_tap_and_routes_the_rest(page):
    _reset(page)
    r = _ev(page, """async () => {
      const P = PL._state, k = 'gisnav:plan:' + P.packId;
      await PL.setOn(true);
      for (const [x, y] of [[100, 200], [600, 250], [2900, 1300]]) await PL.add(...ll(x, y));
      P.depth.clear(); window.delay = 30;
      const re = PL.setDepth(6);
      await new Promise((r) => setTimeout(r, 40));
      const busy = P.busy;
      $('pl-undo').click();
      const saved = JSON.parse(localStorage.getItem(k)).length;
      await re;
      await new Promise((r) => { const f = () => (P.busy ? setTimeout(f, 20) : r()); f(); });
      window.delay = 0;
      return { busy, saved, pts: P.pts.length, legs: P.legs.length, failed: P.failed, dft: P.dft,
               savedEnd: JSON.parse(localStorage.getItem(k)).length };
    }""")
    assert r == {"busy": True, "saved": 2, "pts": 2, "legs": 1, "failed": None, "dft": 6, "savedEnd": 2}, r


# ------------------------------------------------------------------------------------------------ finding 18

def test_compass_limits_are_shown(page):
    r = _ev(page, """() => {
      const L = (o) => CO.limits(o);
      return {
        good: L({ decl: -7.4, accuracy: 10, age: 100, since: 5000, year: 2027 }),
        magnetic: L({ decl: null, age: 100, since: 5000, year: 2027 }),
        stale: L({ decl: -7.4, age: 4000, since: 9000, year: 2027 }),
        none: L({ decl: -7.4, age: null, since: 3500, year: 2027 }),
        starting: L({ decl: -7.4, age: null, since: 500, year: 2027 }),
        uncal: L({ decl: -7.4, accuracy: -1, age: 100, since: 5000, year: 2027 }),
        poor: L({ decl: -7.4, accuracy: 35, age: 100, since: 5000, year: 2027 }),
        old: L({ decl: -7.4, age: 100, since: 5000, year: 2033.5 }),
        both: L({ decl: null, accuracy: -1, age: 100, since: 5000, year: 2027 }),
        year: CO.decimalYear(Date.UTC(2026, 6, 2)),
      };
    }""")
    assert r["good"] == {"weak": False, "mark": "", "text": ""}
    assert r["magnetic"]["mark"] == "M" and not r["magnetic"]["weak"] and "Needle magnetic" in r["magnetic"]["text"]
    assert "lon -84..-72, lat 20..28" in r["magnetic"]["text"]
    assert r["stale"]["weak"] and r["stale"]["mark"] == "no hdg" and "4 s" in r["stale"]["text"]
    assert r["none"]["weak"] and "No heading" in r["none"]["text"]
    assert not r["starting"]["weak"] and r["starting"]["mark"] == ""
    assert r["uncal"]["weak"] and r["uncal"]["mark"] == "calibrate" and "not calibrated" in r["uncal"]["text"]
    assert r["poor"]["weak"] and "35°" in r["poor"]["text"]
    assert r["old"]["mark"] == "old var" and "valid 2025-2030" in r["old"]["text"] and not r["old"]["weak"]
    assert r["both"]["weak"] and r["both"]["mark"] == "calibrate" and "Needle magnetic" in r["both"]["text"]
    assert 2026.49 < r["year"] < 2026.51
