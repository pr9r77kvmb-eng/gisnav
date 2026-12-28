"""Who may use a road or trail (decision 0065): the repairs of step 0 with the real records, calendars, stricter-of-two, rules."""
import json
import re

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString, box

from gisnav.land import agency, landuse, merge
from gisnav.land.common import TILE_ATTRS

DAY = {"27 Dec": "1227", "15 May": "0515", "1 Jul": "0701", "15 Oct": "1015"}


def on(cal: str, day: str) -> str:
    """The answer of a calendar on one day, as the phone works it out."""
    return landuse.WORD[int(landuse.parse(cal.split("@")[0])[landuse.DAY_NO[DAY.get(day, day)]])]


def _meta(tmp_path, name, rows, geoms):
    p = tmp_path / f"{name}.geojson"
    feats = [{"type": "Feature", "properties": r, "geometry": g.__geo_interface__} for r, g in zip(rows, geoms)]
    p.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    return {"path": str(p), "count": len(feats), "retrieved": "2026-12-27", "data_last_edit": None}


# ---------------------------------------------------------------- step 0, one test per error, with the real record
MC_CUE = {"trail_cn": "5109.005511", "bmp": 0, "trail_no": "1574", "trail_name": "MC CUE RIDGE", "trail_type": "TERRA",
          "trail_class": "N", "trail_surface": "N/A", "hiker_pedestrian_managed": "N/A", "pack_saddle_managed": "N/A",
          "bicycle_managed": "N/A", "motorcycle_managed": "N/A", "atv_managed": "N/A", "fourwd_managed": "N/A",
          "national_trail_designation": 0}   # Salish-Cascades: the pack said motor vehicles, horses and bicycles may go
GAME_CREEK = {"trail_cn": "5067.003281", "trail_no": "6048", "trail_name": "GAME CREEK", "terra_motorized": "N",
              "hiker_pedestrian_managed": "06/01-10/31", "hiker_pedestrian_accpt": "04/15-11/30", "hiker_pedestrian_restricted": "11/26-04/14 ",
              "pack_saddle_managed": "06/01-10/31", "pack_saddle_accpt": "04/15-11/30", "pack_saddle_restricted": "11/26-04/14 ",
              "bicycle_restricted": "01/01-12/31 ", "motorcycle_restricted": "11/26-04/14", "atv_restricted": "11/26-04/14",
              "fourwd_restricted": "11/26-04/14"}


def test_na_in_forest_trails_is_blank(tmp_path):
    m = _meta(tmp_path, "trails", [MC_CUE], [LineString([(-121, 47.5), (-121, 47.6)])])
    t = agency.normalise({"usfs-edw/trails": m})["trails"][0].iloc[0]
    assert all(pd.isna(t[c]) for c in ("foot", "horse", "bicycle", "motor")) and t["surface"] is None
    assert landuse.forest_trail_answers(MC_CUE) == {}
    assert agency.usfs_use(GAME_CREEK, "bicycle") == 0 and agency.usfs_use(GAME_CREEK, "pack_saddle") == 1


@pytest.mark.parametrize("use,want", [      # every spelling in the five packs' cached park trails
    ("Hiker/Pedestrian | Pack and Saddle", (1, 1, 0, 0)), ("Hike | PackOrSaddle", (1, 1, 0, 0)), ("Pack and Saddle", (None, 1, 0, 0)),
    ("Hiker/Pedestrian|Pack and Saddle|Bicycle", (1, 1, 1, 0)), ("Bike | Hike", (1, 0, 1, 0)), ("Hiker/Pedestrian", (1, 0, 0, 0)),
    ("Unknown", (None,) * 4), ("Public", (None,) * 4), (None, (None,) * 4), ("Motorized Watercraft", (None,) * 4),
    ("Non-Motorized", (None,) * 4), ("Foot/Bicycle/Motorized", (1, 0, 1, 1))])
def test_park_trail_uses(use, want):
    d = agency.nps_uses(use)
    assert (d["foot"], d["horse"], d["bicycle"], d["motor"]) == want


def test_unknown_and_na_are_blank_text():
    got = agency._s(pd.Series(["Unknown", "N/A", " ", None, "Native", "No Data"]))
    assert list(got.isna()) == [True, True, True, True, False, True] and got[4] == "Native"


def test_no_raw_na_is_written(tmp_path):
    """344 agency roads shipped access "<NA>": pandas' own empty value was written as a word."""
    g = gpd.GeoDataFrame({"id": ["a", "b"], "access": pd.Series([pd.NA, "closed"], dtype=object)},
                         geometry=[LineString([(0, 0), (1, 1)])] * 2, crs=4326)
    merge._write(g, tmp_path / "x.gpkg", "transportation")
    got = gpd.read_file(tmp_path / "x.gpkg")["access"]
    assert pd.isna(got[0]) and got[1] == "closed"
    assert merge.text(np.nan) is None and merge.text(pd.NaT) is None and merge.text(3) == "3"


def test_motor_vehicle_stays_on_roads():
    assert "motor_vehicle" in TILE_ATTRS["transportation"]


def test_state_and_tribal_land_are_not_open_to_the_public(tmp_path):
    base = {"OBJECTID": 1, "FeatClass": "Fee", "Own_Type": "STAT", "Own_Name": "SLB", "Mang_Type": "STAT", "Mang_Name": "SLB", "Des_Tp": "SOTH",
            "Unit_Nm": "State Lands 1111115894", "Pub_Access": "OA", "GAP_Sts": "3", "Src_Date": None, "Source_PAID": None, "State_Nm": "WY"}
    lake = {**base, "OBJECTID": 2, "Own_Type": "TRIB", "Own_Name": "TRIB", "Mang_Type": "TRIB", "Mang_Name": "TRIB", "Unit_Nm": "Bull Lake"}
    forest = {**base, "OBJECTID": 3, "Mang_Name": "USFS", "Mang_Type": "FED", "Unit_Nm": "Shoshone National Forest"}
    p = agency.normalise({"usgs-padus/areas": _meta(tmp_path, "areas", [base, lake, forest], [box(0, 0, 1, 1)] * 3)})["protected"][0]
    assert list(p["access"]) == ["ST", "TR", "OA"] and list(p["state"]) == ["WY"] * 3


def test_reservation_is_outline_and_land(tmp_path):
    m = _meta(tmp_path, "bia", [{"LARID": "LAR0208", "LARNAME": "Wind River"}], [box(-109, 43, -108, 44)])
    r = agency.normalise({"bia-lar/reservations": m})
    assert r["boundaries"][0].iloc[0]["class"] == "reservation" and r["boundaries"][0].iloc[0]["name"] == "Wind River Reservation"
    assert r["protected"][0].iloc[0]["access"] == "TR" and r["protected"][0].iloc[0]["feat_class"] == "reservation"


def test_cached_layer_without_a_wanted_field_is_seen(tmp_path):
    m = _meta(tmp_path, "l", [{"id": "1", "name": "x"}], [LineString([(0, 0), (1, 1)])])
    p, meta = tmp_path / "l.geojson", tmp_path / "l.meta.json"
    meta.write_text(json.dumps(m))
    assert agency.missing_fields(p, meta, ["id", "atv"]) == ["atv"]
    meta.write_text(json.dumps({**m, "out_fields": ["id", "atv"]}))      # asked for once: a layer without it is not asked again
    assert agency.missing_fields(p, meta, ["id", "atv"]) == []


# ---------------------------------------------------------------- calendars
def test_calendar_text_round_trip():
    for cal in ("y", "n", "y0501-1130,n", "n0101-0414,?0415-0506,y", "l1201-0430,y", "y0101-0330,y0716-0930,y1202-1231,n", "n0310-0630"):
        a = landuse.parse(cal)
        b = landuse.parse(landuse.render(a))
        assert [landuse.WORD[int(x)] for x in a] == [landuse.WORD[int(x)] for x in b], cal
    assert landuse.render(landuse.parse("n0310-0630")) == "n0310-0630"        # nothing said about the rest: not known
    assert landuse.render(np.full(366, landuse.SILENT)) == ""


@pytest.mark.parametrize("cal,first,last", [("y0501-1130,n", "0501", "1130"), ("y1015-1231,y0101-0301,n", "1015", "0301")])
def test_season_edges(cal, first, last):
    """The day before, the first, the last and the day after."""
    i, j = landuse.DAY_NO[first], landuse.DAY_NO[last]
    got = [on(cal, landuse.DAYS[k % 366]) for k in (i - 1, i, j, j + 1)]
    assert got == ["n", "y", "y", "n"]


SHADOW = {"id": "30340", "symbol": "2", **{f: "open" for f in ("passengervehicle", "highclearancevehicle", "atv", "motorcycle", "e_bike_class1")},
          **{f: "05/01-11/30" for f in ("passengervehicle_datesopen", "highclearancevehicle_datesopen", "fourwd_gt50_datesopen", "atv_datesopen",
                                        "motorcycle_datesopen", "e_bike_class1_dur")}}   # FS 30340, Jackson: closed on 27 December
CHAMOIS = {"id": "277.2A", "symbol": "4", "passengervehicle": "open", "passengervehicle_datesopen": "05/15-12/16", "atv": None, "atv_datesopen": None,
           "motorcycle_datesopen": " ", "e_bike_class1_dur": None}                           # Shoshone: highway legal vehicles only
R651 = {"id": "370651", "symbol": "11", **{f: "01/01-12/31" for f in ("fourwd_gt50_datesopen", "other_ohv_gt50_datesopen", "atv_datesopen",
                                                                       "motorcycle_datesopen", "e_bike_class1_dur")}}


@pytest.mark.parametrize("day,want", [("27 Dec", "n"), ("15 May", "y"), ("1 Jul", "y"), ("15 Oct", "y"), ("0430", "n"), ("0501", "y"),
                                      ("1130", "y"), ("1201", "n")])
def test_vehicle_map_dates(day, want):
    a = landuse.mvum_answers(SHADOW)
    assert on(a["car"], day) == on(a["atv"], day) == on(a["eb"], day) == want


def test_vehicle_map_blanks():
    a = landuse.mvum_answers(CHAMOIS)
    assert on(a["car"], "1 Jul") == "y" and on(a["car"], "27 Dec") == "n" and a["atv"] == a["mc"] == a["ohv"] == "n"
    assert "eb" not in a                                       # a whole forest leaves e-bikes blank: not known, neither yes nor no
    b = landuse.mvum_answers(R651)
    assert b["ohv"] == "y" and b["car"] == "?"            # "all non-highway legal vehicles": a licensed car is not settled


def test_special_designation_keeps_the_closed_months():
    a = landuse.mvum_answers({"symbol": "12", "fourwd_gt50_datesopen": "07/01-11/30", "atv_datesopen": "07/01-11/30"})
    assert a["car"] == "?0701-1130,n" and _ans({}, True, [_ev("mt", a)], JACKSON)["u_mot"] == "l0701-1130,n"


def test_forest_trail_seasons():
    a = landuse.forest_trail_answers(GAME_CREEK)
    assert [on(a["horse"], d) for d in ("27 Dec", "1 Jul", "1126", "1125", "0414", "0415")] == ["n", "y", "n", "y", "n", "y"]
    assert a["bike"] == "n" and all(on(a["mc"], d) == "n" for d in DAY)
    assert a["eb"] == "n"                                  # e-bikes are motor vehicles on forest land; this is not a motor trail
    b = landuse.forest_trail_answers({"hiker_pedestrian_managed": "05/01-10/31"})
    assert on(b["foot"], "1 Jul") == "y" and on(b["foot"], "27 Dec") == "?"      # not managed in winter is not forbidden


def test_osm_conditional():
    assert landuse.conditional("no @ (Dec 15-May 01)") == "n1215-0501" and landuse.conditional("no @ (Nov-Apr)") == "n1101-0430"
    assert landuse.conditional("no @ (snow)") is None


# ---------------------------------------------------------------- one line, several sources
class FakeCtx:
    region, metas, units, rules = "greater-yellowstone", {}, {}, landuse.rules()

    def has_map(self, unit):
        return unit != "011107"


def _ev(code, ans, **kw):
    return {"code": code, "ans": ans, "num": None, "names": [], "season": None, "facuse": None, "ref": "", **kw}


def _ctx(reg):
    c = FakeCtx()
    c.region, c.rules = reg, landuse.rules(reg)
    return c


def _ans(row, road, ev, areas, boxes=(), reg=None):
    return landuse.answer({"src": "geofabrik-osm", "class": "track" if road else "trail", **row}, road, ev, frozenset(areas), set(boxes), _ctx(reg) if reg else FakeCtx())


JACKSON = [("unit", "040304"), ("land", "USFS")]
YELL = [("park", "YELL"), ("land", "NPS")]
GRTE = [("park", "GRTE"), ("land", "NPS")]


def test_stricter_of_two_counts_and_both_are_named():
    a = _ans({}, True, [_ev("mv", landuse.mvum_answers(SHADOW)), _ev("cl", {u: "n" for u in landuse.MOTOR})], JACKSON)
    assert a["u_car"] == "n@cl!mv" and a["u_mot"] == "n"
    b = _ans({"osm_motor": "yes"}, True, [], JACKSON)
    assert "u_car" not in b and b["u_mot"] == "?" and "nomap" in b["u_note"]     # OSM may not open a forest road
    c = _ans({"access": "private"}, True, [_ev("mv", landuse.mvum_answers(SHADOW))], JACKSON)
    assert c["u_car"].startswith("n@os!mv")


def test_wilderness_has_no_motors_and_no_bicycles():
    ev = [_ev("ft", {"foot": "y", "horse": "y", "bike": "y", "atv": "y", "mc": "y"})]
    a = _ans({}, False, ev, [("unit", "041556"), ("land", "USFS"), ("wild", "usfs-edw/wilderness")])
    assert a["u_bike"].startswith("n@wa") and a["u_mc"] == "n@wa!ft" and "u_mot" not in a and a["u_horse"].endswith("@ft!tw")
    assert on(a["u_horse"], "1 Jul") == "y" and on(a["u_horse"], "27 Dec") == "?"       # winter closures whose lines are not shown


STOCK = """Artist Paint Pots Trail|Artist Point Trail|Artist Point-Point Sublime Trail|Avalanche Peak Trail|Beaver Ponds Trail|Bunsen Peak Trail|Clear Lake Trail|
Duck Lake Trail|Dunanda Falls Spur Trail|Elephant Back Trail|Fairy Falls Trail|Ferris Fork Spur Trail|Harlequin Lake Trail|Lava Creek Trail|Lost Lake Trail|
Monument Geyser Basin Trail|Natural Bridge Trail|North Rim Trail|South Rim Trail|Osprey Falls Trail|Pelican Creek Nature Trail|Purple Mountain Trail|
Seven Mile Hole Trail|Sheepeater Ski Trail|Shoshone Geyser Basin Trail|Storm Point Trail|Tower Falls Trail|Trout Lake Trail|Union Falls Overlook Trail|
North Fork Trail|Upper Terrace Loop Trail|Washburn Hot Springs Trail|West Thumb Overlook Loop Trail|Wraith Falls Trail"""


@pytest.mark.parametrize("name", [n.strip() for n in STOCK.split("|")])
def test_every_named_yellowstone_stock_closure_reads_no(name):
    a = _ans({}, False, [_ev("yt", {"foot": "y", "horse": "y", "bike": "n"}, names=[name])], YELL)
    assert a["u_horse"] == "n@yc!yt"                                         # the park's data says yes: named, not followed


def test_yellowstone_stock_season_and_bears():
    a = _ans({}, False, [_ev("yt", {"foot": "y", "horse": "y", "bike": "n"}, names=["Pelican Valley Trail"],
                             season="Pelican Valley BMA: Area is closed April 1 through July 3.")], YELL)
    assert [on(a["u_foot"], d) for d in ("0331", "0401", "0703", "0704")] == ["y", "n", "n", "y"]
    assert [on(a["u_horse"], d) for d in ("27 Dec", "15 May", "1 Jul", "0704", "15 Oct")] == ["y", "n", "n", "y", "y"]
    assert a["u_dog"] == "n@yd" and a["u_bike"].startswith("n") and "pelican" in a["u_note"]


def test_grand_teton_rules():
    a = _ans({}, False, [_ev("nt", {"foot": "y", "horse": "y", "bike": "n"}, names=["Surprise/Ampitheater Lakes Trail"])], GRTE)
    assert a["u_horse"] == "n@gc!nt" and a["u_dog"] == "n@gc" and a["u_bike"].startswith("n")
    b = _ans({}, False, [_ev("nt", {"foot": "y", "horse": "y", "bike": "n"}, names=["Valley Trail"])], GRTE)
    assert b["u_horse"] == "y@nt"
    r = _ans({"class": "secondary", "name": "Teton Park Road"}, True, [], GRTE, [(-110.76, 43.6925, -110.58, 43.848)])
    assert [on(r["u_car"], d) for d in ("27 Dec", "0430", "0501", "1031", "1101")] == ["n", "n", "y", "y", "n"] and r["u_park"] == "park"


def test_highway_gets_no_vehicle_rows_from_a_neighbour():
    assert _ans({"class": "primary", "name": "US 26"}, True, [], JACKSON) == {}


# ---------------------------------------------------------------- the rule file
def test_rule_file_is_complete():
    r = landuse.rules()
    for c, s in r["sources"].items():
        assert s["name"] and ("data" in s or s["date"]), c
    for x in r["rules"]:
        assert x["src"] in r["sources"] and set(x["use"]) <= set(landuse.USES), x
        assert all(isinstance(k, str) for k in x) and x["line"] in ("any", "road", "trail"), x     # YAML reads "on:" as true
        for cal in x["use"].values():
            landuse.parse(str(cal))
        assert x.get("note") is None or x["note"] in r["notes"], x
        for p in x.get("names", []):
            re.compile(p)
    for u in r["units"].values():
        assert re.fullmatch(r"\d{3}-\d{3}-\d{4}", u["phone"]) and all(n in r["notes"] for n in u.get("note", []))


def test_parking_never_promises_a_distance():
    text = json.dumps(landuse.rules()["parking"])
    assert not re.search(r"\b(30|300|100)\s*(ft|feet|')", text)


def test_winter_zones_of_the_conservation_district_are_nowhere():
    """Owner item 79, final: in no pack, tile, test file or picture."""
    from gisnav import paths
    for f in ("src/gisnav/config/land.yaml", "src/gisnav/config/landuse.yaml", "src/gisnav/land/landuse.py", "src/gisnav/land/agency.py"):
        assert not re.search(r"tcd|teton conservation|tetonconservation", (paths.REPO / f).read_text(encoding="utf-8"), re.I), f


# ---------------------------------------------------------------- lines are cut where the answer changes
def test_line_is_cut_at_the_wilderness_edge(tmp_path):
    line = LineString([(-110.0, 43.0), (-109.95, 43.0)])            # 4 km; the east half is wilderness
    metas = {"usfs-edw/trails": _meta(tmp_path, "trails", [{"trail_cn": "1", "trail_no": "7", "trail_name": "X", "motorcycle_accpt": "01/01-12/31",
                                                           "bicycle_accpt": "01/01-12/31", "hiker_pedestrian_accpt": "01/01-12/31"}], [line]),
             "usfs-edw/wilderness": _meta(tmp_path, "wild", [{"wildernessid": 1}], [box(-109.975, 42.9, -109.9, 43.1)])}
    g = gpd.GeoDataFrame([{"id": "osm-w1", "src": "geofabrik-osm", "class": "trail", "subclass": "path", "name": None, "foot": pd.NA, "horse": pd.NA,
                           "bicycle": pd.NA, "motor": pd.NA, "geometry": line}], crs=4326)
    layers = {"trails": g}
    landuse.apply(layers, landuse.Context(metas, None, "greater-yellowstone"), log=lambda *_: None)
    t = layers["trails"].sort_values("id")
    assert list(t["id"]) == ["osm-w1", "osm-w1~2"] and list(t["motor"]) == [1, 0] and list(t["bicycle"]) == [1, 0] and list(t["foot"]) == [1, 1]
    km = t.to_crs(5070).length / 1000
    assert abs(km.sum() - g.to_crs(5070).length.sum() / 1000) < 0.001 and abs(km.iloc[1] - 2.01) < 0.05


def test_a_rule_for_a_refuge_holds_on_land_recorded_as_property_only():
    """Most refuges stand in the record of public land as owned land without a designation: `fee: true` reaches them, and only then."""
    line = LineString([(-81.35, 26.17), (-81.34, 26.17)])
    land = gpd.GeoDataFrame([{"feat_class": "fee", "manager": "FWS", "name": "Florida Panther National Wildlife Refuge",
                              "geometry": box(-81.40, 26.15, -81.30, 26.20)}], crs=4326)
    ctx = landuse.Context({}, land, "south-florida")
    pats = {r["area"]: r.get("fee") for r in ctx.rules["rules"] if r.get("area")}
    assert pats["^Florida Panther National"] and ("area", "^Florida Panther National") in ctx.area_keys
    assert not any(k == "area" for k, _ in landuse.Context({}, land.assign(name="Scab Creek Wilderness Study Area"), "greater-yellowstone").area_keys)
    row = {"id": "osm-w1", "src": "geofabrik-osm", "class": "trail", "subclass": "path", "name": None, "foot": pd.NA, "horse": pd.NA,
           "bicycle": pd.NA, "motor": pd.NA, "geometry": line}
    layers = {"trails": gpd.GeoDataFrame([row], crs=4326)}
    landuse.apply(layers, ctx, log=lambda *_: None)
    assert layers["trails"]["u_dog"].iloc[0].startswith("n@") and layers["trails"]["u_mc"].iloc[0].startswith("n@")


def test_line_colour_says_smaller_vehicles_only_and_names_a_source_that_ends():
    a = _ans({}, True, [_ev("mt", {"car": "n", "atv": "y0701-1130,n"})], JACKSON)
    assert a["u_mot"] == "l0701-1130,n"
    ends = {c for c, s in landuse.rules()["sources"].items() if s.get("end")}
    cell = {u: landuse._Cell() for u in landuse.USES}
    src = sorted(ends)[0]
    cell["car"].add(src, "n1101-0430,y")
    assert landuse._motor(cell, landuse.rules()) == f"n1101-0430,y@{src}"


def test_notes_name_a_source_that_exists():
    r = landuse.rules()
    for k, v in r["notes"].items():
        if isinstance(v, dict):
            assert v["src"] == "unit" or v["src"] in r["sources"], k
    for k, v in r["units"].items():
        assert "src" not in v or v["src"] in r["sources"], k
        if any(isinstance(r["notes"][n], dict) and r["notes"][n]["src"] == "unit" for n in v.get("note", [])):
            assert "src" in v, k


def test_a_forest_road_of_a_district_without_vehicle_map_data_is_grey_and_says_why():
    """Horse Butte Road, FS 610, Hebgen Lake (mock E): in the road list, in no vehicle map data."""
    a = _ans({"class": "minor", "name": "Horse Butte Road"}, True, [_ev("rd", {}, num="610")], [("unit", "011107"), ("land", "USFS")])
    assert a["u_mot"] == "?" and "u_car" not in a and a["u_note"].startswith("nodata") and a["u_foot"] == "y@fr" and a["u_park"] == "fs"
    b = _ans({"class": "minor"}, True, [_ev("rd", {}, num="1")], JACKSON)
    assert b["u_note"].startswith("nomap")


def test_walkers_and_riders_on_a_forest_road_until_an_order_says_no():
    a = _ans({}, True, [_ev("mv", {"car": "n1201-0430,y"})], JACKSON)
    assert a["u_foot"] == a["u_horse"] == a["u_bike"] == "y0501-1130@fr!jw"
    assert _ans({}, True, [_ev("mv", {"car": "y"})], [*JACKSON, ("wild", "x")])["u_bike"].startswith("n@wa")
    assert "u_foot" not in _ans({}, True, [], [("land", "BLM")])


def test_campground_roads_close_when_the_printed_shoshone_map_says_so():
    """Fox Creek loop A, 126.1A: data 1 May to 31 Oct, printed 2025 map 15 Jun to 15 Sep. Crazy Creek 129: Memorial Day to Labor Day."""
    sho = [("unit", "021401"), ("land", "USFS")]
    a = _ans({}, True, [_ev("mv", {"car": "y0501-1031,n"}, num="126.1A")], sho)
    assert a["u_car"] == "y0615-0915,n@mv!sp"
    assert _ans({}, True, [_ev("mv", {"car": "y"}, num="129")], sho)["u_car"].split("@")[0] == "n0908-0524,y0531-0901"
    assert _ans({}, True, [_ev("mv", {"car": "y"}, num="129")], JACKSON)["u_car"] == "y@mv"        # another forest's 129


def test_dates_the_card_needs_are_in_the_shoshone_transcription():
    r = [x for x in landuse.rules()["rules"] if x["src"] == "sp"]
    nums = [n for x in r for n in x["nums"]]
    assert len(nums) == len(set(nums)) == 32 and all(isinstance(n, str) for n in nums)


def test_short_pieces_join_their_neighbour_but_not_inside_a_wilderness():
    import numpy as np
    k = np.array([0] * 10 + [1] * 2 + [0] * 10 + [2] * 2)
    assert list(landuse._smooth(k, 12.0)) == [0] * 24
    assert list(landuse._smooth(k, 12.0, frozenset({2}))) == [0] * 22 + [2] * 2


def test_a_closed_spur_does_not_close_the_road_it_leaves():
    """Madison Arm Road, FS 291, Hebgen Lake: Pond Road, closed, touches it (both within a metre of the line)."""
    import numpy as np

    class C:
        recs = {"rd": [{"num": "291"}], "cl": [{"num": "1736"}]}
    line = np.zeros(4, int)
    hit = {"rd": (np.zeros(4, int), np.array([1.0, 1, 1, 9])), "cl": (np.array([-1, 0, 0, 0]), np.array([0, 1.0, 1, 1]))}
    landuse._choose(hit, C, line, [{"ref": "FS 291", "class": "minor"}], True)
    assert list(hit["cl"][0]) == [-1] * 4 and list(hit["rd"][0]) == [0] * 4
    hit = {"rd": (np.zeros(4, int), np.full(4, 18.0)), "cl": (np.zeros(4, int), np.ones(4))}      # 2071B: the line runs on the closed spur
    landuse._choose(hit, C, line, [{"ref": "FS 291", "class": "minor"}], True)
    assert list(hit["rd"][0]) == [-1] * 4 and list(hit["cl"][0]) == [0] * 4
    hit = {"rd": (np.zeros(4, int), np.array([1.0, 1, 1, 9])), "cl": (np.array([-1, 0, 0, 0]), np.array([0, 1.0, 9, 1]))}
    landuse._choose(hit, C, line, [{"class": "track"}], True)                # no number: even at 1 m (the closed one counts), then by distance
    assert list(hit["cl"][0]) == [-1, 0, -1, 0] and list(hit["rd"][0]) == [0, -1, 0, -1]


def test_grand_teton_closures_of_2027_and_motor_trails_in_winter_districts():
    """The park's trail conditions page, last updated 10 Nov 2026; Forest Service order 04-03-24-205."""
    grte = [("park", "GRTE"), ("land", "NPS")]
    a = _ans({"name": "Taggart Lake Trail"}, False, [_ev("nt", {"foot": "y", "horse": "y"})], grte)
    assert [on(a["u_foot"], d) for d in ("0430", "0501", "1115", "1116")] == ["y", "n", "n", "y"] and a["u_foot"].endswith("!nt")
    assert _ans({"name": "Taggart Lake Loop Trail"}, False, [_ev("nt", {"foot": "y"})], grte)["u_foot"] == "y@nt"
    assert _ans({"name": "Death Canyon Trailhead Spur"}, False, [_ev("nt", {"foot": "y"})], grte)["u_foot"] == "n@gd!nt"
    assert _ans({}, False, [_ev("mt", {"mc": "y", "car": "n"})], JACKSON)["u_mc"].startswith("y0501-1130@mt")
    assert _ans({}, True, [_ev("mv", {"car": "y", "mc": "y"})], JACKSON)["u_mc"] == "y@mv"


def test_a_record_counts_only_when_it_runs_with_the_line():
    """Wyoming 296: a closed side road at 90 degrees, 0 m away, must not close the highway; a parallel record 10 m off counts."""
    import numpy as np
    import shapely

    class C:
        tree, of, head, recs = {}, {}, {}, {"cl": [{"ref": "side", "names": []}, {"ref": "own", "names": []}]}
    lines = shapely.linestrings([[(100, 0), (100, 200)], [(150, 10), (300, 10)]])
    pieces, C.of["cl"] = landuse._short(lines)
    C.tree["cl"] = shapely.STRtree(pieces)
    e = shapely.get_coordinates(pieces).reshape(-1, 4)
    C.head["cl"] = np.arctan2(e[:, 3] - e[:, 1], e[:, 2] - e[:, 0])
    xy = np.c_[np.arange(0, 301, 12.0), np.zeros(26)]
    part = np.zeros(26, int)
    idx, dist = landuse._hits(C, "cl", shapely.points(xy), part, landuse._heading(xy, part))
    assert set(idx[:9]) == {-1} and 0 not in idx and set(idx[13:]) == {1} and dist[20] == 10


def test_highways_take_no_forest_road_and_no_road_is_closed_while_cars_are_not_known():
    import numpy as np

    class C:
        recs = {"mv": [{"num": "1"}], "cl": [{"num": "296.2J1"}]}
    hit = {"mv": (np.zeros(4, int), np.ones(4)), "cl": (np.zeros(4, int), np.ones(4))}
    landuse._choose(hit, C, np.array([0, 0, 1, 1]), [{"ref": "WY 296", "class": "secondary"}, {"ref": "FS 1", "class": "secondary"}], True)
    assert list(hit["cl"][0][:2]) == list(hit["mv"][0][:2]) == [-1, -1] and list(hit["mv"][0][2:]) == [0, 0]
    a = _ans({"class": "track", "name": "Some Road"}, True, [], [("park", "GRTE"), ("land", "NPS")])
    assert a["u_mot"] == "?" and a["u_atv"].startswith("n")
    a = _ans({"class": "track", "name": "R.K.O. Road"}, True, [], [("park", "GRTE"), ("land", "NPS")])
    assert a["u_mot"] == "?" and "posted" in a["u_note"]


def test_a_motorcycle_with_plates_follows_the_cars():
    a = _ans({}, True, [_ev("mv", {"car": "y0501-1130,n", "atv": "n", "mc": "n", "ohv": "n"})], JACKSON)
    assert a["u_mc"] == "n1201-0430,y@mv" and a["u_atv"] == "n@mv" and "plates" in a["u_note"]
    assert _ans({}, True, [_ev("mv", {"car": "n", "mc": "n"})], JACKSON)["u_mc"] == "n@mv"
    assert _ans({"osm_mc": "no"}, True, [_ev("mv", {"car": "y", "mc": "n"})], JACKSON)["u_mc"].startswith("n@")


# ------------------------------------------------------------------------------------------------ BLM routes, more regions
def _blm(**k):
    return landuse.blm_answers({"PLAN_OHV_ROUTE_DSGNTN": "Limited", "PLAN_MODE_TRNSPRT": "Motorized", "OHV_ROUTE_DSGNTN_LIM": "Limited by Type of Vehicle", **k})


def test_blm_route_answers():
    a = landuse.blm_answers({"PLAN_OHV_ROUTE_DSGNTN": "Open", "PLAN_MODE_TRNSPRT": "Motorized", "PLAN_ALLOW_MODE_TRNSPRT": "UNK"})
    assert {a[u] for u in landuse.MOTOR} == {"y"} == {a["eb"]} and "foot" not in a and "horse" not in a       # silent about walkers: not known
    single = _blm(PLAN_ALLOW_MODE_TRNSPRT="ALL_MOTO_VEH", OHV_DSGNTN_LIM_EXPLAIN="Limited to TransSingleTrack")
    assert (single["mc"], single["car"], single["atv"]) == ("y", "n", "n")
    wide = _blm(PLAN_ALLOW_MODE_TRNSPRT="MTC_ATV_UTV_SHARED", OHV_DSGNTN_LIM_EXPLAIN="Limited to 66 inches")
    assert (wide["car"], wide["ohv"], wide["atv"], wide["mc"]) == ("n", "?", "y", "y")
    season = _blm(PLAN_ALLOW_MODE_TRNSPRT="ALL_MOTO_VEH", OHV_ROUTE_DSGNTN_LIM="Limited by Season", OHV_DSGNTN_LIM_EXPLAIN="Open from September 1-January 31. Closed from February 1- August 31.")
    assert season["car"] == "y0901-0131,n"
    hike = landuse.blm_answers({"PLAN_OHV_ROUTE_DSGNTN": "Closed", "PLAN_MODE_TRNSPRT": "Non-Motorized", "PLAN_ALLOW_MODE_TRNSPRT": "BIKE_HIK_ONLY"})
    assert (hike["car"], hike["mc"], hike["bike"], hike["foot"], hike["horse"], hike["eb"]) == ("n", "n", "y", "y", "n", "?")


@pytest.mark.parametrize("row", [
    {"PLAN_ALLOW_MODE_TRNSPRT": "ALL_MOTO_VEH", "OHV_DSGNTN_LIM_EXPLAIN": "Limited to UserAdmin, UserRanch", "OHV_ROUTE_DSGNTN_LIM": "Limited by Other"},
    {"PLAN_OHV_ROUTE_DSGNTN": "Open", "PLAN_ALLOW_MODE_TRNSPRT": "UNK", "PLAN_ACCESS_RSTRCT": "AUTHORIZED/PERMITTED USER ONLY"}])
def test_a_blm_road_of_the_office_or_the_rancher_is_closed(row):
    a = _blm(**row)
    assert {a[u] for u in landuse.MOTOR} == {"n"}


@pytest.mark.parametrize("lim", ["Limited by Other", "Limited by Type of Vehicle", None])
def test_a_blm_limit_without_words_is_never_a_yes(lim):
    a = _blm(PLAN_ALLOW_MODE_TRNSPRT="ALL_MOTO_VEH", OHV_ROUTE_DSGNTN_LIM=lim)
    assert {a[u] for u in landuse.MOTOR} == {"?"}


def test_blm_routes_end_where_blm_land_ends():
    ev = [_ev("bl", {u: "y" for u in landuse.MOTOR})]
    on = _ans({}, True, ev, [("land", "BLM")])
    assert on["u_car"] == "y@bl" and "u_park" not in on      # the first region has no parking text for BLM land
    for areas in ([("land", "NPS"), ("park", "ARCH")], [("tribe", "LAR0052")], [("land", "USFS")]):
        assert "u_car" not in _ans({}, True, ev, areas)
    assert _ans({}, True, ev, [("land", "BLM"), ("wild", "x")])["u_car"].startswith("n@")


OWN = sorted(f.stem.split("-", 1)[1] for f in landuse.RULES_PATH.parent.glob("landuse-*.yaml"))


@pytest.mark.parametrize("reg", OWN)
def test_the_rules_of_a_region_name_sources_notes_and_days_that_exist(reg):
    r = landuse.rules(reg)
    for x in r["rules"]:
        assert isinstance(x["src"], str) and x["src"] in r["sources"], x
        assert not x.get("note") or x["note"] in r["notes"], x
        assert set(x["use"]) <= set(landuse.USES), x
        for cal in x["use"].values():
            landuse.parse(str(cal))
        for p in [*x.get("names", []), *([x["area"]] if "area" in x else [])]:
            re.compile(p)
    for n, t in r["notes"].items():
        assert isinstance(t, str) or t["src"] == "unit" or t["src"] in r["sources"], n
    for u, x in r["units"].items():
        assert not x.get("phone") or re.fullmatch(r"\d{3}-\d{3}-\d{4}", x["phone"]), u
        assert set(x.get("note", [])) | ({x["nolist"]} if "nolist" in x else set()) <= set(r["notes"]), u
    assert set(r["offroad_only"]) <= set(r["sources"])
    for k, p in r["parking"].items():
        assert not re.search(r"\b(30|300) f", str(p)), k       # the owner's brief: no such promise for the roadside


def test_everything_inside_a_fire_closure_is_closed_but_private_land_is_not():
    """Roads the order's list did not match by number read "yes" in Salish-Cascades 0.1.12: the outline decides now."""
    area, sc = [("closed", "fs-little-giant"), ("unit", "061707")], "salish-cascades"
    a = _ans({}, True, [], [*area, ("land", "USFS")], reg=sc)
    assert a["u_car"].startswith("n1101-0430@ulg") and a["u_foot"].startswith("n1101-0430@ulg") and "u_lgall" in a["u_note"]
    b = _ans({}, True, [_ev("mv", landuse.mvum_answers(SHADOW))], area, reg=sc)            # a forest road through land of someone else
    assert all(b[u].startswith("n1101-0430") and "ulg" in b[u].split("@")[1] for u in ("u_foot", "u_car"))
    assert "ulg" not in str(_ans({}, True, [], [*area, ("land", "PRIV")], reg=sc))
    assert "ulg" not in str(_ans({}, True, [], [("unit", "061707"), ("land", "USFS")], reg=sc))


def test_a_road_on_the_edge_of_a_fire_closure_is_not_in_it():
    """Road 4930 and Rachel Lake Trail bound the Three Queens closure and stay open; the corridors 60 m wide are taken whole."""
    r = {x["within"]: x.get("inset") for g in OWN for x in landuse.rules(g)["rules"] if "within" in x}
    assert r == {"fs-little-giant": True, "fs-three-queens": True, "fs-copper-creek": None, "fs-dragon-bravo": None}


@pytest.mark.parametrize("num,road,at", [("6300", True, (-120.75, 47.882)), ("6200", True, (-120.72, 47.906)), ("6208", True, (-120.669, 47.886)),
                                         ("1511", False, (-120.839, 48.12)), ("1453", False, (-120.75, 48.09)), ("2451000", True, (-123.335, 47.51)),
                                         ("1329", False, (-121.202, 47.487)), ("2000", False, (-121.32, 47.472)), ("2000", False, (-121.216, 47.500))])
def test_what_an_order_closes_on_the_edge_of_its_outline(num, road, at):
    """These run along the outline, through a hole of it or just outside; the order's own list of lines or its text closes them."""
    r = landuse.rules("salish-cascades")
    box = [tuple(x["box"]) for x in r["rules"] if "box" in x and num in x.get("nums", []) and x["box"][0] < at[0] < x["box"][2] and x["box"][1] < at[1] < x["box"][3]]
    assert len(box) == 1
    a = _ans({"ref": f"FS {num}"}, road, [], [("land", "USFS")], boxes=box, reg="salish-cascades")
    assert re.match(r"n(1101|0708)-0430@(ulg|utq|uyb)", a["u_foot"])


# ------------------------------------------------------------------------------------------------ Canyon Country
CC = "canyon-country"


def test_a_way_on_tribal_land_needs_the_tribes_permit_but_a_park_there_has_its_own_rules():
    a = _ans({"foot": "designated"}, False, [], [("tribe", "LAR0052")], reg=CC)
    assert a["u_foot"].startswith("n@unr") and "tnavajo" in a["u_note"] and a["u_unit"] == "LAR0052"
    b = _ans({"name": "White House Trail"}, False, [], [("tribe", "LAR0052"), ("park", "CACH"), ("land", "NPS")], reg=CC)
    assert b["u_foot"].startswith("y") and "tnavajo" not in b["u_note"] and b["u_unit"] == "CACH"
    c = _ans({}, True, [], [("tribe", "LAR0237")], reg=CC)              # no rule found: not known, never open
    assert c["u_mot"] == "?" and "task" in c["u_note"]


def test_a_blm_office_with_large_open_areas_has_its_own_words():
    f = lambda o: _ans({}, True, [], [("blm", o), ("land", "BLM")], reg=CC)["u_note"].split(",")      # noqa: E731
    assert f("blm-Fillmore Field Office")[0] == "bopen" and f("blm-Moab Field Office")[0] == "blm"


def test_a_park_rule_on_off_road_vehicles_does_not_close_the_road_to_a_licensed_motorcycle():
    a = _ans({"name": "Cottonwood Wash Road"}, True, [], [("park", "CARE"), ("land", "NPS")], reg=CC)
    assert not a.get("u_mc", "").startswith("n") and a["u_mot"] != "n"


def test_moab_trails_for_walkers_and_for_bicycles():
    moab = [("blm", "blm-Moab Field Office"), ("land", "BLM")]
    a = _ans({"name": "Corona Arch Trail", "bicycle": "yes"}, False, [], moab, reg=CC)
    assert a["u_foot"].startswith("y") and a["u_bike"].startswith("n") and "brope" in a["u_note"]
    b = _ans({"name": "Captain Ahab"}, False, [], moab, reg=CC)
    assert b["u_eb"].startswith("y") and b["u_e2"].startswith("n")


def test_a_repaired_outline_that_becomes_a_collection_keeps_its_land():
    """Olympic National Park: the outline crosses itself, and its repair is a collection of a multipolygon and a line (#1177)."""
    from shapely.geometry import GeometryCollection, LineString, MultiPolygon, box
    q = GeometryCollection([MultiPolygon([box(0, 0, 10, 10), box(20, 0, 30, 10)]), LineString([(0, 0), (-5, 0)])])
    assert sum(p.area for p in landuse._pieces(q)) == 200
