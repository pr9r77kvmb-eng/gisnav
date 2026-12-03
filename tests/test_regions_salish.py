"""Phase 5 region entry (decision 0040 PROPOSED): salish-cascades loads, gates as a GY template with the marine
group, and its GeoJSON matches regions.yaml. Region GeoJSON files in general must match their yaml boxes."""
import json

import pytest

from gisnav import paths, pipeline, regions


def test_salish_cascades_entry():
    r = regions.get("salish-cascades")
    assert r.box.bbox == [-124.80, 46.70, -120.60, 49.00]
    assert r.recipe == "greater-yellowstone" and r.states == ["WA"]
    assert r.rules["enable_groups"] == ["marine"]
    assert {"haro-pilot", "hoh-pilot", "cascade-pass-pilot"} <= set(r.sub_boxes)
    assert "Point Roberts" in r.must_contain and len(r.must_contain) == len(set(r.must_contain))


def test_salish_cascades_gating_before_phase5_code():
    """Template steps plus marine; tides and water routing stay off until 0040's code adds the id (exact steps)."""
    r = regions.get("salish-cascades")
    run = {s.name for s in pipeline.load_steps(pipeline.GROUPS) if s.applies(r)}
    assert {"terrain.dem", "terrain.contours", "imagery.water", "marine.cells", "marine.tiles"} <= run
    assert not {"marine.depth", "marine.tides", "imagery.shallow", "terrain.topobathy"} & run


@pytest.mark.parametrize("path", sorted(paths.REGIONS_YAML.parent.glob("*.geojson")), ids=lambda p: p.stem)
def test_region_geojson_matches_yaml(path):
    rs = regions.load()
    fc = json.loads(path.read_text(encoding="utf-8"))
    for f in fc["features"]:
        rid, kind = f["properties"]["id"], f["properties"]["kind"]
        box = rs[path.stem].box if kind == "region" else rs[path.stem].sub_boxes[rid]
        xs = [p[0] for p in f["geometry"]["coordinates"][0]]
        ys = [p[1] for p in f["geometry"]["coordinates"][0]]
        assert [min(xs), min(ys), max(xs), max(ys)] == pytest.approx(box.bbox), rid
