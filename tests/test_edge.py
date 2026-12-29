"""Soft outer edge of the Bahamas pictures (task #1292): gisnav.imagery.edge makes the cover, viewer/edge.js lays it over
the pictures of any pack that has them. A shoal, reef, rock or listed hazard is never covered; with Imagery off the map is
the pack's own; a phone that cannot read the file shows the pictures as before."""
import hashlib
import io
import json
import re
import shutil
from pathlib import Path

import numpy as np
import pytest

from gisnav import paths, serve
from gisnav.imagery import edge
from test_viewer import (FIXTURE, VIEWER, Server, browser, pw, store_pack_from_server, wait_ready,  # noqa: F401
                         watch_console)

HEX = "#%02x%02x%02x" % edge.COLOR
PATCH = (25.0852, -77.5351)     # a black disc of the owner's screenshot, west of New Providence
BANK = (24.95, -77.45)        # the bank south of it


def scene():
    """Bank (left), 12 cells of dark margin, sea without a picture. Returns cells and sea; the cut is at column 72."""
    h, w = 120, 160
    cells = np.zeros((5, h, w), np.uint8)
    cells[0, :, :72] = 255
    cells[1:3, :, :60] = 80                              # seabed: green well above red
    cells[1:3, :, 60:72] = 6                             # dark water
    return cells, np.ones((h, w), bool)


def test_rim_is_covered_and_bank_is_clear():
    cells, sea = scene()
    f = edge.fade(cells, sea)
    assert f.shape == sea.shape and 0 <= f.min() and f.max() <= 1
    assert (f[20:100, 69:72] > 0.97).all()               # nothing left of the cut itself
    assert (f[20:100, :56] < 0.03).all()                 # the bank as it was
    row = f[60, 50:72]
    assert (np.diff(row) >= -1e-6).all() and np.diff(row).max() < 0.35      # one slope, no step


def test_a_deep_ridge_that_is_only_blue_stays():
    cells, sea = scene()
    cells[4, 40:80, 60:66] = edge.BLUE + 20              # joined to the bank, 6 cells from the cut
    assert edge.fade(cells, sea)[60, 65] > 0.5           # blue without any green: a rest of haze
    cells[2, 60, 62] = edge.GREEN
    f = edge.fade(cells, sea)
    assert f[45:75, 60:64].max() < 0.05 and f[60, 71] > 0.8 and f[20, 71] > 0.97


def test_a_hole_in_a_bright_picture_gets_no_wide_rim():
    cells, sea = scene()
    cells[0, 40:60, 20:40] = 0                           # no picture there: the outline has a hole
    cells[1:3, 40:60, 20:40] = 0
    f = edge.fade(cells, sea)
    assert f[50, 22] > 0.97 and 0.5 < f[50, 19] < 1      # the sea colour in it, softly joined
    assert f[50, :17].max() < 0.05 and f[50, 43:56].max() < 0.05           # bank again from the third cell


@pytest.mark.parametrize("what", ["reef", "whitewater", "listed"])
def test_a_shoal_in_a_dark_patch_stays(what):
    cells, sea = scene()
    cells[0, 30:60, 100:130] = 255                       # a lone dark patch in the open sea
    cells[1:3, 30:60, 100:130] = 6
    listed = np.zeros_like(sea)
    assert edge.fade(cells, sea, listed)[45, 115] > 0.97                   # nothing in it: gone
    spot = np.s_[44:47, 114:117]
    if what == "reef":
        cells[(2, *spot)] = edge.SEEN
    elif what == "whitewater":
        cells[(3, *spot)] = edge.WHITE
    else:
        listed[spot] = True
    f = edge.fade(cells, sea, listed)
    assert (f[spot] < 0.05).all(), f[spot]
    assert f[45, 101] > 0.9 and f[32, 115] > 0.9         # and still no black disc round it


def test_dark_ground_inside_the_bank_and_the_shore_stay():
    cells, sea = scene()
    cells[1:3, 50:60, 20:30] = 3                         # dark grass, a hole: not joined to the outer edge
    sea[:, :5] = False
    cells[:, :, :5] = 0                                  # land
    f = edge.fade(cells, sea)
    assert f[45:65, :35].max() < 0.03


def test_strips_and_workers_give_the_same():
    cells, sea = scene()
    assert np.allclose(edge.fade(cells, sea), edge.fade(cells, sea, strip=50), atol=1e-6)


def test_tile_borders_meet():
    a = np.tile(np.linspace(0, 1, 512, dtype=np.float32), (512, 1))
    j = edge.join(a)
    assert (j[:, 255] == j[:, 256]).all() and np.abs(j - a).max() < 0.002


def _read(z, lat, lon):
    import math
    from PIL import Image
    from pmtiles.reader import MemorySource, Reader
    r = Reader(MemorySource(edge.OUT.read_bytes()))
    n = 2 ** z
    x, y = (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    t = r.get(z, int(x), int(y))
    if t is None:
        return None, r
    return np.asarray(Image.open(io.BytesIO(t)).convert("RGBA"))[int(y % 1 * 256), int(x % 1 * 256)], r


def test_the_file_in_the_app():
    """Small, one colour, the colour of edge.js, solid on the owner's black disc and clear on the bank at every zoom."""
    js = (VIEWER / "edge.js").read_text(encoding="utf-8")
    assert re.search(r"EDGE_COLOR = '(#[0-9a-f]{6})'", js).group(1) == HEX
    assert f'"color":"{HEX}"' in (VIEWER / "glossary.json").read_text(encoding="utf-8")        # on the Symbols page
    assert edge.OUT.stat().st_size < 1_500_000
    for z in range(edge.ZMIN, edge.Z + 1):
        px, r = _read(z, *PATCH)
        assert tuple(px[:3]) == edge.COLOR and px[3] > 245, (z, px)
        px, _ = _read(z, *BANK)
        assert px is None or px[3] == 0, (z, px)
    assert (r.header()["min_zoom"], r.header()["max_zoom"]) == (edge.ZMIN, edge.Z)


# ---------------------------------------------------------------- viewer

DEPARE = ["step", ["coalesce", ["get", "drval1_ft"], 0], "#5d8fc9", 3, "#87aedb", 30, "#f4f8fc"]
WATER = ["match", ["get", "class"], "shallow", "#b2cde9", "#f4f8fc"]


@pytest.fixture(scope="module")
def bahamas(tmp_path_factory):
    """The fixture pack under the id `bahamas`, with a nearly black picture over the owner's patch and two water fills,
    its manifest and style shaped as an older pack's (nothing in it names the edge)."""
    root = tmp_path_factory.mktemp("edge-packs")
    d = root / "bahamas"
    shutil.copytree(FIXTURE / "fixture-tiny", d)
    n = 2 ** edge.Z
    import math
    x = int((PATCH[1] + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(PATCH[0]))) / math.pi) / 2 * n)
    edge.write(np.ones((768, 768), np.float32), x - 1, y - 1, d / "tiles" / "imagery-s2.pmtiles", (4, 8, 19))
    st = json.loads((d / "styles" / "day.json").read_text(encoding="utf-8"))
    src = next(l for l in st["layers"] if l["id"] == "fx-areas")
    st["sources"]["imagery-s2"] = {"type": "raster", "url": "pmtiles://{PACK}/tiles/imagery-s2.pmtiles", "tileSize": 256}
    md = {"gisnav:group": "base", "gisnav:order": 100, "gisnav:display": "base"}
    at = {"source": src["source"], "source-layer": src["source-layer"], "type": "fill"}
    st["layers"] += [{"id": "coast-water", **at, "metadata": md, "paint": {"fill-color": WATER}},
                     {"id": "marine-depare", **at, "metadata": md, "paint": {"fill-color": DEPARE}},
                     {"id": "imagery-s2", "type": "raster", "source": "imagery-s2",
                      "metadata": {**md, "gisnav:group": "Imagery", "gisnav:order": 200},
                      "layout": {"visibility": "none"}, "paint": {"raster-fade-duration": 0}}]
    (d / "styles" / "day.json").write_text(json.dumps(st), encoding="utf-8")
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["region"]["id"] = "bahamas"
    if "pack_id" in m:
        m["pack_id"] = "bahamas"
    m["files"].append({**next(f for f in m["files"] if f["path"].endswith(".pmtiles")), "path": "tiles/imagery-s2.pmtiles"})
    for f in m["files"]:
        b = (d / f["path"]).read_bytes()
        f["sha256"], f["size_bytes"] = hashlib.sha256(b).hexdigest(), len(b)
    m["total_bytes"] = sum(f["size_bytes"] for f in m["files"])
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    return root


def middle(page):
    """The colour in the middle of the map, over the owner's patch."""
    from PIL import Image
    page.evaluate(f"window.gisnav.map.jumpTo({{ center: [{PATCH[1]}, {PATCH[0]}], zoom: 11 }})")
    page.wait_for_timeout(200)
    page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=30000)
    page.wait_for_timeout(200)
    im = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    return im.getpixel((im.width // 2, im.height // 2))


def near(a, b):
    return max(abs(i - j) for i, j in zip(a, b)) <= 3


def test_viewer_covers_the_rim_of_an_older_pack(bahamas, browser):  # noqa: F811
    with Server(serve.create_app(packs_dir=bahamas)) as srv:
        ctx = browser.new_context(viewport={"width": 393, "height": 852})
        page = ctx.new_page()
        errors = watch_console(page)
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        fill = "(id) => window.gisnav.map.getPaintProperty(id, 'fill-color')"
        assert page.evaluate(fill, "coast-water") == WATER and page.evaluate(fill, "marine-depare") == DEPARE
        assert page.evaluate("window.gisnav.map.getLayoutProperty('gisnav-imagery-edge', 'visibility')") == "none"
        page.evaluate("window.gisnav.setImagery(true)")
        assert near(middle(page), edge.COLOR)
        ids = page.evaluate("window.gisnav.map.getStyle().layers.map((l) => l.id)")
        assert ids.index("marine-depare") < ids.index("imagery-s2") < ids.index("gisnav-imagery-edge") < ids.index("fx-lines")
        assert page.evaluate(fill, "coast-water") == ["match", ["get", "class"], "deep", HEX, WATER]
        # charted water: only from 60 ft, so the new blue never meets the 12-30 ft one; a band without a figure keeps its own
        assert page.evaluate(fill, "marine-depare") == ["case", [">=", ["coalesce", ["get", "drval1_ft"], 0], 60], HEX, DEPARE]
        page.reload()                                                                # Imagery on from the start
        wait_ready(page)
        assert near(middle(page), edge.COLOR)
        page.evaluate("window.gisnav.setImagery(false)")
        assert page.evaluate(fill, "coast-water") == WATER and page.evaluate(fill, "marine-depare") == DEPARE
        assert not errors, errors
        ctx.close()


def test_viewer_without_the_file_shows_the_pictures_as_before(bahamas, browser):  # noqa: F811
    with Server(serve.create_app(packs_dir=bahamas)) as srv:
        ctx = browser.new_context(viewport={"width": 393, "height": 852})
        ctx.route("**/edge/bahamas.pmtiles", lambda r: r.abort())
        page = ctx.new_page()
        page.goto(srv.url + "/?sw=0")
        wait_ready(page)
        page.evaluate("window.gisnav.setImagery(true)")
        assert near(middle(page), (4, 8, 19))
        assert page.evaluate("window.gisnav.map.getLayer('gisnav-imagery-edge') === undefined")
        assert page.evaluate("window.gisnav.map.getPaintProperty('coast-water', 'fill-color')") == WATER
        ctx.close()


def test_edge_works_offline_from_device_storage(bahamas, browser):  # noqa: F811
    """The phone's own case: pack in device storage, app in the service worker's cache, no network."""
    ctx = browser.new_context(viewport={"width": 900, "height": 700})        # wide: the Storage button is in view
    with Server(serve.create_app(packs_dir=bahamas)) as srv:
        page = ctx.new_page()
        page.goto(srv.url + "/")
        page.wait_for_function("navigator.serviceWorker && navigator.serviceWorker.controller", timeout=30000)
        store_pack_from_server(page, srv.url)
    ctx.set_offline(True)
    page.reload()
    wait_ready(page)
    assert page.evaluate("window.gisnav.state.packWhere") == "device"
    page.evaluate("window.gisnav.setImagery(true)")
    assert near(middle(page), edge.COLOR)
    ctx.close()


def test_only_two_fill_colours_change_in_the_real_style(browser):  # noqa: F811
    """No depth, figure or route layer moves: against the released pack's own style, edge.js adds one raster and offers two
    or three fill colours, nothing else. Other packs get nothing."""
    style = paths.PACKS / "bahamas" / "styles" / "day.json"
    if not style.exists():
        pytest.skip("no Bahamas pack here")
    with Server(serve.create_app(packs_dir=FIXTURE)) as srv:
        page = browser.new_page()
        page.goto(srv.url + "/?sw=0")
        before = json.loads(style.read_text(encoding="utf-8"))
        out = page.evaluate("""async (s) => { const e = await import('./edge.js');
            const added = e.addTo(s, 'pmtiles://x'); return { added, s, fills: e.deepFills(s),
              other: await e.load('south-florida', null) }; }""", before)
        page.close()
    assert out["added"] and out["other"] is None
    extra = out["s"]["layers"].pop()
    assert extra["id"] == "gisnav-imagery-edge" and extra["type"] == "raster"
    assert out["s"]["sources"].pop("gisnav-imagery-edge")
    assert out["s"] == before
    assert set(out["fills"]) == {"coast-water", "marine-depare", "marine-drgare"}
    assert all(off == next(l for l in before["layers"] if l["id"] == k)["paint"]["fill-color"]
               for k, (off, on) in out["fills"].items())
