"""Map credits folded behind the "i" button at phone size (owner, 2026-12-27; docs/research/2026-12-27-credits-folded.md):
folded at the start, after a pack change and after a layer switch; one tap opens them with every source line, the next
closes them; OSM and UK MOD stand in one short line for five seconds, then fade. No network."""
import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_viewer import CHROMIUM_ARGS, FIXTURE, Server, wait_ready, watch_console  # noqa: E402

from gisnav import serve  # noqa: E402

pw_api = pytest.importorskip("playwright.sync_api")

TCARTA = ("TCarta satellite-derived bathymetry was used for the verification and enhancement of our own depth models. "
          "© TCarta, all rights reserved.")
SEA = ["Chart data: NOAA Office of Coast Survey ENC, doi:10.25923/jyyk-j845 (copies are not official NOAA ENC)",
       "(c) OpenStreetMap contributors (ODbL)",
       "Unverified rocks: MGCP Foundation Feature Data, Public Release, (c) UK MOD Crown copyright 2015",
       "Coral heads: found in Copernicus Sentinel-2 pictures (contains modified Copernicus Sentinel data)",
       "Satellite depths: estimated from Copernicus Sentinel-2. " + TCARTA]
LAND = ["(c) OpenStreetMap contributors (ODbL); USFS, NPS, BLM, USGS PAD-US, Recreation.gov (public domain)", "USGS 3DEP"]
SWITCHED = "Contains modified Copernicus Sentinel data 2024-2026"      # a layer that is off at the start
OSM, MOD = "© OpenStreetMap (ODbL)", "© UK MOD Crown copyright 2015"
ATTRIB = ".maplibregl-ctrl-attrib"
INNER, BUTTON = ATTRIB + "-inner", ATTRIB + "-button"


def make_pack(root, pack_id, credits):
    """The fixture pack under another id, one source and layer per credit, and one layer that is off."""
    d = root / pack_id
    shutil.copytree(FIXTURE / "fixture-tiny", d)
    f = d / "styles" / "day.json"
    style = json.loads(f.read_text(encoding="utf-8"))
    line = next(x for x in style["layers"] if x["id"] == "fx-lines")
    for i, text in enumerate([*credits, SWITCHED]):
        style["sources"][f"s{i}"] = {**style["sources"]["fixture"], "attribution": text}
        style["layers"].append({**copy.deepcopy(line), "id": f"credit-{i}", "source": f"s{i}"})
    style["layers"][-1]["id"] = "switched"
    style["layers"][-1].setdefault("layout", {})["visibility"] = "none"
    f.write_text(json.dumps(style), encoding="utf-8")
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8").replace("fixture-tiny", pack_id))
    entry = next(x for x in m["files"] if x["path"] == "styles/day.json")
    entry.update(size_bytes=f.stat().st_size, sha256=hashlib.sha256(f.read_bytes()).hexdigest())
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    root = tmp_path_factory.mktemp("credit-packs")
    make_pack(root, "sea", SEA)
    make_pack(root, "land", LAND)
    with Server(serve.create_app(packs_dir=root)) as srv:
        yield srv


@pytest.fixture(scope="module", params=["chromium", "webkit"])        # WebKit: the iPhone's engine
def browser(request):
    with pw_api.sync_playwright() as p:
        try:
            b = getattr(p, request.param).launch(args=CHROMIUM_ARGS if request.param == "chromium" else [])
        except pw_api.Error as e:
            pytest.skip(f"{request.param} not installed for playwright: {e}")
        yield b
        b.close()


def text_ready(page, part):
    page.wait_for_function("([s, t]) => document.querySelector(s).textContent.includes(t)", arg=[INNER, part])


def is_folded(page):
    box = page.locator(ATTRIB).bounding_box()
    return page.locator(INNER).is_hidden() and box["width"] <= 48 and box["height"] <= 48


def tap_target(page):
    b = page.locator(BUTTON).bounding_box()
    hit = page.evaluate("([x, y]) => document.elementFromPoint(x, y).className",
                        [b["x"] + b["width"] / 2, b["y"] + b["height"] / 2])
    return b["width"] >= 44 and b["height"] >= 44 and "attrib-button" in hit


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390)])
def test_credits_folded_until_tapped(server, browser, size):
    w, h = size
    ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=True, has_touch=True)
    # every moment counts, not only the settled map: note if the full credits are ever open before a tap
    ctx.add_init_script("""window.__opened = 0; new MutationObserver(() => { const e = document.querySelector(
        '.maplibregl-ctrl-attrib-inner'); if (e && e.textContent && e.getClientRects().length) window.__opened++; })
        .observe(document, { subtree: true, childList: true, attributes: true });
        // when the short line came and went
        window.__line = []; let on = false; new MutationObserver(() => {
            const has = !!document.body && document.body.classList.contains('has-credits');
            if (has !== on) { on = has; window.__line.push([has, performance.now()]); } })
        .observe(document, { subtree: true, attributes: true, attributeFilter: ['class'] });""")
    page = ctx.new_page()
    errors = watch_console(page)
    page.goto(server.url + "/?sw=0&pack=sea")
    wait_ready(page)
    text_ready(page, "TCarta")
    assert is_folded(page) and tap_target(page)
    short = page.locator("#credits")
    assert short.text_content() == f"{OSM} · {MOD}"
    # one line, inside the screen, clear of the scale bars, the rose and the button
    r = page.evaluate("""() => { const c = document.body.classList, was = c.contains('has-credits'); c.add('has-credits');
        const q = document.createRange(); q.selectNodeContents(document.querySelector('#credits'));
        const b = q.getBoundingClientRect(); const out = { left: b.left, right: b.right, top: b.top, bottom: b.bottom,
        n: q.getClientRects().length, above: Math.max(...[...document.querySelectorAll(
        '.maplibregl-ctrl-scale, .maplibregl-ctrl-attrib, #compass')].map((e) => e.getBoundingClientRect().bottom)) };
        if (!was) c.remove('has-credits'); return out; }""")
    assert r["n"] == 1 and r["left"] >= 0 and r["right"] <= w and r["bottom"] <= h and r["above"] <= r["top"] + 2, r

    # the line fades by itself, not before five seconds, and gives its strip back to the map
    page.wait_for_function("() => !document.body.classList.contains('has-credits')", timeout=20000)
    page.wait_for_timeout(800)
    assert short.is_hidden()
    seen = page.evaluate("window.__line")
    assert seen[0][0] is True and seen[1][0] is False and seen[1][1] - seen[0][1] >= 5000, seen
    low = page.evaluate("innerHeight - document.querySelector('.maplibregl-ctrl-bottom-left').getBoundingClientRect().bottom")
    assert low < 2, low

    # a layer switched on: its credit joins the list, which stays folded
    page.evaluate("window.gisnav.map.setLayoutProperty('switched', 'visibility', 'visible')")
    text_ready(page, SWITCHED)
    page.wait_for_timeout(300)
    assert is_folded(page)
    assert page.evaluate("window.__opened") == 0 and short.is_hidden()

    page.tap(BUTTON)
    assert page.locator(INNER).is_visible()
    text = page.locator(INNER).inner_text()
    for line in [*SEA, SWITCHED]:
        assert line in text, line
    box = page.locator(ATTRIB).bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= h and tap_target(page), box
    page.tap(BUTTON)
    assert is_folded(page)

    # a pack change folds them, also when they were open, and shows the new pack's sources only
    page.tap(BUTTON)
    page.evaluate("window.gisnav.loadPack('server', 'land', true)")
    text_ready(page, "3DEP")
    wait_ready(page)
    assert is_folded(page) and short.text_content() == OSM
    assert page.evaluate("window.__line.filter(([on]) => on).length") == 2      # shown again for the new pack
    page.wait_for_function("() => !document.body.classList.contains('has-credits')", timeout=20000)
    page.tap(BUTTON)
    text = page.locator(INNER).inner_text()
    assert all(line in text for line in LAND) and "TCarta" not in text
    assert not errors, errors
    ctx.close()


def test_shown_credits_match_the_pack_wording():
    """The rules of app.js SHOWN_CREDITS still find the wording the pack builder writes."""
    src = Path(__file__).resolve().parents[1] / "src" / "gisnav"
    js = (src / "viewer" / "app.js").read_text(encoding="utf-8")
    assert OSM in js and MOD in js
    marine = (src / "style" / "fragments" / "marine.json").read_text(encoding="utf-8")
    assert "OpenStreetMap" in marine and "UK MOD Crown copyright 2015" in marine
