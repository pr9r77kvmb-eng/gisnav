"""OSM hazards in the marine group (decision 0038, decision 3): tag mapping, parsing, ENC-first dedupe by distance,
tiles, manifest entries, style. Synthetic data only."""
import json
import math
import shutil

import geopandas as gpd
import jsonschema
import pyogrio
import pytest
import shapely

from gisnav import paths
from gisnav.marine import icons
from gisnav.marine import osm as O
from gisnav.marine import style as MS

LAT = 26.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(LAT))      # about 100,055 m at 26 N


def _enc(rows):
    """ENC hazards as enc_hazards() returns them: (cls, geometry)."""
    return gpd.GeoDataFrame({"cls": [c for c, _ in rows], "lnam": [f"L{i}" for i in range(len(rows))],
                             "cell": ["US5BS00X"] * len(rows)}, geometry=[g for _, g in rows], crs=4326)


def _osm(rows):
    return gpd.GeoDataFrame({"osm_id": [f"osm-n{i}" for i in range(len(rows))], "kind": [k for k, _ in rows]},
                            geometry=[g for _, g in rows], crs=4326)


def _east(m, lon=-77.0, lat=LAT):
    return shapely.Point(lon + m / M_PER_DEG_LON, lat)


# --- tag mapping -------------------------------------------------------------------------------------------------

def test_wreck_tags_map_to_the_enc_icons():
    c = O.classify
    assert c({"seamark:type": "wreck"})["icon"] == "marine-wreck-dangerous"
    assert c({"seamark:type": "wreck", "seamark:wreck:category": "non-dangerous"})["icon"] == \
        "marine-wreck-nondangerous"
    assert c({"seamark:type": "wreck", "seamark:wreck:category": "hull_showing"})["icon"] == "marine-wreck-showing"
    assert c({"seamark:type": "wreck", "seamark:wreck:water_level": "partly_submerged"})["icon"] == \
        "marine-wreck-showing"
    # historic=wreck visibility tags when the seamark water level is absent
    r = c({"seamark:type": "wreck", "wreck:visible_at_low_tide": "yes", "wreck:visible_at_high_tide": "no"})
    assert r["watlev"] == 4 and r["icon"] == "marine-wreck-dangerous"
    assert c({"seamark:type": "wreck", "wreck:visible": "yes"})["icon"] == "marine-wreck-showing"
    assert c({"seamark:type": "wreck", "wreck:visible_at_low_tide": "no",
              "wreck:visible_at_high_tide": "no"})["watlev"] == 3
    r = c({"seamark:type": "wreck", "seamark:wreck:value_of_sounding": "3.6", "name": "BBC Wreck"})
    assert r["valsou_m"] == 3.6 and r["valsou_ft"] == 12 and r["label"] == "12" and r["name"] == "BBC Wreck"


def test_rock_tags_map_to_the_enc_icons_and_dry_rocks_are_left_to_the_coastline():
    c = O.classify
    assert c({"seamark:type": "rock"})["icon"] == "marine-rock-submerged"
    assert c({"seamark:type": "rock", "seamark:rock:water_level": "covers"})["icon"] == "marine-rock-covers"
    assert c({"seamark:type": "rock", "seamark:rock:water_level": "awash"})["icon"] == "marine-rock-awash"
    assert c({"seamark:type": "rock", "seamark:rock:water_level": "dry"}) is None
    assert c({"seamark:type": "rock", "seamark:rock:water_level": "partly_submerged"}) is None
    assert c({"seamark:type": "rock", "natural": "coastline"}) is None


def test_reefs_and_other_tags():
    r = O.classify({"natural": "reef", "reef": "coral", "name": "Hogfish Reef"})
    assert r["kind"] == "reef" and r["icon"] is None and r["reef"] == "coral" and r["name"] == "Hogfish Reef"
    assert O.classify({"seamark:type": "buoy_lateral"}) is None
    assert O.classify({"natural": "beach"}) is None


def test_every_assigned_icon_is_in_the_sprite():
    names = set(icons.icons())
    for t in ("wreck", "rock"):
        for wl in [None, *O.WATLEV]:
            for cat in [None, *O.CATWRK]:
                tags = {"seamark:type": t, f"seamark:{t}:water_level": wl, "seamark:wreck:category": cat}
                r = O.classify({k: v for k, v in tags.items() if v is not None})
                if r is not None:
                    assert r["icon"] in names, (t, wl, cat)


# --- ENC first: dedupe by distance --------------------------------------------------------------------------------

def test_dedupe_distance_is_ground_metres_at_the_feature_latitude():
    """95 m east at 26 N is 105.7 m in Web Mercator units: a planar Mercator test would keep it."""
    enc = _enc([("WRECKS", _east(0))])
    kept, dropped = O.dedupe(_osm([("wreck", _east(95)), ("wreck", _east(105))]), enc)
    assert list(dropped["osm_id"]) == ["osm-n0"] and list(kept["osm_id"]) == ["osm-n1"]
    assert dropped["enc_dist_m"].iloc[0] == pytest.approx(95, abs=0.5)
    assert dropped["enc_cls"].iloc[0] == "WRECKS" and dropped["enc_lnam"].iloc[0] == "L0"
    assert kept["nearest_enc_m"].iloc[0] == pytest.approx(105, abs=0.5)
    assert O.DEDUPE_M == 100.0


def test_dedupe_matches_classes_not_any_hazard():
    enc = _enc([("UWTROC", _east(0)), ("OBSTRN", _east(0, lon=-76.0))])
    kept, dropped = O.dedupe(_osm([("wreck", _east(20)),                  # a rock is not the wreck: kept
                                   ("rock", _east(20)),                   # same rock: ENC first
                                   ("rock", _east(50, lon=-76.0)),        # charted as an obstruction: dropped
                                   ("wreck", _east(50, lon=-76.0))]),     # a wreck charted as obstruction: dropped
                             enc)
    assert list(kept["osm_id"]) == ["osm-n0"]
    assert list(dropped["enc_cls"]) == ["UWTROC", "OBSTRN", "OBSTRN"]


def test_dedupe_measures_to_the_enc_geometry_not_its_centre():
    area = shapely.box(-77.0, LAT, -77.0 + 2000 / M_PER_DEG_LON, LAT + 0.01)    # 2 km wide ENC wreck area
    kept, dropped = O.dedupe(_osm([("wreck", _east(2050)), ("wreck", _east(2200))]), _enc([("WRECKS", area)]))
    assert list(dropped["osm_id"]) == ["osm-n0"] and list(kept["osm_id"]) == ["osm-n1"]


def test_reef_areas_are_kept_beside_enc_rocks_but_reef_nodes_dedupe():
    reef = shapely.box(-77.001, LAT - 0.001, -76.999, LAT + 0.001)
    enc = _enc([("UWTROC", _east(0))])                                  # an ENC rock on the reef
    kept, dropped = O.dedupe(_osm([("reef", reef), ("reef", _east(30)), ("reef", _east(400))]), enc)
    assert list(kept["osm_id"]) == ["osm-n0", "osm-n2"] and list(dropped["osm_id"]) == ["osm-n1"]
    assert kept["nearest_enc_m"].iloc[0] == 0


def test_dedupe_without_enc_keeps_everything():
    o = _osm([("wreck", _east(0)), ("reef", _east(10))])
    kept, dropped = O.dedupe(o, _enc([]))
    assert len(kept) == 2 and dropped.empty and kept["nearest_enc_m"].isna().all()
    kept, dropped = O.dedupe(O.empty(), _enc([("WRECKS", _east(0))]))
    assert kept.empty and dropped.empty


# --- parse, tiles, end to end -------------------------------------------------------------------------------------

OSM_XML = """<?xml version='1.0' encoding='UTF-8'?>
<osm version="0.6" generator="test">
 <node id="1" version="1" lat="26.0" lon="-77.0"><tag k="seamark:type" v="wreck"/><tag k="name" v="W1"/></node>
 <node id="2" version="1" lat="26.0" lon="-76.0"><tag k="seamark:type" v="wreck"/></node>
 <node id="3" version="1" lat="26.1" lon="-76.5"><tag k="seamark:type" v="rock"/>
   <tag k="seamark:rock:water_level" v="awash"/></node>
 <node id="10" version="1" lat="26.20" lon="-76.50"/>
 <node id="11" version="1" lat="26.20" lon="-76.49"/>
 <node id="12" version="1" lat="26.21" lon="-76.49"/>
 <node id="20" version="1" lat="26.30" lon="-76.50"/>
 <node id="21" version="1" lat="26.30" lon="-76.48"/>
 <node id="30" version="1" lat="26.40" lon="-76.50"/>
 <node id="31" version="1" lat="26.40" lon="-76.4999"/>
 <node id="32" version="1" lat="26.4001" lon="-76.4999"/>
 <node id="40" version="1" lat="26.0" lon="-90.0"><tag k="seamark:type" v="wreck"/></node>
 <way id="100" version="1"><nd ref="10"/><nd ref="11"/><nd ref="12"/><nd ref="10"/>
   <tag k="natural" v="reef"/><tag k="name" v="Big Reef"/></way>
 <way id="101" version="1"><nd ref="20"/><nd ref="21"/><tag k="natural" v="reef"/></way>
 <way id="102" version="1"><nd ref="30"/><nd ref="31"/><nd ref="32"/><nd ref="30"/>
   <tag k="seamark:type" v="rock"/><tag k="natural" v="coastline"/></way>
</osm>
"""


@pytest.fixture
def osm_file(tmp_path):
    p = tmp_path / "test-261129.osm"
    p.write_text(OSM_XML, encoding="utf-8")
    return p


def test_parse_builds_points_lines_and_areas(osm_file):
    g = O.parse(osm_file, "2026-11-29").set_index("osm_id")
    assert set(g.index) == {"osm-n1", "osm-n2", "osm-n3", "osm-n40", "osm-w100", "osm-w101"}   # dry rock w102 out
    assert g.loc["osm-w100"].geometry.geom_type == "MultiPolygon" and g.loc["osm-w100", "kind"] == "reef"
    assert g.loc["osm-w101"].geometry.geom_type == "LineString"
    assert g.loc["osm-n3", "icon"] == "marine-rock-awash"
    assert (g["src"] == O.SOURCE_ID).all() and (g["src_date"] == "2026-11-29").all()


def test_tile_rows_add_symbol_points_for_lines_and_areas(osm_file):
    t = O.tile_rows(O.parse(osm_file))
    a, rep = t["osm_hazards__all"], t["osm_hazards__rep"]
    assert len(a) == 6 and sorted(rep["osm_id"]) == ["osm-w100", "osm-w101"]
    assert (rep.geometry.geom_type == "Point").all() and (rep["rep"] == 1).all()
    assert a.set_index("osm_id").loc["osm-n3", "watlev"] == "5"


@pytest.mark.skipif(shutil.which("osmium") is None, reason="osmium tool not on PATH (. scripts/env.sh)")
def test_build_end_to_end(tmp_path, osm_file):
    from gisnav.marine import tiles
    pbf = tmp_path / "test-261129.osm.pbf"
    import subprocess
    subprocess.run(["osmium", "cat", "-o", str(pbf), str(osm_file)], check=True)
    full = tmp_path / "marine-full.gpkg"
    pyogrio.write_dataframe(gpd.GeoDataFrame({"lnam": ["L1"], "cell": ["US5BS00X"]},
                                             geometry=[shapely.Point(-77.0003, 26.0)], crs=4326),
                            full, layer="wrecks")
    out = tmp_path / "pack" / "tiles" / "marine-osm.pmtiles"
    rep = O.build(pbf, full, tmp_path / "osm", out, [-80.0, 20.0, -72.0, 28.0], "2026-11-29", log=lambda *a: None)
    # n40 is outside the box; n1 is 30 m from the ENC wreck (ENC first); the dry rock is counted, not drawn
    assert rep["osm_features"] == 5 and rep["dropped"] == 1 and rep["kept"] == 4
    assert rep["kept_by_kind"] == {"wreck": 1, "rock": 1, "reef": 2} and rep["dry_rocks_skipped"] == 1
    dropped = pyogrio.read_dataframe(tmp_path / "osm" / "osm-hazards.gpkg", layer="dropped")
    assert list(dropped["osm_id"]) == ["osm-n1"] and dropped["enc_cell"].iloc[0] == "US5BS00X"
    assert out.exists() and [v["id"] for v in tiles.metadata(out)["vector_layers"]] == [O.SOURCE_LAYER]
    part = json.loads((tmp_path / "osm" / "part.json").read_text(encoding="utf-8"))
    assert [x["id"] for x in part["layers"]] == [O.LAYER] and [x["id"] for x in part["sources"]] == [O.SOURCE_ID]
    assert part["sources"][0]["edition"] == "Geofabrik extract 261129"


# --- manifest and pipeline ----------------------------------------------------------------------------------------

def test_entries_fit_the_schema_and_carry_the_odbl_attribution():
    schema = json.loads(paths.SCHEMA.read_text(encoding="utf-8"))
    rep = {"kept_by_kind": {"wreck": 12, "rock": 11, "reef": 495}, "dropped": 1, "dry_rocks_skipped": 19}
    lyr = O.layer_entry(rep, [-80.5, 20.9, -72.7, 27.3], 3, 14)
    jsonschema.validate({**lyr, "size_bytes": 1, "sha256": "0" * 64},
                        {**schema["properties"]["layers"]["items"], "$defs": schema["$defs"]})
    src = O.source_entry("bahamas-261129.osm.pbf", "2026-11-29")
    jsonschema.validate(src, {**schema["properties"]["sources"]["items"], "$defs": schema["$defs"]})
    assert "ODbL" in src["licence"] and "OpenStreetMap contributors" in src["licence"]
    assert lyr["sources"] == [src["id"]] == ["osm-seamarks"] and lyr["vector_layers"] == ["osm_hazards"]
    assert "optional" not in lyr and "100 m" in lyr["description"]


def test_merge_part_adds_the_osm_layer_once_and_keeps_the_enc():
    enc = {"layers": [{"id": "marine"}], "sources": [{"id": "noaa-enc", "cells": [1]}]}
    new = {"layers": [{"id": O.LAYER, "notes": "new"}], "sources": [{"id": O.SOURCE_ID, "edition": "new"}]}
    once = O.merge_part(enc, new)
    twice = O.merge_part(once, new)
    assert once == twice
    assert [x["id"] for x in twice["layers"]] == ["marine", O.LAYER]
    assert [x["id"] for x in twice["sources"]] == ["noaa-enc", O.SOURCE_ID]
    assert O.merge_part(twice, {"layers": [], "sources": []}) == enc       # an empty build retires the layer


def test_step_runs_after_the_enc_manifest_for_the_bahamas_only():
    from gisnav import marine
    from gisnav.regions import get
    names = [s.name for s in marine.STEPS]
    assert names.index("marine.osm") == names.index("marine.manifest") + 1
    step = next(s for s in marine.STEPS if s.name == "marine.osm")
    assert step.applies(get("bahamas")) and not step.applies(get("south-florida"))


# --- style --------------------------------------------------------------------------------------------------------

def test_fragment_has_the_osm_source_with_its_own_attribution():
    frag = json.loads(MS.FRAGMENT.read_text(encoding="utf-8"))
    assert frag == json.loads(json.dumps(MS.fragment())), "fragment stale: run python -m gisnav.marine.style"
    src = frag["sources"]["marine-osm"]
    assert src["url"] == "pmtiles://{PACK}/tiles/marine-osm.pmtiles"
    assert "OpenStreetMap contributors" in src["attribution"] and "ODbL" in src["attribution"]
    osm_layers = [x for x in frag["layers"] if x["source"] == "marine-osm"]
    assert {x["source-layer"] for x in osm_layers} == {"osm_hazards"}
    for x in osm_layers:
        assert x["metadata"]["gisnav:group"] == "Hazards" and x["metadata"]["gisnav:display"] == "base"
    icon = next(x for x in osm_layers if x["id"] == "marine-osm-hazards")
    enc_icon = next(x for x in frag["layers"] if x["id"] == "marine-wrecks")
    assert icon["layout"] == enc_icon["layout"] and "minzoom" not in icon and "maxzoom" not in icon


def test_compose_draws_osm_hazards_only_in_a_pack_that_has_them():
    from gisnav.style import compose
    with_osm = compose("bahamas", "day", {"marine", "marine-osm"})
    without = compose("south-florida", "day", {"marine"})
    assert "marine-osm" in with_osm["sources"] and "marine-osm" not in without["sources"]
    ids = [x["id"] for x in with_osm["layers"]]
    assert "marine-osm-hazards" in ids and not any(x["id"].startswith("marine-osm") for x in without["layers"])
    # OSM dangers draw under the ENC aids and lights, beside the ENC hazards
    assert ids.index("marine-osm-hazards") < ids.index("marine-boylat")
    assert ids.index("marine-osm-reef") > ids.index("marine-depare")
