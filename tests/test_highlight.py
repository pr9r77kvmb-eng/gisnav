"""The whole of a trail, road or track drawn when it is picked (owner, 2026-12-25; decision 0062): highlight.js, the line
rows of search.js and the keys of linenames.js, alone and in the app on a small land pack; the packs already out where
this machine has them."""
import json
import math
import mimetypes
import re
import shutil
import subprocess
import time

import pytest

from gisnav import linenames, paths, search, serve

pw_api = pytest.importorskip("playwright.sync_api")
from test_line_index import BBOX, KEYS, LAT, LON, ROADS, at, write_land  # noqa: E402
from test_viewer import (CHROMIUM_ARGS, FIXTURE, Server, offline_noise, store_pack_from_server, wait_ready,  # noqa: E402
                         watch_console)

VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
PACK = "fixture-tiny"
GAP_KEYS = ["i 75", "us 89", "tch 1", "st 9", "bc 14", "fs 82", "tr 7094", "= main street", "= bear creek",
            "= heritage", "= florida keys overseas heritage", "= carson emigrant national recreational"]
PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as L from './linenames.js'; import * as H from './highlight.js'; import * as S from './search.js';
Object.assign(window, { L, H, S, ready: true });
</script></body></html>"""


@pytest.fixture(scope="module")
def pw():
    with pw_api.sync_playwright() as p:
        yield p


@pytest.fixture(scope="module")
def browser(pw):
    b = pw.chromium.launch(args=CHROMIUM_ARGS)
    yield b
    b.close()


@pytest.fixture(scope="module")
def page(browser):
    pg = browser.new_page()

    def handler(route):
        name = route.request.url.split("http://hl.local/", 1)[1]
        if name == "t.html":
            return route.fulfill(status=200, body=PAGE, content_type="text/html")
        f = VIEWER / name
        if f.exists():
            return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
        route.fulfill(status=404)
    pg.route("http://hl.local/**", handler)
    pg.goto("http://hl.local/t.html")
    pg.wait_for_function("window.ready === true", timeout=15000)
    yield pg
    pg.close()


# ------------------------------------------------------------------------------------------------ the rules alone

def test_keys_equal_the_index_builders(page):
    got = page.evaluate("""(c) => c.map(([layer, cls, subclass, name, ref]) => L.lineKeys(layer, {class: cls, subclass,
        ...(name ? {name} : {}), ...(ref ? {ref} : {})}))""", KEYS["pieces"])
    for case, keys in zip(KEYS["pieces"], got):
        assert keys == case[5], case
    got = page.evaluate("(c) => c.map(([n]) => L.refKey(n))", KEYS["numbers"])
    for (text, key), k in zip(KEYS["numbers"], got):
        assert k == key, text


def test_clip_drops_the_tile_buffer(page):
    clip = lambda *l: page.evaluate("(l) => H.clipLine(l)", list(l))  # noqa: E731
    assert clip(10, 10, 20, 20) == [[10, 10, 20, 20]]
    assert clip(-80, 100, 100, 100, 5000, 100) == [[0, 100, 100, 100, 4096, 100]]
    assert clip(-80, 100, -10, 200) == []
    assert clip(100, 100, 5000, 100, 5000, 200, 100, 200) == [[100, 100, 4096, 100], [4096, 200, 100, 200]]  # out and back in


def test_join_across_tiles_gaps_and_forks(page):
    join = lambda ls: page.evaluate("(l) => H.joinLines(l)", ls)  # noqa: E731
    a, b, c = [0, 0, 4096, 100], [4096, 101, 5000, 100], [7000, 100, 8000, 100]
    out = join([b, a, c])
    assert sorted(map(len, out)) == [4, 8]                             # the crossing is joined, the gap is not
    long = max(out, key=len)
    assert {tuple(long[:2]), tuple(long[-2:])} == {(0, 0), (5000, 100)}
    assert len(join([[0, 0, 100, 0], [100, 0, 200, 50], [100, 0, 200, -50]])) == 3    # a fork: nothing guessed
    assert len(join([[0, 0, 100, 0], [200, 0, 100, 0]])) == 1            # drawn towards each other
    loop = join([[0, 0, 100, 0, 100, 100], [100, 100, 0, 100, 0, 0]])
    assert len(loop) == 1 and len(loop[0]) == 12


def test_length_counts_a_divided_road_once_and_a_zigzag_trail_in_full(page):
    """Two carriageways 30 m apart are one road; the legs of a zigzag trail 40 m apart all count."""
    k = 40075016.686 * math.cos(math.radians(LAT)) / (8192 * 4096)
    x0 = (LON + 180) / 360 * 8192 * 4096
    y0 = (1 - math.asinh(math.tan(math.radians(LAT))) / math.pi) / 2 * 8192 * 4096
    u = lambda *m: [v for x, y in m for v in (x0 + x / k, y0 - y / k)]  # noqa: E731
    length = lambda layer, cls, *ls: page.evaluate(  # noqa: E731
        "([layer, cls, lines]) => H.lengthM([{layer, cls, lines}])", [layer, cls, list(ls)])
    one = length("transportation", "trunk", u((0, 0), (5000, 0)))
    two = length("transportation", "trunk", u((0, 0), (5000, 0)), u((5000, 30), (0, 30)))
    assert one == pytest.approx(5000, rel=0.002) and two == pytest.approx(5000, rel=0.01)
    half = length("transportation", "motorway", u((0, 0), (5000, 0)), u((2500, 60), (5000, 60)))
    assert half == pytest.approx(5000, rel=0.02)
    assert length("trails", "trail", u((0, 0), (500, 0), (0, 40), (500, 80))) == pytest.approx(1503, rel=0.01)
    assert length("trails", "trail", u((0, 0), (3000, 0)), u((1000, 15), (3000, 15))) == pytest.approx(3000, rel=0.02)  # two agencies' copies
    assert length("trails", "trail", u((0, 0), (500, 0), (0, 15), (500, 30))) == pytest.approx(1501, rel=0.01)          # one tight zigzag


def test_same_name_near_by_is_another_road(page):
    """Two roads of one name that share a tile: the picked one is the group at its label point; a tile only its own row
    lists brings in a part beyond a longer gap."""
    k = 40075016.686 * math.cos(math.radians(LAT)) / (8192 * 4096)
    y = (1 - math.asinh(math.tan(math.radians(LAT))) / math.pi) / 2 * 8192 * 4096
    p = lambda x, tile, layer="transportation": {"layer": layer, "cls": "minor", "tile": tile, "lines": [[x / k, y, (x + 300) / k, y]]}  # noqa: E731
    pieces = [p(0, 1), p(1500, 1), p(4500, 1), p(9000, 2)]
    pick = lambda key, own: page.evaluate("""([pieces, key, y, own]) => H.sameLine(pieces, key, {x: 0, y}, own && new Set(own))
        .map((q) => pieces.indexOf(pieces.find((r) => r.lines[0][0] === q.lines[0][0])))""", [pieces, key, y, own])  # noqa: E731
    assert pick("= main street", None) == [0, 1]
    assert pick("= main street", [2]) == [0, 1, 3]
    assert pick("us 89", None) == [0, 1, 2, 3]
    assert pick("fs 12", None) == [0, 1, 2, 3]                            # numbers: 5 km
    gaps = page.evaluate("ks => ks.map((k) => [L.gapM(k, true, true), L.gapM(k, true, false)])",
                         GAP_KEYS)
    assert gaps == [[linenames.gap_m(k, True, True), linenames.gap_m(k, True, False)] for k in GAP_KEYS]


def test_query_finds_numbers_however_written(page):
    idx = {"version": 1, "kinds": [["place", "Place"], ["highway", "Highway"], ["road", "Road"], ["track", "Track"], ["trail", "Trail"]],
           "tiles": [2270, 3493], "towns": ["Moose"], "names": [
               ["US 89", 1, 0, 0, [0], 0], ["US 89A", 1, 0, 0, [0], 0], ["89th Street", 2, 0, 0, [0], 0], ["FR 082", 3, 0, 0, [0], 0],
               ["SR A1A", 1, 0, 0, [0], 0], ["Southwest 7th Street", 2, 0, 0, [0], 0], ["Southwest 70th Street", 2, 0, 0, [0], 0],
               ["Pacific Crest Trail", 4, 0, 0, [0], 0], ["I 75", 1, 0, 0, [0], -1],
               ["Highline", 4, 0, 0, [0], 0], ["Highline Trail Lakes", 0, 0, 0, [0], 0]]}
    old = {"version": 1, "kinds": [["trail", "Trail"], ["place", "Place"]], "names": [["Old Trail", 0, 0, 0, 0, 0, 1, 1], ["Jackson", 1, 0, 0]]}
    top = page.evaluate("""([idx, old, qs]) => { const ix = S.makeIndex(old, idx);
        return qs.map((q) => (S.query(ix, q, null)[0] || {e: {}}).e.name || null); }""",
                        [idx, old, ["US 89", "us-89", "US89", "Highway 89", "89", "FS 82", "forest road 082", "A1A", "SW 7th St", "pct",
                                    "Interstate 75", "i75", "jackson", "old trail", "southwst 7th", "highline trail", "Pacific Crest"]])
    assert top == ["US 89", "US 89", "US 89", "US 89", "US 89", "FR 082", "FR 082", "SR A1A", "Southwest 7th Street",
                   "Pacific Crest Trail", "I 75", "I 75", "Jackson", None, "Southwest 7th Street", "Highline", "Pacific Crest Trail"]
    d = page.evaluate("([idx]) => { const ix = S.makeIndex(null, idx); return S.query(ix, '89th street', null).map((h) => S.describe(h)); }", [idx])
    assert d[0] == "Road near Moose"
    park = {"version": 1, "kinds": [["protected", "Park"]], "names": [["Pacific Crest State Trail", 0, 0, 0]] * 12 + [["Crest", 0, 0, 0]]}
    names = page.evaluate("([a, b, qs]) => { const ix = S.makeIndex(a, b); return qs.map((q) => S.query(ix, q, null)[0].e.name); }",
                          [park, idx, ["pacific trail", "pacific crest"]])
    assert names[0] == "Pacific Crest Trail"                             # a line was asked for: before the parks of that name


# ------------------------------------------------------------------------------------------------ in the app

@pytest.fixture(scope="module")
def land(tmp_path_factory):
    """(packs folder, viewer folder): the fixture pack with a land archive tiled from ROADS as the land step does, and a
    copy of the viewer with that pack's lines file."""
    ogr = shutil.which("ogr2ogr")
    if not ogr or "PMTiles" not in subprocess.run([ogr, "--formats"], capture_output=True, text=True).stdout:
        pytest.skip("ogr2ogr with the PMTiles driver is not available")
    root = tmp_path_factory.mktemp("land")
    shutil.copytree(FIXTURE, root / "packs")
    pack = root / "packs" / PACK
    src = write_land(root / "work" / PACK)
    conf = root / "conf.json"
    conf.write_text(json.dumps({x: {"target_name": x, "minzoom": 10, "maxzoom": 13} for x in ("transportation", "trails")}))
    subprocess.run([ogr, "-f", "PMTiles", str(pack / "tiles" / "land.pmtiles"), str(src), "transportation", "trails", "-t_srs", "EPSG:3857",
                    "-dsco", "MINZOOM=10", "-dsco", "MAXZOOM=13", "-dsco", f"CONF={conf}", "-dsco", "NAME=land"], check=True, capture_output=True)
    style = json.loads((pack / "styles" / "day.json").read_text())
    style["sources"]["land"] = {"type": "vector", "url": "pmtiles://{PACK}/tiles/land.pmtiles"}
    for sl, color in (("transportation", "#444"), ("trails", "#141")):
        style["layers"].insert(3, {"id": f"land-{sl}", "type": "line", "source": "land", "source-layer": sl,
                                   "metadata": {"gisnav:order": 700, "gisnav:group": "roads", "gisnav:display": "base"},
                                   "paint": {"line-color": color, "line-width": 2}})
    (pack / "styles" / "day.json").write_text(json.dumps(style))
    from gisnav import manifest
    m = json.loads((pack / "manifest.json").read_text())
    m["files"] = manifest.list_files(pack)
    m["total_bytes"] = sum(f["size_bytes"] for f in m["files"])
    (pack / "manifest.json").write_text(json.dumps(m))
    shutil.copytree(VIEWER, root / "viewer", ignore=shutil.ignore_patterns("lines"))
    keep, paths.DATA = paths.DATA, root
    try:
        search.viewer_lines(PACK, pack, root / "viewer" / "lines")
    finally:
        paths.DATA = keep
    return root / "packs", root / "viewer"


@pytest.fixture()
def app(land, browser):
    """(page, server, errors) with the land pack open from the server."""
    with Server(serve.create_app(packs_dir=land[0], viewer_dir=land[1])) as srv:
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        pg = ctx.new_page()
        errors = watch_console(pg)
        pg.goto(srv.url + "/?sw=0")
        wait_ready(pg)
        yield pg, srv, errors
        assert not [e for e in errors if not offline_noise(e)], errors
        ctx.close()


def pick(pg, text, nth=0):
    pg.click("#open-search")
    pg.fill("#sr-q", "")
    pg.fill("#sr-q", text)
    pg.wait_for_timeout(250)
    pg.wait_for_selector("#sr-list button")
    rows = pg.eval_on_selector_all("#sr-list button", "els => els.map(e => e.innerText)")
    pg.locator("#sr-list button").nth(nth).click()
    return rows


def drawn(pg):
    pg.wait_for_function("window.gisnav.highlight.current() && window.gisnav.highlight.current().result", timeout=10000)
    return pg.evaluate("""() => { const h = window.gisnav.highlight.current(); return { name: h.name, ...h.result,
        layers: window.gisnav.map.getStyle().layers.map((l) => l.id), chip: document.getElementById('highlight').innerText }; }""")


def xy(c):
    """Metres east and north of the centre."""
    return ((c[0] - LON) * 111320 * 0.9022, (c[1] - LAT) * 110574)


def test_numbered_road_whole_with_its_gap_and_without_ramps(app):
    pg, _, _ = app
    rows = pick(pg, "US-1")
    assert rows[0].startswith("US 1\nHighway")
    d = drawn(pg)
    pts = [xy(c) for ln in d["lines"] for c in ln]
    assert min(p[0] for p in pts) == pytest.approx(-4500, abs=5) and max(p[0] for p in pts) == pytest.approx(1500, abs=5)
    assert all(-5 < p[1] < 45 for p in pts)                              # no ramp (300 m north), no express lanes (200 m)
    assert not [p for p in pts if -790 < p[0] < -110]                    # the unnamed 700 m stay a gap
    assert len(d["lines"]) == 3                                         # west part in one across the tiles, two carriageways
    assert d["length_m"] == pytest.approx(3700 + 1600, rel=0.02)          # the divided part counts once
    assert re.search(r"US 1\s+Highway · 3\.3 mi", d["chip"])
    b = pg.evaluate("window.gisnav.map.getBounds().toArray()")            # all of it is on the screen
    assert b[0][0] < d["bounds"][0] and b[1][0] > d["bounds"][2]
    ids = d["layers"]                                                   # over the roads, under symbols and labels
    assert ids.index("land-transportation") < ids.index("gisnav-highlight-halo") < ids.index("gisnav-highlight-line") < ids.index("fx-labels")
    assert "gisnav-highlight-over" in ids                                # zoomed out: a thin line over crowded symbols
    assert ids.index("gisnav-highlight-line") < ids.index("gisnav-track-casing")   # the owner's tracks stay on top


def test_one_name_in_two_towns_is_two_roads(app):
    pg, _, _ = app
    rows = pick(pg, "main st")
    assert sorted(r.split(" · ")[0].replace("\n", " | ") for r in rows[:2]) in (
        [f"{n} | Road near {t}" for n, t in x] for x in ([("Main St", "Southtown"), ("Main Street", "Northtown")],
                                                        [("Main Street", "Northtown"), ("Main Street", "Southtown")]))
    d = drawn(pg)
    north = "Northtown" in rows[0]
    pts = [xy(c) for ln in d["lines"] for c in ln]
    assert all((p[1] > 0) == north for p in pts)
    pick(pg, "main st", 1)
    pg.wait_for_function("(l) => { const h = window.gisnav.highlight.current(); return h && h.result && Math.abs(h.result.length_m - l) > 1; }",
                         arg=d["length_m"])
    other = [xy(c) for ln in drawn(pg)["lines"] for c in ln]
    assert all((p[1] > 0) != north for p in other)
    town = pts if north else other
    assert not [p for p in town if -2490 < p[0] < -1510] and min(p[0] for p in town) == pytest.approx(-3000, abs=5)   # its own gap


def test_road_that_goes_on_as_a_trail_is_one(app):
    pg, _, _ = app
    rows = pick(pg, "pine island loop")
    assert rows[0].startswith("Pine Island Loop\nForest or dirt track")
    d = drawn(pg)
    assert len(d["lines"]) == 1 and d["length_m"] == pytest.approx(2000 + 1500 + 1414, rel=0.01)
    rows = pick(pg, "FS 82")
    assert rows[0].startswith("FR 082")
    pg.wait_for_function("window.gisnav.highlight.current().name === 'FR 082'")
    assert drawn(pg)["length_m"] == pytest.approx(3500, rel=0.01)         # the number: the road only


def test_stays_until_cleared_and_a_new_search_replaces_it(app):
    pg, _, _ = app
    pick(pg, "shore trail")
    first = drawn(pg)
    assert first["length_m"] == pytest.approx(2402, rel=0.02)             # every leg of the zigzag
    pg.evaluate("window.gisnav.map.jumpTo({center: [-80.21, 25.58], zoom: 15})")
    pg.evaluate("window.gisnav.setImagery(true)")                        # restacks the pack's layers
    pg.wait_for_timeout(200)
    ids = drawn(pg)["layers"]
    assert ids.index("land-trails") < ids.index("gisnav-highlight-line") < ids.index("fx-labels")
    pg.evaluate("window.gisnav.loadStyle()")                             # a new style: drawn again
    pg.wait_for_function("window.gisnav.map.getLayer('gisnav-highlight-line') && window.gisnav.map.isStyleLoaded()")
    pick(pg, "pct")
    pg.wait_for_function("window.gisnav.highlight.current().name === 'Pacific Crest Trail'")
    assert drawn(pg)["length_m"] == pytest.approx(2000, rel=0.01)         # with the piece that only carries PCT
    box = pg.locator("#highlight button").bounding_box()
    assert box["width"] >= 44 and box["height"] >= 44
    pg.click("#highlight button")
    assert pg.locator("#highlight").is_hidden()
    assert not pg.evaluate("window.gisnav.map.getStyle().layers.some((l) => l.id.startsWith('gisnav-highlight'))")
    pick(pg, "shore trail")
    drawn(pg)
    pick(pg, "Pine Island Loop")
    pg.evaluate(f"window.gisnav.loadPack('server', '{PACK}', true)")       # another pack: gone
    pg.wait_for_function("document.getElementById('highlight').hidden")


def test_long_load_shows_and_cancels(app):
    pg, _, _ = app
    held = []
    pg.evaluate("window.gisnav.searchIndex()")
    pg.wait_for_timeout(300)
    pg.route("**/tiles/land.pmtiles", lambda route: held.append(route))      # the tiles never come
    pick(pg, "US 1")
    pg.wait_for_function("document.getElementById('highlight').innerText.includes('loading')")
    assert pg.locator("#highlight").get_attribute("class") == "busy"
    pg.click("#highlight button")
    assert pg.locator("#highlight").is_hidden()
    assert held
    for r in held:
        r.continue_()
    pg.unroute("**/tiles/land.pmtiles")
    pg.wait_for_timeout(500)
    assert pg.evaluate("window.gisnav.highlight.current()") is None            # the late tiles draw nothing
    pick(pg, "US 1")
    assert drawn(pg)["name"] == "US 1"


def test_from_the_tap_card(app):
    pg, _, _ = app
    pg.evaluate("([c]) => window.gisnav.map.jumpTo({center: c, zoom: 14})", [list(at(800, 15))])
    wait_ready(pg)
    pg.mouse.click(195, 422)
    pg.wait_for_selector("#inspect:not([hidden])")
    names = pg.eval_on_selector_all("#inspect button[data-line]", "els => els.map(e => e.innerText)")
    assert {"US 1", "state route 5"} <= set(names), names
    pg.locator("#inspect button[data-line='us 1']").first.click()
    assert drawn(pg)["name"] == "US 1"
    assert pg.locator("#inspect").is_hidden()


def test_point_result_clears_the_line_and_keeps_its_pin(app):
    pg, _, _ = app
    pick(pg, "shore trail")
    drawn(pg)
    assert pg.locator(".maplibregl-marker").count() == 0                  # no pin on a line
    pg.evaluate("""() => window.gisnav.showResult({name: 'Rock A', kindId: 'aid', kindLabel: 'Marker', lon: -80.27, lat: 25.53, bbox: null}, null)""")
    assert pg.locator("#highlight").is_hidden() and pg.locator(".maplibregl-marker").count() == 1


def test_offline_from_the_phones_storage(land, browser):
    """The pack stored on the device, the app closed, no network: Find lists the roads and the whole line is drawn."""
    ctx = browser.new_context(viewport={"width": 900, "height": 700})
    pg = ctx.new_page()
    with Server(serve.create_app(packs_dir=land[0], viewer_dir=land[1])) as srv:
        pg.goto(srv.url + "/")
        wait_ready(pg)
        pg.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
        store_pack_from_server(pg, srv.url)
        wait_ready(pg)
        pg.wait_for_function("""async () => (await window.gisnav.store.getAll('kv')).some((r) => r.k.startsWith('lines:fixture-tiny-'))""")
        url = pg.url
    ctx.set_offline(True)
    pg.close()
    pg = ctx.new_page()
    errors = watch_console(pg)
    pg.goto(url)
    wait_ready(pg)
    assert pg.evaluate("window.gisnav.state.packWhere") == "device"
    pick(pg, "US 1")
    d = drawn(pg)
    assert d["length_m"] == pytest.approx(5300, rel=0.02)
    assert not [e for e in errors if not offline_noise(e)], errors
    ctx.close()


OLD_INDEX = {"version": 1, "kinds": [["place", "Place"], ["trail", "Trail"]], "names": [
    ["Shore Trail", 1, *at(400, -1000), *at(0, -1080), *at(800, -1000)], ["Old Town", 0, -80.25, 25.55]]}


def test_old_pack_whose_lines_file_is_missing(land, browser):
    """An old index with trails only and no lines file (offline before it was fetched, or an unknown pack): Find works as
    before and says that the roads are missing; a trail is still drawn whole, from the tiles in its box."""
    with Server(serve.create_app(packs_dir=land[0], viewer_dir=land[1])) as srv:
        ctx = browser.new_context(viewport={"width": 390, "height": 844})
        ctx.route("**/search/names.json", lambda r: r.fulfill(body=json.dumps(OLD_INDEX), content_type="application/json"))
        ctx.route("**/lines/*.json", lambda r: r.fulfill(status=404, body=""))
        pg = ctx.new_page()
        pg.goto(srv.url + "/?sw=0")
        wait_ready(pg)
        pick(pg, "shore trail")
        assert drawn(pg)["length_m"] == pytest.approx(2402, rel=0.02)
        pg.click("#open-search")
        pg.fill("#sr-q", "US 1")
        pg.wait_for_function("document.querySelector('#sr-list').innerText.includes('No match')")
        assert "roads are not on this device yet" in pg.locator("#sr-note").text_content()
        pg.fill("#sr-q", "old town")
        pg.wait_for_selector("#sr-list button")
        pg.locator("#sr-list button").first.click()
        assert pg.locator("#highlight").is_hidden() and pg.locator(".maplibregl-marker").count() == 1
        ctx.close()


# ------------------------------------------------------------------------------------------------ the packs already out

# (pack, typed, name found, length in miles from to). I 75: from its start in Miami Lakes to the pack's north edge near
# exit 116 (mile posts count from its start). US 89 has its official gap in Yellowstone. Bahamas: the one on Eleuthera, an island 110 miles long.
REAL = [("south-florida", [("I-75", "I 75", 110, 120), ("US 41", "US 41", 112, 128), ("A1A", "SR A1A", 38, 50)]),
        ("greater-yellowstone", [("US 89", "US 89", 130, 160), ("continental divide", "Continental Divide Trail", 200, 300),
                                 ("teton crest trail", "Teton Crest Trail", 10, 45)]),
        ("bahamas", [("queens highway", "Queen's Highway", 60, 115)])]


@pytest.mark.pack
@pytest.mark.parametrize("engine", ["chromium", "webkit"])
@pytest.mark.parametrize("pack,cases", REAL, ids=[r[0] for r in REAL])
def test_real_packs(pw, engine, pack, cases):
    if not (paths.PACKS / pack / "tiles" / "land.pmtiles").exists():
        pytest.skip(f"packs/{pack} is not on this machine")
    try:
        b = getattr(pw, engine).launch(**({"args": CHROMIUM_ARGS} if engine == "chromium" else {}))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"{engine} not installed for playwright: {e}")
    with Server(serve.create_app(packs_dir=paths.PACKS)) as srv:
        pg = b.new_page(viewport={"width": 390, "height": 844})
        errors = watch_console(pg)
        pg.goto(f"{srv.url}/?sw=0&pack={pack}")
        pg.wait_for_function("window.gisnav && window.gisnav.state.manifest && document.body.dataset.ready === '1'", timeout=60000)
        for typed, name, lo, hi in cases:
            t0 = time.time()
            pick(pg, typed)
            pg.wait_for_function("(n) => { const h = window.gisnav.highlight.current(); return h && h.name === n && h.result; }",
                                 arg=name, timeout=20000)
            d = drawn(pg)
            assert lo <= d["length_m"] / 1609.344 <= hi, (name, d["length_m"] / 1609.344)
            assert d["points"] < 60000 and time.time() - t0 < 20
        assert not errors, errors
    b.close()
