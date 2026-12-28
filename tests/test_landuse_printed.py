"""Printed vehicle maps of the Custer Gallatin read into the land-use answers (#1184, decision 0065 item 12)."""
import json

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString

from gisnav.land import landuse, printed

HEBGEN = [("unit", "011107"), ("land", "USFS")]
TABLE = {"sheets": {"GMB": {"src": "gp", "ebikes": True}, "ABE": {"src": "ap"}}}


def on(cal, day):
    return landuse.WORD[int(landuse.parse(cal.split("@")[0])[landuse.DAY_NO[day]])]


def same(cal, want):
    """One calendar can be written two ways: "n1202-0531,y" is "y0601-1201,n"."""
    return bool((landuse.parse(cal.split("@")[0]) == landuse.parse(want)).all())


def _ev(code, ans, **kw):
    return {"code": code, "ans": ans, "num": None, "names": [], "season": None, "facuse": None, "ref": "", **kw}


class Ctx:
    printed, rules = {"011107"}, landuse.rules()

    def has_map(self, unit):
        return False


def _ans(row, ev):
    return landuse.answer({"src": "geofabrik-osm", **row}, True, ev, frozenset(HEBGEN), set(), Ctx())


def row(section, number, dates, a, b, name="Some Road", sheet="GMB"):
    return {"sheet": sheet, "section": section, "number": number, "name": name, "dates": dates, "from": a, "to": b}


def road(num, miles, bmp=0.0, x=0.0, name="X"):
    return gpd.GeoDataFrame({"num": [num], "name": [name], "bmp": [bmp]}, geometry=[LineString([(x, 0), (x + miles * printed.MILE_M, 0)])], crs=5070)


def test_transcription_is_whole():
    t = landuse.rules()["printed"][0]
    rows = printed.read(landuse.RULES_PATH.parent / t["file"])
    assert len(rows) == 485
    n = {s: sum(r["sheet"] == s for r in rows) for s in t["sheets"]}
    assert n == {"GMF": 154, "GMB": 191, "ABW": 48, "ABE": 92}
    for r in rows:
        assert float(r["from"]) < float(r["to"]), r
        printed.season(r["dates"])
        assert ("-round" in r["dates"].lower()) != r["section"].endswith("S"), r           # the seasonal half of each table has dates
        assert set(printed.answers([r], False)) == set(printed.MOTOR)
    for s in t["sheets"].values():
        assert s["src"] in landuse.rules()["sources"]


def test_the_card_names_the_edition_of_each_map():
    """Absaroka-Beartooth is the 2026 edition (#1186), Gallatin/Madison still 2025; no note gives one year for both maps."""
    r = landuse.rules()
    assert "2026 edition" in r["sources"]["ap"]["name"] and str(r["sources"]["ap"]["date"]).startswith("2026")
    assert "2025 edition" in r["sources"]["gp"]["name"] and "newer edition" not in str(r)
    for n in ("noprint", "shown"):
        assert "Absaroka-Beartooth 2026, Gallatin and Madison 2025" in r["notes"][n]


def test_shapes_from_the_drawing():
    t = landuse.rules()["printed"][0]
    f = json.loads((landuse.RULES_PATH.parent / t["shapes"]).read_text())["features"]
    nums = {printed.number(r["number"]) for r in printed.read(landuse.RULES_PATH.parent / t["file"])}
    assert f and {x["properties"]["kind"] for x in f} == {"road", "shown", "public", "not drawn"}
    assert all(printed.number(x["properties"]["num"]) in nums for x in f if x["properties"]["kind"] == "road")


@pytest.mark.parametrize("text,cal", [("Year-round", "y"), ("05/01 - 12/01", "y0501-1201,n"), ("5/31 - 12/01", "y0531-1201,n"), ("12/02 - 10/14", "y1202-1014,n")])
def test_season(text, cal):
    assert printed.season(text) == cal


def test_a_remark_behind_the_dates_is_no_plain_yes():
    assert printed.season("05/16 - 12/01 weekends only").startswith("?0516-1201")
    with pytest.raises(ValueError):
        printed.season("see order")


def test_numbers_and_families():
    assert printed.number("FS 291-C") == printed.number("291C") == printed.number("NF 291 C") == "291C"
    assert printed.family(row("HLS", "610", "", "0", "1", "Horse Butte Road")) == "road"
    assert printed.family(row("T50S", "610", "", "0", "1", "Lower Buck Ridge Trail")) == "trail"
    assert printed.family(row("T50S", "3219A", "", "0", "1", "Mica Creek Road")) == "road"          # "Trails and Gated Roads"


def test_two_lines_add_up_and_cars_take_the_shorter():
    small, everyone = row("T50S", "1", "06/16 - 12/01", "0", "1"), row("ALLS", "1", "07/16 - 12/01", "0", "1")
    a = printed.answers([small, everyone], False)
    for u, want in {"car": "y0716-1201,n", "ohv": "y0716-1201,n", "atv": "y0616-1201,n", "mc": "y0616-1201,n"}.items():
        assert same(a[u], want), u
    b = printed.answers([row("HLS", "993", "5/31 - 12/01", "0", "1"), row("HLS", "993", "06/01 - 12/01", "0", "1")], True)
    assert same(b["car"], "y0601-1201,n") and b["atv"] == "n" and b["eb"] == b["e2"] and same(b["eb"], "y0531-1201,n")
    assert "eb" not in a                                                      # the Absaroka-Beartooth sheets have no e-bike box


def test_mileposts_cut_a_road_and_what_lies_past_them_has_no_record():
    rows = [row("HL", "62", "Year-round", "1.0", "2.0"), row("HLS", "62", "05/16 - 03/31", "2.0", "4.0")]
    r = printed.records(TABLE, rows, {"road": road("62", 5.0)})
    assert [(round(a, 2), round(b, 2)) for a, b in zip(r["from"], r["to"])] == [(1, 2), (2, 4)]
    assert [round(g.length / printed.MILE_M, 2) for g in r.geometry] == [1, 2] and r["ans"][0]["car"] == "y" and same(r["ans"][1]["car"], "y0516-0331,n")
    assert list(printed.records(TABLE, rows, {"road": road("62", 1.0, bmp=2.5)})["from"]) == [2.5]       # the data's own first milepost counts
    assert printed.records(TABLE, rows, {"road": road("63", 5.0)}).empty


def test_osm_motorcycles_yes_is_not_closed_by_its_general_no():
    """Red Cub Trail 205: motor_vehicle=no, motorcycle=yes. On forest land the yes opens nothing, but the no is not about motorcycles."""
    tags = {"osm_motor": "no", "osm_mc": "yes"}
    a = landuse.osm_answers(tags, True)
    assert "mc" not in a and a["car"] == a["ohv"] == a["atv"] == "n"
    assert landuse.osm_answers({"osm_motor": "no"}, True)["mc"] == "n" and landuse.osm_answers(tags, False)["mc"] == "y"


def test_a_trail_needs_its_name_too():
    """Trail 2 is the Boone Peak Driveway in the Crazy Mountains and the Lake Fork Trail in the Beartooth wilderness."""
    rows = [row("MC", "2", "Year-round", "0", "9", "Boone Peak Driveway Trail")]
    assert printed.records(TABLE, rows, {"trail": road("2", 5.0, name="LAKE FORK")}).empty
    assert len(printed.records(TABLE, rows, {"trail": road("2", 5.0, name="BOONE PEAK")})) == 1


def test_printed_map_beats_the_closed_list_only_for_the_same_road():
    pr = {**_ev("pr", printed.answers([row("HLS", "1731", "05/01 - 12/01", "0", "1")], True), num="1731"), "src": "gp"}
    cl = {u: "n" for u in ("car", "ohv", "atv", "mc", "eb", "e2")}
    a = _ans({"class": "track"}, [_ev("cl", cl, num="1731"), pr])
    assert same(a["u_car"], "y0501-1201,n") and "gp" in a["u_car"]
    assert on(a["u_car"], "0701") == "y" and on(a["u_car"], "1227") == "n" and on(a["u_atv"], "0701") == "n"
    b = _ans({"class": "track"}, [_ev("cl", cl, num="1736"), pr])
    assert all(on(b["u_car"], d) == "n" for d in ("1227", "0515", "0701", "1015"))             # another number: the stricter one counts


def test_printed_season_of_a_motorcycle_trail_beats_contradicting_trail_data():
    """Ramshorn Lake, trail 160: the forest's data says motorcycles 07/16-09/04 and, in the next field, restricted 01/01-12/31."""
    ft = _ev("ft", {"mc": "n", "atv": "n", "foot": "y"}, num="160")
    pt = {**_ev("pt", printed.answers([row("MCS", "160", "07/16 - 09/04", "0", "1", "Ramshorn Lake")], True), num="160"), "src": "gp"}
    a = landuse.answer({"src": "usfs-edw", "class": "trail"}, False, [ft, pt], frozenset(HEBGEN), set(), Ctx())
    assert same(a["u_mc"], "y0716-0904,n") and on(a["u_atv"], "0801") == on(a["u_car"], "0801") == "n" and a["u_foot"].startswith("y")
    b = landuse.answer({"src": "usfs-edw", "class": "trail"}, False, [{**ft, "num": "161"}, pt], frozenset(HEBGEN), set(), Ctx())
    assert on(b["u_mc"], "0801") == "n"


def test_osm_private_does_not_close_a_road_the_printed_map_opens():
    """Rainbow Point Campground Road, 6952: access=private in OpenStreetMap, open all year on the legal map."""
    pr = {**_ev("pr", printed.answers([row("HL", "6952", "Year-round", "0", "2")], True), num="6952"), "src": "gp"}
    a = _ans({"class": "service", "access": "private"}, [pr])
    assert a["u_car"] == "y@gp" and a["u_foot"].startswith("y") and on(a["u_atv"], "0701") == "n"
    assert _ans({"class": "service", "access": "private", "osm_motor": "no"}, [pr])["u_car"].startswith("n@os")       # its own motor tag counts
    assert _ans({"class": "track", "access": "private"}, [_ev("rd", {}, num="6952")])["u_car"].startswith("n@os")

    class C:
        recs = {"pr": [{"num": "6952"}]}
    hit = {"pr": (np.zeros(2, int), np.array([2.0, 17.0]))}
    landuse._choose_printed(hit, C, np.zeros(2, int), [{"class": "service", "access": "private"}])
    assert list(hit["pr"][0]) == [0, -1]                                      # a private drive beside it stays private


def test_a_road_the_printed_map_leaves_out_says_so():
    a = _ans({"class": "minor"}, [_ev("rd", {}, num="1")])
    assert a["u_mot"] == "?" and a["u_note"].startswith("noprint")
    b = _ans({"class": "track"}, [_ev("rd", {}, num="1"), _ev("ps", {}, own=True)])                              # drawn there, but without dates that fit
    assert b["u_mot"] == "?" and b["u_note"].startswith("shown") and "u_car" not in b


def test_side_roads_do_not_take_the_dates_of_the_road_they_leave():
    """Found by the fresh check: Conservation Lane, Crevice Road, Fs 6906 beside or at the end of a printed road."""
    class C:
        recs = {"pr": [{"num": "6945", "names": ["Bald Mountain Road"]}], "ps": [{"num": None}], "cl": [{"num": "6945"}, {"num": "7"}]}

    def kept(n_on, n_all, d, row, ps=None):
        idx = np.where(np.arange(n_all) < n_on, 0, -1)
        hit = {"pr": (idx.copy(), np.where(idx >= 0, float(d), np.inf))}
        if ps is not None:
            hit["ps"] = (idx.copy(), np.where(idx >= 0, float(ps), np.inf))
        landuse._choose_printed(hit, C, np.zeros(n_all, int), [{"class": "track", **row}])
        return int((hit["pr"][0] >= 0).sum())
    assert kept(5, 40, 3, {}) == 0                                            # 60 m of a 480 m line
    assert kept(5, 6, 3, {}) == 5 and kept(12, 40, 3, {}) == 12               # a short road of its own; a longer stretch
    assert kept(12, 40, 3, {"name": "Crevice Road"}) == 0                     # another name: 144 m of a longer road are its junction
    assert kept(12, 40, 3, {"name": "Bald Mountain Spur"}) == 12
    assert kept(40, 40, 24, {}) == 0 and kept(40, 40, 24, {"ref": "FS 6945"}) == 40        # a track 24 m beside it
    assert kept(40, 40, 12, {}, ps=2) == 0 and kept(40, 40, 4, {}, ps=2) == 40             # the road drawn without dates is nearer
    for num, left in ((0, 0), (1, 5)):                                        # nor its closing in the closed-road list; another number's stays
        idx = np.where(np.arange(40) < 5, 0, -1)
        hit = {"pr": (idx.copy(), np.where(idx >= 0, 3.0, np.inf)), "cl": (np.where(idx >= 0, num, -1), np.where(idx >= 0, 3.0, np.inf))}
        landuse._choose_printed(hit, C, np.zeros(40, int), [{"class": "minor", "name": "Conservation Lane"}])
        assert int((hit["cl"][0] >= 0).sum()) == left


def test_motor_trails_name_the_interim_order():
    pt = {**_ev("pt", printed.answers([row("MCS", "160", "07/16 - 09/04", "0", "1", "Ramshorn Lake")], True), num="160"), "src": "gp"}
    a = landuse.answer({"src": "usfs-edw", "class": "trail"}, False, [pt], frozenset(HEBGEN), set(), Ctx())
    assert "hpbh" in a["u_note"].split(",") and "interim order" in landuse.rules()["notes"]["hpbh"]["text"]


def test_a_grey_public_road_of_the_map_stays_an_ordinary_street():
    a = _ans({"class": "minor", "name": "Pine Avenue"}, [_ev("ps", {}, own=False)])
    assert "u_mot" not in a and "u_note" not in a
    assert _ans({"class": "minor", "name": "Romsett Road"}, [_ev("ps", {}, own=True)])["u_note"].startswith("shown")


def test_rules_of_two_overlapping_districts_both_count():
    """A set has no order: which of two districts a rule saw changed from build to build (Black Mountain Trail, winter closure)."""
    rule = {"unit": "041554"}
    for a in ([("unit", "041554"), ("unit", "041555")], [("unit", "041555"), ("unit", "041554")]):
        assert landuse._match(rule, {"class": "trail"}, False, [], frozenset(a), set(), None)
    assert not landuse._match(rule, {"class": "trail"}, False, [], frozenset([("unit", "041555")]), set(), None)


def test_the_printed_line_stays_on_its_own_road():
    class C:
        recs = {"pr": [{"num": "1731"}], "rd": [{"num": "610"}, {"num": "1731"}]}
    line, rows = np.zeros(3, int), [{"class": "track"}]
    hit = {"pr": (np.zeros(3, int), np.array([20.0, 1, 1])), "rd": (np.array([0, 1, 0]), np.array([1.0, 1, 20]))}
    landuse._choose_printed(hit, C, line, rows)
    assert list(hit["pr"][0]) == [-1, 0, 0]                                   # 20 m off, another road right here: not this one's dates
    hit = {"pr": (np.zeros(1, int), np.array([20.0])), "rd": (np.array([1]), np.array([1.0]))}      # the same road past its last printed mile
    landuse._choose_printed(hit, C, line[:1], rows)
    assert list(hit["pr"][0]) == [-1]

    class D:                                                                  # Dog Tooth Rock Road: 3252 on the map, FS 3151 in the data
        recs = {"pr": [{"num": "3252", "own": True}], "rd": [{"num": "3151"}]}
    hit = {"pr": (np.zeros(2, int), np.array([12.0, 18.0])), "rd": (np.zeros(2, int), np.array([4.0, 4.0]))}
    landuse._choose_printed(hit, D, np.zeros(2, int), [{"class": "track", "ref": "FS 3151"}])
    assert list(hit["pr"][0]) == [0, -1] and list(hit["rd"][0]) == [-1, 0]
