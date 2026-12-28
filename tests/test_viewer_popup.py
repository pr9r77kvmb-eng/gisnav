"""The tap card (owner, 2026-12-05, pg-run #111): one line per feature in words (S-57 codes decoded), ordered by what
matters at the helm and merged with a count, sources in one footer line, raw attributes behind "Details"; and closing:
while the card is open a tap outside it only closes it, the next tap opens the card of what is under it.

The module (popup.js) runs on a blank page as in test_viewer_nav.py; the closing rules run in the app on the fixture
pack as in test_viewer.py."""
import mimetypes
import shutil

import pytest

from gisnav import paths, serve

pw = pytest.importorskip("playwright.sync_api")
from test_viewer import CHROMIUM_ARGS, FIXTURE, Server, wait_ready, watch_console  # noqa: E402

VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as P from './popup.js';
import * as DI from './depthinfo.js';
window.P = P; window.DI = DI; window.ready = true;
</script></body></html>"""

# the owner's screenshot (Indian Creek, 2026-12-05), attributes as the tiles carry them
OBSTRN = {"src": "noaa-enc", "src_date": "2026-07-20", "cell": "US5MIAEC", "band": 5, "cscale": 12000,
          "lnam": "0226232B36F21CE4", "catobs": "1", "watlev": "3", "icon": "marine-obstruction-snag"}
CONTOUR = {"ele_m": 3.05, "ele_ft": 10, "index": True, "src": "usgs-3dep", "src_date": "2026-11-13"}
BUOY = {"src": "noaa-enc", "src_date": "2026-07-20", "cell": "US5MIAEC", "objnam": "Biscayne Bay Buoy 3",
        "colour": "4", "catlam": "1", "boyshp": "2", "label": '"3"'}


@pytest.fixture(scope="module")
def pwi():
    with pw.sync_playwright() as p:
        yield p


@pytest.fixture(scope="module")
def page(pwi):
    br = pwi.chromium.launch()
    pg = br.new_page()

    def handler(route):
        name = route.request.url.split("http://pop.local/", 1)[1]
        if name == "t.html":
            return route.fulfill(status=200, body=PAGE, content_type="text/html")
        f = VIEWER / name
        if f.exists():
            return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
        route.fulfill(status=404)
    pg.route("http://pop.local/**", handler)
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto("http://pop.local/t.html")
    pg.wait_for_function("window.ready === true", timeout=15000)
    yield pg
    assert errors == []
    br.close()


def _ev(page, js, arg=None):
    return page.evaluate(js, arg)


def test_codes_read_as_words(page):
    d = lambda a, v: _ev(page, "([a, v]) => window.P.decode(a, v)", [a, v])  # noqa: E731
    assert d("catobs", "1") == "snag or stump"
    assert d("watlev", "3") == "always under water" and d("watlev", "4") == "covers and uncovers"
    assert d("catwrk", "2") == "dangerous"
    assert d("colour", "3,4,3") == "red-green-red"
    assert d("restrn", "1,13") == "anchoring prohibited, no wake"
    assert d("catobs", "77") == "catobs 77"                         # an unknown code shows as it is
    assert d("catobs", None) is None and d("catobs", "") is None


def test_one_line_per_feature(page):
    desc = lambda sl, p: _ev(page, "([sl, p]) => window.P.describe(sl, p)", [sl, p])  # noqa: E731
    assert desc("obstrn", OBSTRN) == {"rank": 1, "text": "Obstruction: snag or stump, always under water"}
    assert desc("contours", CONTOUR)["text"] == "Contour 10 ft (3.05 m)"
    assert desc("boylat", BUOY) == {"rank": 2, "text": "Biscayne Bay Buoy 3: green can, port-hand"}
    assert desc("wrecks", {"catwrk": "2", "watlev": "3", "valsou_ft": 15})["text"] == \
        "Wreck: dangerous, always under water, 15 ft over it"
    assert desc("lights", {"label": "Fl G 4s 16ft 5M"})["text"] == "Light Fl G 4s 16ft 5M"
    assert desc("uwtroc", {"watlev": "4"})["text"] == "Rock: covers and uncovers"
    assert desc("zones", {"class": "manatee", "rule": "Slow speed"})["text"] == "Manatee zone: Slow speed"
    assert desc("transportation", {"class": "road", "subclass": "residential", "name": "Bay Dr"})["text"] == \
        "Road: Bay Dr (residential)"
    assert desc("channels", {"kind": "dredged", "name": "Intracoastal Waterway", "depth_ft": 9.8})["text"] == \
        "Dredged channel: Intracoastal Waterway, 9.8 ft"
    assert desc("channels", {"kind": "owner-channel", "name": "Highborne Cut",
                             "caution": "outer end bridged, inferred; coral heads, go by eye"})["text"] == \
        "Channel: Highborne Cut, outer end bridged, inferred; coral heads, go by eye"
    assert desc("drgare", {"objnam": "ICW", "drval1_ft": 10, "drval1_m": 3})["text"] == "Dredged area: ICW, 10 ft (3 m)"
    assert desc("m_covr", {"catcov": "1"}) is None                  # nothing for a skipper: raw only, under the footer
    # no internal field names in any line
    for sl, p in (("obstrn", OBSTRN), ("contours", CONTOUR), ("boylat", BUOY)):
        t = desc(sl, p)["text"]
        assert not any(k in t for k in ("lnam", "cell", "band", "cscale", "icon", "index", "src")), t


def test_order_merge_and_footer(page):
    feats = [{"sourceLayer": "contours", "layerId": "contour-label", "properties": CONTOUR},
             {"sourceLayer": "m_covr", "layerId": "marine-overscale", "properties": {"src": "noaa-enc", "catcov": "1"}},
             {"sourceLayer": "obstrn", "layerId": "marine-obstrn", "properties": OBSTRN},
             {"sourceLayer": "boylat", "layerId": "marine-boylat", "properties": BUOY},
             {"sourceLayer": "obstrn", "layerId": "marine-obstrn", "properties": {**OBSTRN, "lnam": "02261E8EC5161CE4"}},
             {"sourceLayer": "depare", "layerId": "marine-depare",
              "properties": {"src": "noaa-enc", "drval1_ft": 0, "drval2_ft": 6}}]
    r = _ev(page, "(f) => window.P.compact(f, {depthShown: true})", feats)
    assert [(i["text"], i["count"]) for i in r["items"]] == [
        ("Obstruction: snag or stump, always under water", 2),       # hazards first, the two merged
        ("Biscayne Bay Buoy 3: green can, port-hand", 1),             # then aids to navigation
        ("Contour 10 ft (3.05 m)", 1)]                                # land last
    assert [q["sourceLayer"] for q in r["quiet"]] == ["m_covr", "depare"]   # the depth line says it
    no_head = _ev(page, "(f) => window.P.compact(f).items.map((i) => i.text)", feats)
    assert "Chart depth area: 0 to 6 ft" in no_head                   # no depth raster: the chart's band gets a line
    assert _ev(page, "(f) => window.P.sources(f.map((x) => x.properties))", feats) == \
        "USGS 3DEP 2026-11-13 · NOAA ENC US5MIAEC 2026-07-20"
    html = _ev(page, """(f) => window.P.html(window.DI.html(window.DI.describe(1, 3, window.DI.bandOf(
        {drval1_m: 0, drval2_m: 1.8})), String), f, String)""", feats)
    assert html.count("<details>") == 3 and "<details open" not in html     # raw attributes kept, collapsed
    assert "0226232B36F21CE4" in html and "02261E8EC5161CE4" in html       # nothing lost
    assert html.index("Depth here") < html.index("Obstruction") < html.index("Buoy 3") < html.index("Contour")
    assert "0 ft or more (chart band 0-6 ft)" in html and "medium confidence" in html
    assert html.count('class="srcs"') == 1


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    root = tmp_path_factory.mktemp("packs")
    shutil.copytree(FIXTURE, root, dirs_exist_ok=True)
    return root


def test_tap_outside_only_closes(packs, pwi):
    """Owner, 2026-12-05: a tap outside the open card (empty map or another feature) only closes it; the next tap
    opens the card of what is under it. The cross (44 px or more) and Escape close it; a drag leaves it open."""
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        br = pwi.chromium.launch(args=CHROMIUM_ARGS)
        ctx = br.new_context(viewport={"width": 390, "height": 844})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.evaluate("window.gisnav.map.jumpTo({center: [-80.25, 25.555], zoom: 12})")
        wait_ready(page)
        card = page.locator("#inspect")

        def tap(lon, lat):
            xy = page.evaluate(f"(() => {{ const p = window.gisnav.map.project([{lon}, {lat}]); return [p.x, p.y]; }})()")
            page.mouse.click(xy[0], xy[1])
            page.wait_for_timeout(400)

        tap(-80.27, 25.53)
        card.wait_for(state="visible", timeout=5000)
        assert "Rock A" in card.inner_text()
        assert card.bounding_box()["height"] <= 0.4 * 844 + 2           # at most 40 % of the screen
        close = page.locator("#inspect-close").bounding_box()
        assert close["width"] >= 44 and close["height"] >= 44
        tap(-80.23, 25.57)                                                 # another feature: closes, opens nothing
        assert card.is_hidden()
        tap(-80.23, 25.57)                                                 # the next tap opens it
        card.wait_for(state="visible", timeout=5000)
        assert "Marker 2" in card.inner_text() and "Rock A" not in card.inner_text()
        tap(-80.22, 25.52)                                                 # elsewhere on the map: closes
        assert card.is_hidden()
        tap(-80.27, 25.53)
        card.wait_for(state="visible", timeout=5000)
        # a drag on the map is not a tap: the card stays open
        page.mouse.move(200, 200)
        page.mouse.down()
        page.mouse.move(260, 240, steps=8)
        page.mouse.up()
        page.wait_for_timeout(300)
        assert card.is_visible()
        page.click("#inspect-body")                                       # a tap inside the card keeps it
        assert card.is_visible()
        page.keyboard.press("Escape")
        assert card.is_hidden()
        tap(-80.27, 25.53)
        card.wait_for(state="visible", timeout=5000)
        page.click("#inspect-close")
        assert card.is_hidden()
        tap(-80.27, 25.53)
        card.wait_for(state="visible", timeout=5000)
        page.click("#panel-toggle")                                        # a button outside the card closes it too
        assert card.is_hidden()
        assert not errors, errors
        ctx.close()
        br.close()


PHONES = [(360, 640), (390, 844), (414, 896), (640, 360), (844, 390), (896, 414)]
RECTS = """() => { const r = (el) => { const b = el.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
  return { card: r(document.getElementById('inspect')), compass: r(document.getElementById('compass')),
           scales: [...document.querySelectorAll('.maplibregl-ctrl-scale')].map(r) }; }"""


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def test_tap_card_leaves_compass_and_scale_bars_visible(packs, pwi):
    """Review #147 Q2 (owner, 2026-12-06: "Move/shrink it"): on a phone, portrait and landscape, the open tap card
    covers neither the compass rose nor the scale bars, also when the card is tall or the rose enlarged; the desktop
    card stays at the lower right, 30 px up."""
    app = serve.create_app(packs_dir=packs)
    with Server(app) as srv:
        br = pwi.chromium.launch(args=CHROMIUM_ARGS)
        for w, h in PHONES + [(1280, 800)]:
            ctx = br.new_context(viewport={"width": w, "height": h})
            page = ctx.new_page()
            errors = watch_console(page)
            page.goto(srv.url + "/?sw=0")
            wait_ready(page)
            page.evaluate("window.gisnav.map.jumpTo({center: [-80.25, 25.555], zoom: 12})")
            wait_ready(page)
            xy = page.evaluate("(() => { const p = window.gisnav.map.project([-80.27, 25.53]); return [p.x, p.y]; })()")
            page.mouse.click(*xy)
            card = page.locator("#inspect")
            card.wait_for(state="visible", timeout=5000)
            g = page.evaluate(RECTS)
            assert len(g["scales"]) == 2
            if w == 1280:                                                    # desktop: unchanged
                assert g["card"][3] == pytest.approx(h - 30, abs=1) and g["card"][2] == pytest.approx(w - 10, abs=1)
                ctx.close()
                continue
            assert not _overlap(g["card"], g["compass"]), (w, h, g)
            assert not any(_overlap(g["card"], s) for s in g["scales"]), (w, h, g)
            # the rose enlarged before the tap (a tap on it closes the card) lifts the card with it; a tall card
            # grows upwards and scrolls inside
            page.keyboard.press("Escape")
            page.evaluate("document.getElementById('compass').classList.add('big')")
            page.wait_for_timeout(400)
            xy = page.evaluate("(() => { const p = window.gisnav.map.project([-80.27, 25.53]); return [p.x, p.y]; })()")
            page.mouse.click(*xy)                                            # the first card panned the map
            card.wait_for(state="visible", timeout=5000)
            page.evaluate("document.querySelector('#inspect-body > .inspect').insertAdjacentHTML('beforeend', "
                          "'<p>line</p>'.repeat(60))")
            g = page.evaluate(RECTS)
            assert g["card"][1] >= 0 and g["card"][3] - g["card"][1] <= 0.4 * h + 2, (w, h, g)
            assert not _overlap(g["card"], g["compass"]), ("big rose", w, h, g)
            assert not any(_overlap(g["card"], s) for s in g["scales"]), (w, h, g)
            assert not errors, errors
            ctx.close()
        br.close()
