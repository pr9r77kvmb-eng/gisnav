"""The card "who may use this road or trail today" (landuse.js, decision 0065): the phone works out the day from the dates.

Runs the module on a blank page as in test_viewer_popup.py. The lines are real ones of the Greater Yellowstone build."""
import json
import mimetypes
import re

import pytest

from gisnav import paths
from gisnav.land import landuse

pw = pytest.importorskip("playwright.sync_api")
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as L from './landuse.js';
import * as P from './popup.js';
import * as PADUS from './padus.js';
window.L = L; window.P = P; window.PADUS = PADUS; window.ready = true;
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';');
const day = (s) => L.today('?today=' + s);
window.st = (v, t, s) => L.state(v, t, day(s));
window.card = (sl, p, t, s) => L.card(sl, p, t, day(s));
window.html = (sl, p, t, s) => L.html(L.card(sl, p, t, day(s)), t, day(s), esc);
window.by = (t, s) => L.byState(t, day(s));
window.esc = esc;
</script></body></html>"""


def _table():
    """The table as the build writes it, without a build: every source, text and office of the rule file."""
    r = landuse.rules()
    src = {k: {x: str(v[x]) for x in ("name", "date", "end", "url") if v.get(x)} for k, v in r["sources"].items()}
    for s in src.values():
        s.setdefault("date", "2026-12-27")
    units = {u: {"name": f"District {u}", "forest": "Bridger-Teton National Forest", **{k: v for k, v in d.items() if k != "note"}}
             for u, d in r["units"].items()}
    notes = {k: v if isinstance(v, dict) else {"text": v} for k, v in r["notes"].items()}
    return {"sources": src, "units": units, "notes": notes, "parking": r["parking"],
            "cals": ["n1201-0430,y", "y", "n", "?", "l0701-1130,n", "n1101-0414,y0601-1031@yp"]}


T = _table()
SHADOW = {"class": "minor", "name": "Shadow Mountain Road", "ref": "FS 30340", "u_car": "n1201-0430,y@mv", "u_ohv": "n1201-0430,y@mv",
          "u_atv": "n1201-0430,y@mv", "u_mc": "n1201-0430,y@mv", "u_eb": "n1201-0430,y@mv", "u_foot": "y0501-1130@ft!jw",
          "u_horse": "y0501-1130@ft!jw", "u_bike": "y0501-1130@ft!jw", "u_dog": "y0501-1130@fd!jw", "u_park": "fs",
          "u_unit": "040304", "u_mot": "n1201-0430,y", "u_note": "wpart"}
HORSE_BUTTE = {"class": "track", "name": "Horse Butte Road", "ref": "FS 610", "u_mot": "?", "u_unit": "011107", "u_park": "fs",
               "u_dog": "y@fd", "u_note": "nomap,cgw"}
POLE = {"class": "trail", "name": "Pole Creek Trail", "ref": "7119", "u_car": "n@wa!ft", "u_ohv": "n@wa!ft", "u_atv": "n@wa!ft",
        "u_mc": "n@wa!ft", "u_eb": "n@wa", "u_bike": "n@wa", "u_foot": "y@ft", "u_horse": "y@ft", "u_dog": "y@fd", "u_unit": "040307"}


@pytest.fixture(scope="module")
def page():
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://lu.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://lu.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://lu.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg
        assert errors == []
        br.close()


def _st(page, v, day):
    return page.evaluate("([v, t, d]) => window.st(v, t, d)", [v, T, day])


def _card(page, sl, p, day):
    return page.evaluate("([a, p, t, d]) => window.card(a, p, t, d)", [sl, p, T, day])


def _html(page, sl, p, day):
    return page.evaluate("([a, p, t, d]) => window.html(a, p, t, d)", [sl, p, T, day])


@pytest.mark.parametrize("day,want", [("2026-12-27", "n"), ("2027-05-15", "y"), ("2027-07-01", "y"), ("2027-10-15", "y"),
                                      ("2027-04-30", "n"), ("2027-05-01", "y"), ("2027-11-30", "y"), ("2027-12-01", "n"),
                                      ("2027-01-01", "n"), ("2028-02-29", "n")])
def test_season_edges(page, day, want):
    """Shadow Mountain Road, open 1 May to 30 Nov: the four dates of the brief, the day before, first, last, day after."""
    assert _st(page, SHADOW["u_car"], day) == want


def test_the_phone_and_the_pipeline_read_every_calendar_alike(page):
    cals = ["n1201-0430,y", "?0701-1130,n", "y0601-1130,n", "n1101-0414,?0415-0527,y0528-1011,?1012-1031", "l1201-0430,y", "y", "n0315-0531,y0601-0930"]
    js = page.evaluate("""(cals) => cals.map((c) => { const out = []; for (let d = new Date(2028, 0, 1); d.getFullYear() === 2028; d.setDate(d.getDate() + 1))
        out.push(window.L.state(c || '', {}, new Date(d))); return out.join(''); })""", cals)
    for c, got in zip(cals, js):
        assert got == "".join(landuse.WORD[v] for v in landuse.parse(c)), c


def test_an_order_past_its_end_is_not_known(page):
    end = T["sources"]["yp"]["end"]
    v = "n1101-0414,y0601-1031@yp"
    assert end == "2027-12-31" and _st(page, v, "2027-12-31") == "n" and _st(page, v, "2028-01-01") == "?"
    assert _st(page, "y0501-1130@ft!jw", "2029-05-02") == "?"            # also when the order is the second source
    by = page.evaluate("([t, d]) => window.by(t, d)", [T, "2028-07-01"])
    assert v in by["?"] and "y" in by["y"]                              # the line turns grey too
    c = _card(page, "transportation", {"class": "primary", "name": "Grand Loop Road", "u_car": v, "u_mot": v, "u_unit": "YELL", "u_park": "park"}, "2028-07-01")
    assert c["box"]["cls"] == "unk" and "ended on 31 Dec 2027" in c["rows"][0]["text"]
    assert any(r["label"] == "Ask" and "307-344-7381" in r["text"] for r in c["rows"])


def test_mock_a_closed_road(page):
    c = _card(page, "transportation", SHADOW, "2026-12-27")
    assert c["title"] == "Shadow Mountain Road, FS 30340" and c["sub"].startswith("Forest road · Bridger-Teton, ")
    assert c["box"] == {"cls": "no", "text": "Closed to motor vehicles today (27 Dec). Opens 1 May."}
    rows = {r["label"]: r for r in c["rows"]}
    assert rows["Motor vehicles"]["text"] == "Yes 1 May to 30 Nov. No 1 Dec to 30 Apr."
    assert rows["Parking at the roadside"]["text"] == "No. The road is closed to cars today."
    assert rows["On foot"]["state"] == "?" and "307-739-5400" in rows["Ask"]["text"]
    s = _card(page, "transportation", SHADOW, "2027-07-01")
    assert s["box"] == {"cls": "yes", "text": "Open to cars today (1 Jul). Closes 1 Dec."}
    assert "Right beside the road" in {r["label"]: r for r in s["rows"]}["Parking at the roadside"]["text"]


def test_mock_e_not_known(page):
    c = _card(page, "transportation", HORSE_BUTTE, "2027-07-01")
    assert c["box"] == {"cls": "unk", "text": "Not known whether it is open to motor vehicles today (1 Jul)"}
    rows = {r["label"]: r for r in c["rows"]}
    assert rows["Motor vehicles"]["state"] == "?" and rows["On foot"]["state"] == "?" and rows["Bicycles"]["state"] == "?"
    assert "406-823-6961" in rows["Ask"]["text"] and "Why" in rows
    assert rows["Parking at the roadside"]["text"].startswith("Not known")


def test_mock_b_wilderness_trail(page):
    c = _card(page, "trails", POLE, "2027-07-01")
    rows = {r["label"]: r for r in c["rows"]}
    assert c["title"] == "Pole Creek Trail, 7119" and c["box"] is None
    assert rows["On foot"]["state"] == rows["Horses, pack stock"]["state"] == "y"
    assert rows["Bicycles, e-bikes"]["state"] == rows["Motor vehicles"]["state"] == "n" and rows["Bicycles, e-bikes"]["text"] == "Wilderness."


def test_smaller_vehicles_only_is_not_open_to_cars(page):
    p = {"class": "track", "u_car": "n@mt", "u_atv": "y0701-1130,n@mt", "u_mc": "y0701-1130,n@mt", "u_ohv": "n@mt", "u_mot": "l0701-1130,n", "u_park": "fs"}
    c = _card(page, "transportation", p, "2027-07-01")
    assert c["box"]["cls"] == "small" and "Closed to cars" in c["box"]["text"] and "ATVs, motorcycles" in c["box"]["text"]
    assert _card(page, "transportation", p, "2026-12-27")["box"]["cls"] == "no"


def test_every_answer_line_has_a_source_with_its_date(page):
    for sl, p in (("transportation", SHADOW), ("trails", POLE), ("transportation", HORSE_BUTTE)):
        for day in ("2026-12-27", "2027-05-15", "2027-07-01", "2027-10-15"):
            c = _card(page, sl, p, day)
            for r in c["rows"]:
                assert r["src"] or r.get("state") == "?" or r["label"] in ("Note", "Why"), r
            foot = _html(page, sl, p, day).split('class="srcs"')[1]
            assert len(re.findall(r"\d+ (?:<a [^>]*>)?[^<]+(?:</a>)?, \d+ [A-Z][a-z]{2} \d{4}", foot)) == len(c["src"])


def test_no_distance_is_promised_and_no_raw_blank(page):
    for sl, p in (("transportation", SHADOW), ("transportation", HORSE_BUTTE), ("trails", POLE),
                  ("transportation", {"class": "primary", "ref": "US 26", "name": "<NA>"})):
        for day in ("2026-12-27", "2027-07-01"):
            h = _html(page, sl, p, day)
            assert not re.search(r"\b(30|300|50|150) ?(feet|ft|foot)", h) and "NA&#62;" not in h and "undefined" not in h
    src = (VIEWER / "landuse.js").read_text(encoding="utf-8")
    assert not re.search(r"\b(30|300) ?(feet|ft)\b", src)


def test_raw_details_hide_blanks_and_codes(page):
    h = page.evaluate("(p) => window.P.html('', [{sourceLayer: 'transportation', layerId: 'x', properties: p}], window.esc)",
                      {"class": "track", "ref": "<NA>", "surface": "gravel", **SHADOW, "tracktype": "nan"})
    assert "NA&#62;" not in h and "u_car" not in h and ">nan<" not in h and "minor" in h


def test_the_nearest_road_is_the_open_card(page):
    f = [{"sourceLayer": "transportation", "layerId": "x", "properties": {"class": "track", "name": n}} for n in ("Far", "Near")]
    h = page.evaluate("([f, c]) => window.P.html('', f, window.esc, {}, {}, c)", [f, {"Road: Near (track)": "<i>NEAR</i>", "Road: Far (track)": "<i>FAR</i>"}])
    assert h.index("NEAR") < h.index("FAR") and "Who may use it today" in h[h.index("NEAR"):h.index("FAR")]


def test_state_tribal_and_wilderness_land_in_words(page):
    s = lambda p: dict(page.evaluate("(p) => window.PADUS.summary('protected', p)", p))  # noqa: E731
    wy = s({"manager": "SLB", "mang_type": "STAT", "access": "ST", "state": "WY"})
    assert "day use only" in wy["Access"] and "no camping" in wy["Access"]
    assert "own rules" in s({"manager": "SLB", "access": "OA"})["Access"]      # a pack built before 0065
    assert "ask" in s({"manager": "TRIB", "mang_type": "TRIB", "access": "OA"})["Access"]
    assert "no bicycles" in s({"designation": "WA", "manager": "USFS", "access": "OA"})["Rules"]
    assert s({"manager": "USFS", "access": "OA"})["Access"] == "Open to the public"


def test_highway_in_a_park_follows_the_park(page):
    hwy = {"class": "primary", "ref": "US 26"}
    assert "Public highway" in _card(page, "transportation", hwy, "2027-07-01")["rows"][0]["text"]
    park = _card(page, "transportation", {**hwy, "u_unit": "GRTE", "u_dog": "l@gc"}, "2027-07-01")
    assert "marked pull-outs" in {r["label"]: r for r in park["rows"]}["Parking at the roadside"]["text"]
    assert page.evaluate("([p, t]) => window.L.covered('transportation', p, t)", [{"class": "service"}, T]) is False
    assert page.evaluate("([p]) => window.L.covered('transportation', p, null)", [SHADOW]) is False      # an older pack


def test_the_line_layers_wait_for_the_day():
    layers = json.loads((paths.REPO / "src/gisnav/style/fragments/land.json").read_text(encoding="utf-8"))["layers"]
    lu = [x for x in layers if x["metadata"].get("gisnav:group") == "land use"]
    assert {x["metadata"]["gisnav:landuse-state"] for x in lu} == {"*", "y", "l", "n", "?"}
    for x in lu:                                    # a viewer that knows nothing of the day draws nothing
        assert x["minzoom"] == 11 and x["filter"] == ["in", ["get", "u_mot"], ["literal", []]]
