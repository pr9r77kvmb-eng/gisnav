"""Whose land, may I enter and camp, what is closed for wildlife today (decision 0066): the rules file, the areas made from it, and
the cards on the phone. The rules file is written by hand, so most of this checks the file itself."""
import datetime as dt
import json
import mimetypes
import re

import geopandas as gpd
import pandas as pd
import pytest
import shapely

from gisnav import paths
from gisnav.land import landrules, landuse

R = landrules.rules()
ENT = landrules.entries(R)
OWN = sorted(f.stem.split("-", 1)[1] for f in landrules.RULES_PATH.parent.glob("landrules-*.yaml"))        # regions with a file of their own
ALL = {r: landrules.rules(r) for r in [*R["regions"], *OWN]}
each = pytest.mark.parametrize("reg", ALL)
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def parts(v):
    return v if isinstance(v, list) else [v]


def rows(reg):
    R = ALL[reg]
    for kind, table in (("entry", landrules.entries(R)), ("overlay", R["overlays"])):
        for k, e in table.items():
            for row, v in e["rows"].items():
                for p in parts(v):
                    yield f"{kind} {k}, {row}", row, p


# ------------------------------------------------------------------------------------------------ the rules file
@each
def test_every_source_has_a_link_and_an_end(reg):
    R = ALL[reg]
    for c, s in R["sources"].items():
        assert re.match(r"https://\S+$", s.get("url", "")), f"source {c} has no link"
        assert s.get("name") and isinstance(s.get("date"), dt.date), f"source {c} has no name or date"
        assert isinstance(s.get("end"), dt.date) or s.get("end") == landrules.NONE_STATED, f"source {c}: an end date, or 'none stated'"


@each
def test_every_row_names_its_source(reg):
    R = ALL[reg]
    for where, _, p in rows(reg):
        s = parts(p.get("s") or [])
        assert s and all(c in R["sources"] for c in s), f"{where}: no source, or an unknown one ({s})"
        assert p.get("t") and set(p) <= {"d", "a", "t", "more", "s"}, where
        assert p.get("a", "y") in ("y", "n", "?", "l"), where
        for d in parts(p.get("d") or []):
            assert re.fullmatch(r"\d{4}-\d{4}", d) and d[:4] in landuse.DAY_NO and d[5:] in landuse.DAY_NO, where
    for c, k in R["closures"].items():
        assert k["s"] and all(x in R["sources"] for x in parts(k["s"])), c
        assert all(x in R["sources"] for x in k["cal"].split("@")[1].split("!")), c
    for k, u in R["units"].items():
        assert u["s"] in R["sources"] and (u.get("phone") or u.get("extra")), k


@each
def test_every_entry_says_whether_one_may_enter_on_every_day(reg):
    R = ALL[reg]
    ENT = landrules.entries(R)
    for k, e in ENT.items():
        v = parts(e["rows"]["enter"])
        assert "d" not in v[-1], f"{k}: no answer for the rest of the year"
        assert all(p.get("a") for p in v), k
        assert e["title"] and e["kind"], k
    assert set(m["k"] for m in R["match"]) | set(R["districts"].values()) <= set(ENT)
    labels = {r for e in [*ENT.values(), *R["overlays"].values()] for r in e["rows"]}
    assert labels <= set(R["labels"]), labels - set(R["labels"])


@each
def test_the_owners_words_for_land_that_is_not_recorded(reg):
    R = ALL[reg]
    ENT = landrules.entries(R)
    p = ENT["private"]
    assert p["title"] == "Not recorded as public land" and p["rows"]["enter"]["t"] == "Treat as private: ask the owner before you enter."
    assert p["rows"]["enter"]["a"] == "?"


@each
def test_the_blm_card_on_the_grazing_lease(reg):
    ENT = landrules.entries(ALL[reg])
    for k in {m["k"] for m in ALL[reg]["match"] if m.get("manager") == "BLM"}:
        t = ENT[k]["rows"]["lease"]["t"]
        assert "may not shut you out" in t and "neighbour's own land" in t and "permission" in t


@each
def test_no_distance_for_parking_at_the_roadside(reg):
    for where, row, p in rows(reg):
        text = p["t"] + p.get("more", "")
        assert "300 f" not in text, where
        if "30 feet" in text:
            assert "water" in text and row == "camp", where
        assert not (row == "motor" and re.search(r"\d+ (feet|yards|m)\b", text)), where


def test_winter_zones_of_the_conservation_district_are_nowhere():
    """Owner item 79, final: not used, not named, and no word of an answer to come."""
    for f in ("src/gisnav/config/landrules.yaml", "src/gisnav/land/landrules.py", "src/gisnav/viewer/landrules.js", "src/gisnav/config/landuse.yaml",
              "src/gisnav/config/land.yaml", "src/gisnav/config/glossary.yaml", "src/gisnav/viewer/index.html",
              *(f"src/gisnav/config/{k}-{r}.yaml" for k in ("landrules", "landuse") for r in OWN)):
        text = (paths.REPO / f).read_text(encoding="utf-8")
        assert not re.search(r"tcd\b|conservation district|InteragencyTravelZones", text, re.I), f
        assert not re.search(r"(\bpending|awaiting|not yet|which parts yet|once the district)", text, re.I), f


FIRE_CLOSURES = {"fs-little-giant": "06-17-07-2026-48", "fs-three-queens": "06-17-03-2026-47", "fs-copper-creek": "06-09-26-10",
                 "fs-dragon-bravo": "03-07-03-26-07"}


@each
def test_forest_land_shows_the_winter_dates_and_the_phone_without_outlines(reg):
    R = ALL[reg]
    ENT = landrules.entries(R)
    for code, k in R["districts"].items():
        w = parts(ENT[k]["rows"]["wild"])
        assert any(x in " ".join(p["t"] for p in w) for x in MONTHS), f"{k}: no dates"
        assert re.fullmatch(r"\d{3}-\d{3}-\d{4}", R["units"][code]["phone"]), code
    fs = {c for c, s in R["sources"].items() if "Forest Service" in s["name"] or "CFR 261" in s["name"]}
    for c, k in R["closures"].items():
        if fs & set(parts(k["s"])):         # owner, 2026-12-28: the Forest Service's own outlines, of its fire closures only
            assert c in FIRE_CLOSURES and re.search(r"\b[Ff]ires?\b", k["why"]) and k["once"] is True, f"{c}: an outline from a forest order"
            assert k["who"] == "all" and k["unit"] in R["units"]
            assert all("drawn" in o or o["layer"].startswith("usfs-fire-closures/") for o in k["outline"])


@pytest.mark.parametrize("k", FIRE_CLOSURES)
def test_a_fire_closure_is_the_order_in_force_and_ends_with_it(k):
    """The outline is picked by the number of the order; the order, the calendar and the line rules share one last day."""
    reg = next(r for r in OWN if k in ALL[r].get("closures", {}))
    c, src = ALL[reg]["closures"][k], ALL[reg]["sources"]
    cal, code = c["cal"].split("@")
    assert src[code]["end"] == dt.date(2027, 4, 30) and cal.endswith("-0430") and FIRE_CLOSURES[k] in src[code]["name"]
    for o in c["outline"]:
        assert "drawn" in o or re.fullmatch("|".join(o["where"].values()), FIRE_CLOSURES[k])
    r = landuse.rules(reg)
    line = [x for x in r["rules"] if x.get("within") == k]
    assert len(line) == 1 and set(line[0]["use"].values()) == {cal} and set(line[0]["use"]) >= {"foot", "horse", "bike", "car", "ohv", "mc"}
    assert r["sources"][line[0]["src"]]["end"] == src[code]["end"]


def test_the_outline_of_a_closure_must_be_in_the_data_of_the_whole_region(tmp_path):
    """An order the service no longer lists stops the build: without the check its roads would read "yes" again."""
    r, f = ALL["salish-cascades"], tmp_path / "q.geojson"
    box = landrules.regions.get("salish-cascades").box.bbox

    def outline(number, bbox):
        gpd.GeoDataFrame({"ClosureOrderNumber": [number]}, geometry=[shapely.box(-120.9, 47.9, -120.8, 48.0)], crs=4326).to_file(f)
        return landrules.outline("fs-little-giant", {"usfs-fire-closures/r06_areas": {"path": str(f), "count": 1, "bbox": bbox, "retrieved": "2026-12-28"}}, r)

    assert outline("06-17-07-2026-48", box).area > 1e6
    assert outline("06-17-07-2026-46", [0, 0, 1, 1]).is_empty        # a small sample of the region: nothing to say
    with pytest.raises(ValueError, match="fs-little-giant"):
        outline("06-17-07-2026-46", box)


def test_the_outline_read_off_the_three_queens_map():
    """Order -47 has a map but no data: 37,801 acres from Kachess Lake to the crest."""
    g = landrules.outline("fs-three-queens", {}, ALL["salish-cascades"])
    assert g.area / 4046.856 == pytest.approx(37801, abs=60)
    pts = gpd.GeoSeries(gpd.points_from_xy([-121.24, -121.0, -121.24], [47.44, 47.44, 47.25]), crs=4326).to_crs(landrules.M_CRS)
    assert [bool(g.contains(p)) for p in pts] == [True, False, False]


def words(md):
    return f"{int(md[2:])} {MONTHS[int(md[:2]) - 1]}"


@each
def test_a_closures_words_and_dates_agree(reg):
    R = ALL[reg]
    for c, k in R["closures"].items():
        cal = k["cal"].split("@")[0]
        landuse.parse(cal)
        text = k["t"] + " " + k.get("note", "")
        if cal == "n":                                            # until the office opens it
            continue
        if c in ("bear-b", "bear-b2", "bear-n", "bear-f"):        # the Friday of a weekend; an opening "by" a day; two rules in one
            continue
        for a, b in re.findall(r"n(\d{4})-(\d{4})", cal):
            nxt = (dt.date(2027, int(b[:2]), int(b[2:])) + dt.timedelta(1)).strftime("%m%d")
            until = f"{words(nxt)}, {k['at']}" if k.get("at") else words(b)      # "until 1 May, 6 am" ends with 30 April
            assert words(a) in text and (words(b) in text or until in text), f"{c}: {cal} against {text!r}"


# ------------------------------------------------------------------------------------------------- the areas
def sq(x, y, w, h=None):
    return shapely.box(x, y, x + w, y + (h or w))


def _prot(recs):
    d = [{"feat_class": "fee", "manager": None, "state": "WY", "designation": None, "name": None, "src_date": "2025-01-01", **r} for r in recs]
    return gpd.GeoDataFrame(d, geometry="geometry", crs=landrules.M_CRS).to_crs(4326)


@pytest.fixture(scope="module")
def made():
    x0, y0 = -1_150_000.0, 2_350_000.0        # a place in Wyoming, in metres
    p = _prot([
        {"manager": "BLM", "name": "Pinedale Field Office", "geometry": sq(x0, y0, 20000, 40000)},
        {"manager": "SLB", "name": "State Lands 1", "geometry": sq(x0 + 5000, y0 + 5000, 1600)},             # inside the BLM record
        {"manager": "USFS", "name": "Bridger National Forest", "geometry": sq(x0 + 20015, y0, 10000, 40000)},  # 15 m gap: a drawing error
        {"feat_class": "easement", "manager": "NGO", "name": "Ranch easement", "geometry": sq(x0 + 32000, y0 + 5000, 3000)}])
    box = gpd.GeoSeries([sq(x0 + 500, y0 + 500, 38000, 38000)], crs=landrules.M_CRS).to_crs(4326).total_bounds
    return landrules.units(p, {}, list(box), R), list(box)


def test_every_place_has_one_entry(made):
    u, box = made
    m = u.to_crs(landrules.M_CRS)
    b = gpd.GeoSeries([shapely.segmentize(shapely.box(*box), 0.01)], crs=4326).to_crs(landrules.M_CRS).iloc[0]
    assert abs(m.area.sum() - b.area) / b.area < 0.001                       # all of the box, nothing twice
    i, j = m.sindex.query(m.geometry, predicate="overlaps")
    assert max((m.geometry.iloc[a].intersection(m.geometry.iloc[c]).area for a, c in zip(i, j) if a < c), default=0) < 1000


def test_the_stricter_record_counts_and_the_other_is_named(made):
    u, _ = made
    s = u[u["k"] == "wystate"]
    assert len(s) == 1 and s["also"].iloc[0] == "blm-pinedale"
    b = u[u["k"] == "blm-pinedale"]
    assert set(b["unit"]) == {"blm-Pinedale Field Office"} and set(b["name"]) == {"Pinedale Field Office"}


def test_land_nobody_records_is_private_and_a_drawing_gap_is_not(made):
    u, _ = made
    p = u[u["class"] == "private"].to_crs(landrules.M_CRS)
    assert set(p["k"]) == {"private"} and set(p["also"].dropna()) == {"easement"}
    assert p.geometry.map(lambda q: shapely.buffer(q, -landrules.SLIVER_M).is_empty).sum() == 0       # no 15 m strip


def test_a_region_without_rules_stays_as_it_was():
    assert landrules.build({"protected": _prot([{"geometry": sq(0, 0, 10)}])}, {}, "bahamas", [0, 0, 1, 1]) == {}


def test_the_sea_is_not_private_and_land_abroad_has_its_own_entry():
    """The box holds sea in the west and foreign land in the north; the public record covers the south-east."""
    box = [-123.0, 48.0, -122.8, 48.2]
    to = lambda *b: gpd.GeoSeries([shapely.segmentize(shapely.box(*b), 0.01)], crs=4326).to_crs(landrules.M_CRS).iloc[0]
    prot = _prot([{"geometry": to(-122.9, 48.0, -122.8, 48.1), "manager": "ZZZ", "name": "A"}])
    r = {**R, "abroad": "local"}
    g = {"dry": to(-122.95, 48.0, -122.8, 48.2), "abroad": to(-123.0, 48.15, -122.8, 48.2)}
    u = landrules.units(prot, {}, box, r, g).to_crs(landrules.M_CRS)
    at = lambda lon, lat: set(u["k"][u.geometry.contains(gpd.GeoSeries.from_xy([lon], [lat], crs=4326).to_crs(landrules.M_CRS).iloc[0])])
    assert at(-122.98, 48.1) == set() and at(-122.93, 48.05) == {"private"} and at(-122.85, 48.12) == {"private"}
    assert at(-122.85, 48.18) == {"local"} and at(-122.85, 48.05) == {"other"}


def test_land_the_pack_leaves_out_is_not_private():
    """South Florida (#1177): the land layers end at four counties, so land north of them has no record, public or not."""
    f = lambda *b: gpd.GeoDataFrame(geometry=[shapely.box(*b)], crs=4326)
    clip = f(-81.0, 26.0, -80.5, 26.25)
    held = gpd.GeoSeries([landrules._held(f(-81.0, 26.0, -80.5, 26.35), clip)], crs=landrules.M_CRS).to_crs(4326).iloc[0]
    assert held.contains(shapely.Point(-80.7, 26.2)) and held.within(clip.geometry[0].buffer(1e-5))
    assert landrules._held(f(-81.0, 26.0, -80.5, 26.2), clip) is None


def test_a_forest_unit_without_an_outline_takes_the_land_no_district_has(monkeypatch):
    """Lake Tahoe Basin (#1177): inside the box, forest land without a district; the district next door does not take it."""
    r = landrules.rules("sierra-tahoe")
    assert r["no_district"]["k"] in r["entries"]
    to = lambda *b: gpd.GeoSeries([shapely.box(*b)], crs=4326).to_crs(landrules.M_CRS).iloc[0]
    d = gpd.GeoDataFrame({"districtorgcode": ["050355"]}, geometry=[to(-120.4, 38.8, -120.2, 39.0)], crs=landrules.M_CRS)
    monkeypatch.setattr(landrules, "_read", lambda metas, key: d)
    df = gpd.GeoDataFrame({"k": ["eldorado"], "name": [""]}, geometry=[to(-120.4, 38.8, -120.1, 39.0)], crs=landrules.M_CRS)
    out = landrules._districts(df, {}, r)
    assert set(zip(out["k"], out["unit"])) == {("eldorado-pacific", "050355"), ("tahoebasin", "tahoebasin")}


# ------------------------------------------------------------------------------------------------- the cards
def _table():
    """The table as the build writes it, without a build."""
    c = pd.DataFrame({"k": list(R["closures"])})
    u = pd.DataFrame({"k": list(ENT), "also": None, "unit": None, "over": None})
    u.loc[: len(R["overlays"]) - 1, "over"] = list(R["overlays"])
    u = pd.concat([u, pd.DataFrame({"k": "private", "also": None, "over": None, "unit": list(R["units"])})], ignore_index=True)
    return json.loads(json.dumps(landrules.table(u, c, {}, R)))


T = _table()
VIEWER = paths.REPO / "src" / "gisnav" / "viewer"
PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body><script type="module">
import * as L from './landuse.js';
import * as R from './landrules.js';
const day = (s) => L.today('?today=' + s);
window.unit = (p, t, s, near) => R.unitCard(p, t, day(s), near);
window.closure = (k, t, s) => R.closureCard({ k }, t, day(s));
window.drawn = (t, s) => R.today(t, day(s));
window.shut = (c, t, s) => R.closed(c, t, day(s));
window.inside = (card, sl, ks, t, s) => R.inside(card, sl, ks.map((k) => ({ k })), t, day(s));
window.ready = true;
</script></body></html>"""


@pytest.fixture(scope="module")
def page():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page()

        def handler(route):
            name = route.request.url.split("http://lr.local/", 1)[1]
            if name == "t.html":
                return route.fulfill(status=200, body=PAGE, content_type="text/html")
            f = VIEWER / name
            if f.exists():
                return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0])
            route.fulfill(status=404)
        pg.route("http://lr.local/**", handler)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto("http://lr.local/t.html")
        pg.wait_for_function("window.ready === true", timeout=15000)
        yield pg
        assert errors == []
        br.close()


def _unit(page, day, near=False, **p):
    return page.evaluate("([p, t, d, n]) => window.unit(p, t, d, n)", [p, T, day, near])


def _closure(page, k, day):
    return page.evaluate("([k, t, d]) => window.closure(k, t, d)", [k, T, day])


def _rows(c):
    return {r["label"]: r for r in c["rows"]}


def test_mock_c_land_nobody_records(page):
    c = _unit(page, "2027-07-01", k="private")
    assert c["title"] == "Not recorded as public land"
    assert c["box"] == {"cls": "unk", "text": "Treat as private: ask the owner before you enter."}
    e = _rows(_unit(page, "2027-07-01", k="private", also="easement"))
    assert "does not open it to the public" in e["Easement"]["text"]


def test_mock_d_closed_for_wildlife(page):
    c = _closure(page, "gt-hunt", "2026-12-27")
    assert c["title"] == "Mount Hunt and Prospectors Mountain"
    assert c["box"] == {"cls": "no", "text": "No entry today (27 Dec), on foot or on skis either. Opens 1 May."}
    assert "307-739-3399" in _rows(c)["Ask"]["text"] and c["src"][0] == "gc"


@pytest.mark.parametrize("k,days", [("gt-hunt", ["2026-11-30", "2026-12-01", "2027-04-30", "2027-05-01"]),
                                    ("gt-snake", ["2026-12-14", "2026-12-15", "2027-04-01", "2027-04-02"]),
                                    ("bear-e", ["2027-03-09", "2027-03-10", "2027-06-30", "2027-07-01"]),
                                    ("bird-molly", ["2027-04-30", "2027-05-01", "2027-09-15", "2027-09-16"])])
def test_a_closure_is_drawn_from_its_first_to_its_last_day(page, k, days):
    shown = [k in page.evaluate("([t, d]) => window.drawn(t, d)", [T, d])["all"] for d in days]
    assert shown == [False, True, True, False]
    assert [_closure(page, k, d) is not None for d in days] == shown


def test_a_limit_is_no_closure(page):
    d = page.evaluate("([t, d]) => window.drawn(t, d)", [T, "2027-08-01"])
    assert "bear-a" in d["part"] and "bear-a" not in d["all"]
    c = _closure(page, "bear-a", "2027-08-01")
    assert c["box"] == {"cls": "small", "text": "Stay on the marked trail today (1 Aug). Ends 16 Sep, 8 am."}


def test_an_order_past_its_end_answers_nothing(page):
    """Jackson: in winter 2028 the order holds, in the winter after its last day it does not, and the card says whom to ask."""
    c = _unit(page, "2028-12-27", k="bt-jackson", unit="040304")
    assert c["box"]["cls"] == "unk" and "closed to everyone" in c["box"]["text"]
    c = _unit(page, "2029-12-27", k="bt-jackson", unit="040304")
    assert c["box"]["cls"] == "unk" and "04-03-24-205 (winter closures) ended on 1 May 2029" in c["box"]["text"]
    assert "307-739-5400" in _rows(c)["Ask"]["text"]


def test_a_fire_closure_goes_after_the_last_day_of_its_order(page):
    """`once`: from 1 May 2027 there is no outline and no "no". An order that comes back each winter turns into "ask" instead."""
    f = lambda c, d: page.evaluate("([c, d]) => window.shut(c, {sources: {x: {end: '2027-04-30'}}}, d)", [c, d])      # noqa: E731
    fire, winter = {"cal": "n1101-0430@x", "once": True}, {"cal": "n1101-0430@x"}
    assert [f(fire, d) for d in ("2026-12-28", "2027-04-30", "2027-05-01", "2027-11-01", "2028-01-10")] == ["n", "n", "", "", ""]
    assert [f(winter, d) for d in ("2027-04-30", "2027-05-01", "2027-11-01")] == ["n", "", "?"]


def test_forest_land_in_winter_and_in_summer(page):
    w, s = (_unit(page, d, k="bt-jackson", unit="040304") for d in ("2026-12-27", "2027-07-01"))
    assert w["box"]["cls"] == "unk" and "does not draw them" in _rows(w)["Wildlife closures"]["text"]
    assert s["box"]["cls"] == "yes" and "5 days in 30" in _rows(s)["Length of stay"]["text"]


def test_a_wilderness_changes_its_rows_and_a_second_record_is_named(page):
    c = _unit(page, "2027-07-01", k="bt-pinedale", unit="040307", over="wild15")
    assert _rows(c)["Driving"]["state"] == "n" and "15 people" in _rows(c)["Groups"]["text"] and "Wilderness" in c["sub"]
    c = _unit(page, "2027-07-01", k="wystate", also="blm-pinedale")
    assert "BLM land, Wyoming" in _rows(c)["Second record"]["text"]


def test_a_trail_inside_a_closed_area_is_closed(page):
    """The card of the trail under the tap must not say "on foot: yes" beside the card of the closure."""
    card = {"title": "Trail", "box": None, "src": [], "rows": [{"label": "On foot", "state": "y", "text": "", "src": [1]}, {"label": "Bicycles", "state": "n", "text": "x", "src": [1]},
                                                              {"label": "Office", "text": "y", "src": []}]}
    f = lambda sl, ks, d: page.evaluate("([c, sl, ks, t, d]) => window.inside(c, sl, ks, t, d)", [card, sl, ks, T, d])      # noqa: E731
    c = f("trails", ["gt-hunt"], "2026-12-27")
    assert c["box"] == {"cls": "no", "text": "Closed today (27 Dec), on foot too: Mount Hunt and Prospectors Mountain. Opens 1 May."}
    assert _rows(c)["On foot"]["state"] == "n" and _rows(c)["Bicycles"]["text"] == "x" and "state" not in _rows(c)["Office"]
    assert f("trails", ["gt-hunt"], "2027-07-01") == card and f("trails", ["bear-a"], "2027-08-01") == card
    assert f("transportation", ["gt-hunt"], "2026-12-27")["rows"][-1]["label"] == "Note"


def test_a_pack_without_land_rules_hides_the_switch():
    """`label.switch` sets display, so `hidden` alone hides nothing: each switch of the panel needs its own rule."""
    html = (paths.REPO / "src/gisnav/viewer/index.html").read_text(encoding="utf-8")
    css = (paths.REPO / "src/gisnav/viewer/style.css").read_text(encoding="utf-8")
    rows = re.findall(r'<label class="switch" id="([\w-]+)" hidden>', html)
    assert "landrules-row" in rows
    for i in rows:
        assert re.search(rf"#{i}\[hidden\][^{{}}]*{{ display: none", css), i


def test_records_of_an_agency_layer_can_be_picked(tmp_path):
    """Canyon de Chelly is missing from the record of public land: one record of the parks' own outlines fills it, not all of them."""
    f = tmp_path / "boundary.geojson"
    gpd.GeoDataFrame({"UNIT_CODE": ["CACH", "ZION"], "UNIT_NAME": ["Canyon de Chelly National Monument", "Zion National Park"]},
                     geometry=[shapely.box(-109.6, 36, -109.3, 36.3), shapely.box(-113.2, 37.1, -112.9, 37.4)], crs=4326).to_file(f)
    x = ALL["canyon-country"]["records"][0]
    q = landrules._records(x, {x["layer"]: {"path": str(f), "count": 2, "retrieved": "2026-12-28"}})
    assert list(q["name"]) == ["Canyon de Chelly National Monument"]
    assert landrules.match(q.drop(columns="geometry").iloc[0].to_dict(), ALL["canyon-country"])[1] == "cach"
