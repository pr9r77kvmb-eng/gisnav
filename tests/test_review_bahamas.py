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
