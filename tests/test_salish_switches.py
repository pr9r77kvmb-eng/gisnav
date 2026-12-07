"""Owner, 2026-12-07 (Salish pack 0.1.8 live): "Salish sea has no imagery viewable and inferred features are not toggle
able". The slope shading (layer slope), the purple overscale hatch (marine-overscale) and the grey no-chart hatch
(coast-nochart-hatch) go under the "Inferred features" switch: new packs carry the marks (gisnav.style.SWITCHED_LAYERS),
the viewer marks packs built before (app.js SWITCHED_LAYERS); the two lists are equal. A pack whose only imagery is the
lake mosaic labels the switch "Imagery (lakes only)"."""
import json
import re
from pathlib import Path

import pytest

from gisnav import paths, serve
from gisnav import style as G

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "gisnav" / "viewer" / "app.js"


def _viewer_switched():
    m = re.search(r"^const SWITCHED_LAYERS = (\{.*\});$", APP.read_text(encoding="utf-8"), re.M)
    assert m, "app.js: const SWITCHED_LAYERS = {...}; on one line"
    return json.loads(m.group(1))


def test_switched_layers_equal_in_style_and_viewer():
    assert _viewer_switched() == G.SWITCHED_LAYERS
    assert set(G.SWITCHED_LAYERS) == {"slope", "marine-overscale", "coast-nochart-hatch"}


def test_fragments_mark_switched_layers_and_compose_ships_them_hidden():
    frags = G.load_fragments()
    by = {l["id"]: l for f in frags for l in f["layers"]}
    for lid, note in G.SWITCHED_LAYERS.items():
        md = by[lid]["metadata"]
        assert md[G.INFERRED] is True and md[G.INFERRED_NOTE] == note, lid
    # the plain fills under the hatches and every published depth layer stay unmarked
    for lid in ("coast-nochart", "coast-water", "marine-depare", "marine-depcnt", "marine-soundg", "hillshade"):
        assert not by[lid].get("metadata", {}).get(G.INFERRED), lid
    avail = {s: {} for f in frags for s in f["sources"]}
    avail["coast"] = {"vector_layers": ["land", "water", "nochart"]}
    st = G.compose("t", "day", avail)
    lay = {l["id"]: l for l in st["layers"]}
    for lid in G.SWITCHED_LAYERS:
        assert lay[lid]["layout"]["visibility"] == "none" and lay[lid]["metadata"][G.INFERRED_NOTE], lid
    assert lay["coast-nochart"].get("layout", {}).get("visibility") != "none"


# ------------------------------------------------------------------ viewer

pw = pytest.importorskip("playwright.sync_api")
from test_viewer import CHROMIUM_ARGS, FIXTURE, Server, wait_ready, watch_console  # noqa: E402

VIS = "(id) => window.gisnav.map.getLayoutProperty(id, 'visibility') || 'visible'"


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch(args=CHROMIUM_ARGS)
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"chromium not installed for playwright: {e}")
        yield b
        b.close()


def _old_pack_style(route):
    """The fixture style as a pack built before the rule: a fill with the id marine-overscale and no inferred mark, and
    the Imagery group made of one layer imagery-lakes (a background layer stands in for the raster)."""
    st = route.fetch().json()
    i = next(k for k, l in enumerate(st["layers"]) if l["id"] == "fx-areas")
    ov = json.loads(json.dumps(st["layers"][i]))
    ov["id"] = "marine-overscale"
    ov["metadata"] = {"gisnav:order": 1100, "gisnav:group": "Overscale", "gisnav:display": "base"}
    st["layers"].append(ov)
    st["layers"].insert(1, {"id": "imagery-lakes", "type": "background", "paint": {"background-color": "#336699"},
                            "layout": {"visibility": "none"},
                            "metadata": {"gisnav:order": 200, "gisnav:group": "Imagery", "gisnav:display": "full"}})
    route.fulfill(body=json.dumps(st), content_type="application/json")


def test_viewer_puts_an_older_packs_overscale_hatch_under_the_switch(tmp_path, browser):
    import shutil
    shutil.copytree(FIXTURE, tmp_path, dirs_exist_ok=True)
    with Server(serve.create_app(packs_dir=tmp_path)) as srv:
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        ctx.route("**/packs/fixture-tiny/styles/*.json", _old_pack_style)
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        assert page.locator("#inferred-row").count() == 1
        assert page.evaluate("!document.getElementById('inferred-row').hidden")
        assert page.evaluate(VIS, "marine-overscale") == "none"                  # off by default, like 0049
        assert page.evaluate(VIS, "fx-areas") == "visible"
        label = page.evaluate("document.getElementById('imagery-row').textContent.trim()")
        assert label == "Imagery (lakes only)", label
        page.evaluate("document.getElementById('inferred').click()")
        page.wait_for_function("window.gisnav.map.getLayoutProperty('marine-overscale', 'visibility') === 'visible'",
                               timeout=10000)
        note = page.evaluate("document.getElementById('inferred-note').textContent")
        assert note == G.SWITCHED_LAYERS["marine-overscale"] + ".", note     # no inferred-depth sentence: none here
        page.evaluate("document.getElementById('inferred').click()")
        page.wait_for_function("window.gisnav.map.getLayoutProperty('marine-overscale', 'visibility') === 'none'",
                               timeout=10000)
        assert not errors, errors
        ctx.close()


SALISH = paths.PACKS / "salish-cascades"


@pytest.mark.slow
@pytest.mark.skipif(not (SALISH / "manifest.json").exists(), reason="no local salish-cascades pack")
def test_salish_pack_switches_at_the_san_juans(browser):
    """The built Salish pack (any version) at the San Juan Islands: slope, overscale and no-chart hatches hidden until
    the switch is on; the Imagery switch reads lakes only while the pack has only imagery-lakes."""
    man = json.loads((SALISH / "manifest.json").read_text(encoding="utf-8"))
    imagery = [l["id"] for l in man["layers"] if l["id"].startswith("imagery")]
    with Server(serve.create_app(packs_dir=paths.PACKS)) as srv:
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?pack=salish-cascades&sw=0#map=8.6/48.45/-122.85")
        wait_ready(page, timeout=180000)
        ids = list(G.SWITCHED_LAYERS)
        assert page.evaluate("!document.getElementById('inferred-row').hidden")
        assert all(page.evaluate(VIS, i) == "none" for i in ids)
        page.evaluate("document.getElementById('inferred').click()")
        page.wait_for_function("window.gisnav.map.getLayoutProperty('slope', 'visibility') === 'visible'", timeout=20000)
        assert all(page.evaluate(VIS, i) == "visible" for i in ids)
        label = page.evaluate("document.getElementById('imagery-row').textContent.trim()")
        assert label == ("Imagery (lakes only)" if imagery == ["imagery-lakes"] else "Imagery"), (label, imagery)
        page.evaluate("document.getElementById('inferred').click()")      # leave the remembered switch off
        assert not [e for e in errors if "404" not in e], errors
        ctx.close()
