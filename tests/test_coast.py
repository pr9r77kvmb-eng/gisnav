"""Coast base layer (decision 0023): land and water by depth class from the region mask, for regions without ENC."""
import json

import pyogrio
import pytest
import shapely

from gisnav import coast, mask, paths
from gisnav.pipeline import Ctx
from gisnav.regions import get


def _mask(p):
    sea = shapely.box(-77.05, 26.45, -76.85, 26.60)
    island = shapely.box(-77.00, 26.50, -76.95, 26.55)
    pond = shapely.box(-76.99, 26.51, -76.98, 26.52)
    shallow = shapely.box(-77.05, 26.45, -76.92, 26.60)          # the west part of the sea is shallow
    mask.write_mask(p, {"land": [("coastline", island.difference(pond))], "marine": [("poly", sea.difference(island))],
                        "inland_water": [("osm", pond)], "shallow": [("gebco_le_18m", shallow)]})
    return sea, island, pond, shallow


def test_build_layers_classes_partition_the_water(tmp_path):
    p = tmp_path / "mask.gpkg"
    sea, island, pond, shallow = _mask(p)
    lay = coast.build_layers(p)
    w = lay["water"]
    by = {c: shapely.union_all(g.geometry.values) for c, g in w.groupby("class")}
    assert set(by) == {"shallow", "deep", "inland"}
    assert abs(by["shallow"].area - shallow.difference(island).area) < 1e-9
    assert abs(by["deep"].area - sea.difference(shallow).area) < 1e-9
    assert abs(by["inland"].area - pond.area) < 1e-12
    assert by["shallow"].intersection(by["deep"]).area < 1e-12
    assert abs(shapely.union_all(lay["land"].geometry.values).area - island.difference(pond).area) < 1e-12
    clip = coast.build_layers(p, bbox=[-76.90, 26.45, -76.85, 26.60])              # east strip: deep sea only
    assert set(clip["water"]["class"]) == {"deep"} and clip["land"].empty


def test_run_writes_pmtiles_and_manifest_part(tmp_path, monkeypatch):
    pytest.importorskip("pmtiles")
    monkeypatch.setattr(paths, "DATA", tmp_path)
    mp = paths.mask_gpkg("bahamas")
    _mask(mp)
    monkeypatch.setattr(coast, "osm_source", lambda r: {"id": "geofabrik-osm", "name": "OSM"})
    ctx = Ctx(region=get("bahamas"), tiny_bbox=[-77.05, 26.45, -76.85, 26.60], log=lambda *_: None)
    coast.run(ctx)
    w = tmp_path / "work" / "bahamas" / "mask" / "tiny"
    part = json.loads((w / "manifest-part.json").read_text(encoding="utf-8"))
    (lay,) = part["layers"]
    assert lay["id"] == "coast" and (lay["minzoom"], lay["maxzoom"]) == (4, 13)
    assert sorted(lay["vector_layers"]) == ["land", "water"]
    assert lay["sources"] == ["geofabrik-osm", "gebco"]
    assert [s["id"] for s in part["sources"]] == ["geofabrik-osm", "gebco"]
    assert "attribution requested" in part["sources"][1]["licence"]
    assert (w / "pack" / "tiles" / "coast.pmtiles").stat().st_size > 0
    assert not (tmp_path / "packs").exists()


def test_style_coast_below_imagery_and_in_every_preset():
    from gisnav.style import compose
    st = compose("bahamas", "night", {"coast", "imagery-s2", "land"})
    ids = [l["id"] for l in st["layers"]]
    assert ids.index("coast-water") < ids.index("coast-land") < ids.index("imagery-s2")
    assert st["sources"]["coast"]["attribution"].startswith("(c) OpenStreetMap")
    night = next(l for l in st["layers"] if l["id"] == "coast-land")
    assert night["paint"]["fill-color"] == "#2b2a22"
    for p in st["metadata"]["gisnav:presets"]:
        assert "base" in p["groups"]


def test_bahamas_land_is_osm_only_and_clipped():
    from gisnav import land
    from gisnav.regions import get
    assert land.clip_to_mask(get("bahamas")) and not land.agency_on(get("bahamas"))
    assert land.agency_on(get("south-florida")) and land.agency_on(get("greater-yellowstone"))


def test_region_attribution_overrides_fragment_text():
    """Bahamas land is OSM-only: the footer must not credit US agencies; SF/GY set no override."""
    from gisnav.assemble import apply_attribution
    from gisnav.regions import get
    from gisnav.style import compose
    st = compose("bahamas", "day", {"land", "marine", "coast"})
    assert "USFS" in st["sources"]["land"]["attribution"]
    apply_attribution(st, get("bahamas").rules.get("attribution"))
    assert st["sources"]["land"]["attribution"] == "(c) OpenStreetMap contributors (ODbL)"
    assert "10.25923/jyyk-j845" in st["sources"]["marine"]["attribution"]
    assert "attribution" not in get("south-florida").rules and "attribution" not in get("greater-yellowstone").rules
