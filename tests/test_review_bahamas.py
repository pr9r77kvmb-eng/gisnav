import json

from gisnav.review_bahamas import decisions_template, items


def _f(name, review, group="north", geom=None):
    return {"type": "Feature", "geometry": geom or {"type": "Point", "coordinates": [-77.0, 25.0]},
            "properties": {"name": name, "island_group": group, "review": review}}


def test_items_order_ids_and_template(tmp_path):
    src = tmp_path / "poi.geojson"
    src.write_text(json.dumps({"type": "FeatureCollection", "features": [
        _f("Flat", ["flat_drawn_as_rough_rectangle"],
           geom={"type": "Polygon", "coordinates": [[[-77, 25], [-76.9, 25], [-76.9, 25.1], [-77, 25]]]}),
        _f("Quiet", []),
        _f("Cut", ["single_source_low_confidence_p1: rests on one source", "on_land: 300 m inside"], "central"),
        _f("Light", ["on_land: 200 m inside"], "central"),
    ]}))
    rev, other = items(src)
    assert [f["properties"]["id"] for f in rev] == ["R001", "R002", "R003"]
    # first issue in ISSUE_ORDER decides the order; ties go by group, then name
    assert [f["properties"]["name"] for f in rev] == ["Cut", "Light", "Flat"]
    assert rev[0]["properties"]["issues"] == ["on_land", "single_source_low_confidence_p1"]
    assert rev[2]["properties"]["bbox"] == [-77.0, 25.0, -76.9, 25.1]
    assert [f["properties"]["poi_idx"] for f in other] == [1]
    t = decisions_template(rev)
    assert t[0] == {"id": "R001", "poi_idx": 2, "name": "Cut", "issues": ["on_land", "single_source_low_confidence_p1"],
                    "verdict": None, "new_geometry": None, "note": ""}


BBOX = [-80.0, 20.0, -72.0, 27.5]


def _feats():
    line = {"type": "LineString", "coordinates": [[-77.0, 25.0], [-76.5, 25.2]]}
    fs = [_f("Harbour", ["on_land: 200 m inside"]), _f("Reef", []), _f("Route", ["route_over_land"], geom=line),
          _f("Deep", ["deep_fishing_spot_drives_imagery"]), _f("Gone", []), _f("Sure", [])]
    for f in fs:
        f["properties"].update(confidence="low", drives_imagery=True, on_land=True, land_dist_m=200)
    fs[5]["properties"]["confidence"] = "high"
    return fs


def _d(rid, idx, name, verdict, geom=None):
    return {"id": rid, "poi_idx": idx, "name": name, "issues": [], "verdict": verdict, "new_geometry": geom,
            "note": "n"}


def test_apply_verdicts_each_kind():
    from gisnav.review_bahamas import apply_verdicts
    fs = _feats()
    new_line = {"type": "LineString", "coordinates": [[-77.0, 25.0], [-76.8, 24.9], [-76.5, 25.2]]}
    dec = [_d("R1", 0, "Harbour", "move", {"type": "Point", "coordinates": [-77.01, 25.01]}),
           _d("R2", 1, "Reef", "verified"), _d("R3", 2, "Route", "redraw", new_line),
           _d("R4", 3, "Deep", "demote"), _d("R5", 4, "Gone", "drop"), _d("R6", 5, "Sure", "verified")]
    out, counts = apply_verdicts(fs, dec, BBOX)
    assert counts == {"keep": 0, "verified": 2, "move": 1, "redraw": 1, "demote": 1, "drop": 1}
    assert [f["properties"]["name"] for f in out] == ["Harbour", "Reef", "Route", "Deep", "Sure"]
    h, r, ro, de, su = (f["properties"] for f in out)
    assert tuple(out[0]["geometry"]["coordinates"]) == (-77.01, 25.01)
    assert h["confidence"] == "med" and h["on_land"] is None and h["land_dist_m"] is None
    assert r["confidence"] == "med" and r["on_land"] is True          # verified: position unchanged, attrs kept
    assert len(out[2]["geometry"]["coordinates"]) == 3 and ro["confidence"] == "med"
    assert de["drives_imagery"] is False and de["confidence"] == "low"
    assert su["confidence"] == "high"                                  # never lowered
    assert h["review_verdict"] == "move" and h["review_id"] == "R1" and h["review"] == ["on_land: 200 m inside"]
    assert fs[0]["geometry"]["coordinates"] == [-77.0, 25.0]           # input untouched


def test_apply_verdicts_rejects_bad_input():
    import pytest
    from gisnav.review_bahamas import apply_verdicts
    fs = _feats()
    pt = {"type": "Point", "coordinates": [-77.01, 25.01]}
    bad = [
        [_d("R1", 0, "Harbour", None)],                                          # no verdict yet
        [_d("R1", 0, "Reef", "keep")],                                           # name does not match poi_idx
        [_d("R1", 0, "Harbour", "keep"), _d("R2", 0, "Harbour", "keep")],         # repeated poi_idx
        [_d("R1", 2, "Route", "redraw", pt)],                                    # a route must stay a line
        [_d("R1", 0, "Harbour", "move", {"type": "Point", "coordinates": [10.0, 50.0]})],  # outside the box
        [_d("R1", 0, "Harbour", "keep", pt)],                                    # keep with a geometry
    ]
    for dec in bad:
        with pytest.raises(ValueError):
            apply_verdicts(fs, dec, BBOX)
