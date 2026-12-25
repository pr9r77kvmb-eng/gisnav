"""Light list (decision 0057, #1078 plan step 4): two parses agree, lights match one to one, what is drawn."""
import json

import geopandas as gpd
import pytest
import shapely

from gisnav import paths, staged, style
from gisnav.marine import lightlist as L

CRS = "+proj=aea +lat_1=21.5 +lat_2=26.5 +lat_0=24 +lon_0=-77 +datum=WGS84 +units=m"
PDF = paths.raw(L.SOURCE_ID) / L.PDF
needs_pdf = pytest.mark.skipif(not PDF.exists(), reason="Pub. 110 not on this machine")


@pytest.mark.parametrize("ch,want", [
    ("Fl.(2)W.", ("Fl", "(2)", "W", "")), ("2F.R.(vert.)", ("F", "", "R", "2")), ("Al.Fl.W.G.", ("Al.Fl", "", "WG", "")),
    ("Mo.(B)R.", ("Mo", "(B)", "R", "")), ("L.Fl.W.", ("LFl", "", "W", ""))])
def test_characteristic(ch, want):
    c = L.characteristic(ch)
    assert (c["kind"], c["group"], c["colours"], c["mult"]) == want


def test_structure_height_reads_plainly():
    assert L.structure("White metal tower, on piles; 36.") == "White metal tower, on piles, 36 ft tall"
    assert L.structure("Dolphin, green square daymark.") == "Dolphin, green square daymark"


def entry(no, name, lat, lon, char="Fl.W.", period=4.0, remarks="", intl=""):
    return {"no": no, "intl": intl, "raw_name": name, "lat": lat, "lon": lon, "char": char, "period": period, "height_ft": 26.0,
            "height_m": 8.0, "range_nm": 5.0, "structure": "", "remarks": remarks}


def osm(rows):
    g = gpd.GeoDataFrame([{**L.osm_aid(t), "osm_id": i} for i, t, _, _ in rows], geometry=[shapely.Point(x, y) for _, _, x, y in rows], crs=4326)
    return g


ENC = gpd.GeoDataFrame({"no": [""], "name": ["Gun Cay Light"], "intl": [""], "kind": ["Fl"], "colours": ["W"], "period": [10.0],
                        "label": ["Fl W 10s"]}, geometry=[shapely.Point(-79.2986, 25.5727)], crs=4326)


def test_combine():
    rows = L.finish([
        entry("1", "-Gun Cay", 25.5717, -79.2967, period=10.0),                                     # on the chart
        entry("2", "-Town Range, front", 25.0, -77.0), entry("3", "--Rear, 400 meters 090° from front", 25.0, -76.9967),
        entry("4", "-Dark Rock", 24.0, -77.0, remarks="Temporarily extinguished 1998."),
        entry("5", "-Porgee Rocks", 25.0617, -77.2467, period=3.0),
    ])
    assert rows[2]["name"] == "Town Range, rear, 400 meters 090° from front"
    light = {"seamark:type": "light_minor", "seamark:light:character": "Fl", "seamark:light:colour": "white"}
    o = osm([("a", {**light, "seamark:name": "Porgee Rocks Lighthouse", "seamark:light:period": "3"}, -77.2470, 25.0620),
             ("b", {**light, "seamark:name": "Dark Rock"}, -77.001, 24.0),
             ("c", {"seamark:type": "beacon_lateral", "seamark:beacon_lateral:colour": "red"}, -78.0, 24.0),
             ("d", {"seamark:type": "buoy_safe_water", "seamark:buoy_safe_water:colour": "red;white", "seamark:light:character": "Fl",
                    "seamark:light:colour": "white", "seamark:light:period": "2"}, -78.6, 26.5)])
    g, rep = L.combine(rows, ENC, o, CRS, "2026-11-29")
    assert (rep["on_chart"], rep["from_list"], rep["extinguished"], rep["at_osm_position"]) == (1, 3, 1, 1)
    by = g.set_index(g["osm_id"].fillna(g["no"]))
    assert by.loc["a", "geometry"].x == -77.2470 and by.loc["a", "label"].startswith("Fl W 3s") and by.loc["a", "pa"] == 0
    assert "b" not in by.index                                  # OSM still has a light the list says is out
    assert by.loc["2", "pa"] == 1
    assert by.loc["3", "geometry"].x == pytest.approx(-77.0 + 400 / (111320 * .9063), abs=1e-5)       # in line, 400 m off
    assert by.loc["c", "aid"] == "beacon" and by.loc["d", "aid"] == "buoy" and by.loc["d", "label"] == "Fl W 2s"


def test_two_lights_with_different_numbers_never_match():
    a = L.combine(L.finish([entry("7", "-Pier, head", 25.0, -77.0, intl="J 1")]), ENC.iloc[:0],
                  osm([("p", {"seamark:type": "light_minor", "seamark:light:character": "Fl", "seamark:light:colour": "white",
                              "seamark:light:reference": "J 2"}, -77.0, 25.0)]), CRS)[1]
    assert a["at_osm_position"] == 0


def test_cardinal_without_quadrant_is_not_drawn():
    assert L.osm_aid({"seamark:type": "beacon_cardinal"}) is None


@needs_pdf
def test_parses_agree_and_ranges_are_whole():
    entries, diff = L.read_list("bahamas")
    assert diff == [] and len(entries) == 201 and sum(e["extinguished"] for e in entries) == 39
    fronts = [e for e in entries if e["name"].endswith("Range, front")]
    assert len(fronts) == 8
    for f in fronts:                                             # the rear light follows, under the same name
        r = entries[entries.index(f) + 1]
        assert r["name"].startswith(f["name"][:-len(", front")] + ", rear"), (f["name"], r["name"])


def test_style_and_ship(tmp_path, monkeypatch):
    st = style.compose("x", "day", {L.LAYER: {"vector_layers": [L.SOURCE_LAYER]}})
    ids = {x["id"] for x in st["layers"]}
    assert {"marine-list-lights", "marine-list-lights-label", "marine-list-aids"} <= ids
    assert "Pub. 110" in json.dumps(st["sources"][L.LAYER])
    monkeypatch.setattr(paths, "DATA", tmp_path / "data")
    f = paths.work("r", L.LAYER) / f"{L.LAYER}.pmtiles"
    f.write_bytes(b"1")
    pack = tmp_path / "pack"
    assert staged.ship("r", pack) == [L.LAYER] and (pack / "tiles" / f.name).read_bytes() == b"1"
    f.unlink()
    assert staged.ship("r", pack) == [] and not (pack / "tiles" / f.name).exists()
