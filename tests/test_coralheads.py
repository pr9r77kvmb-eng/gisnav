"""Decision 0064: single coral heads seen in Sentinel-2 pictures, as a map class and as hard bottom for the router."""
import json

import numpy as np
import pytest

from gisnav import bottom as BT
from gisnav import coralheads as C
from gisnav import paths, style

HEAD = (-76.9485, 24.4403)


def _marks(tmp_path, monkeypatch, rows):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    w = C.workdir("bahamas")
    w.mkdir(parents=True)
    (w / "marks.csv").write_text("\n".join([",".join(C.COLUMNS), *rows]) + "\n", encoding="utf-8")
    return w


def test_no_table_means_no_heads(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    assert C.marks("bahamas") is None and C.heads("bahamas") is None


def test_a_malformed_table_raises(tmp_path, monkeypatch):
    w = _marks(tmp_path, monkeypatch, ["-76.9,24.4,900,2.0,spot,EXS"])
    with pytest.raises(ValueError):
        C.marks("bahamas")
    (w / "marks.csv").write_text("lon,lat\n-76.9,24.4\n", encoding="utf-8")
    with pytest.raises(ValueError):
        C.marks("bahamas")


def test_a_head_is_a_disc_of_coral_at_its_width(tmp_path, monkeypatch):
    _marks(tmp_path, monkeypatch, [f"{HEAD[0]},{HEAD[1]},75,3.1,big,EXS", "-76.7,24.7,12,1.4,spot,EXN"])
    g = C.heads("bahamas")
    assert list(g["bottom"]) == ["Coral/Algae"] * 2
    b = g.to_crs(32618).geometry
    assert np.allclose(np.sqrt(b.area / np.pi), [75, 12], rtol=0.03)
    assert np.allclose(g.geometry.iloc[0].centroid.coords[0], HEAD, atol=1e-6)


def test_build_writes_tiles_and_a_manifest_part(tmp_path, monkeypatch):
    w = _marks(tmp_path, monkeypatch, [f"{HEAD[0]},{HEAD[1]},75,3.1,big,EXS", "-76.7,24.7,12,1.4,spot,EXN"])
    rep = C.build("bahamas", log=lambda *_: None)
    assert rep["heads"] == 2 and rep["big"] == 1 and rep["by_area"] == {"EXS": 1, "EXN": 1}
    part = json.loads((w / "manifest-part.json").read_text(encoding="utf-8"))
    ly = part["layers"][0]
    assert (w / f"{C.LAYER}.pmtiles").stat().st_size > 0 and ly["id"] == C.LAYER and ly["vector_layers"] == [C.SOURCE_LAYER]
    assert "Not every head is found" in ly["description"] and "Copernicus Sentinel data" in part["sources"][0]["licence"]


def test_the_routing_plane_reads_the_heads_beside_the_atlas(tmp_path, monkeypatch):
    import geopandas as gpd
    import pyogrio
    import shapely
    from pyproj import Transformer
    _marks(tmp_path, monkeypatch, [f"{HEAD[0]},{HEAD[1]},40,3.1,spot,EXS"])
    a, h = tmp_path / "atlas.gpkg", tmp_path / "heads.gpkg"
    far = gpd.GeoDataFrame({"bottom": ["Rock"]}, geometry=[shapely.Point(HEAD[0] + 0.004, HEAD[1]).buffer(0.0003)], crs=4326)
    pyogrio.write_dataframe(far, a, layer=BT.SOURCE_LAYER)
    pyogrio.write_dataframe(C.heads("bahamas"), h, layer=BT.SOURCE_LAYER)
    x, y = Transformer.from_crs(4326, 3857, always_xy=True).transform(*HEAD)
    size = 2 * 20037508.342789244 / 2 ** 14
    tx, ty = int((x + 20037508.342789244) // size), int((20037508.342789244 - y) // size)
    px, py = int(((x + 20037508.342789244) / size - tx) * 256), int(((20037508.342789244 - y) / size - ty) * 256)
    before = BT._chunk([str(a)], tx >> 3, ty >> 3, [(tx, ty)])
    after = BT._chunk([str(a), str(h)], tx >> 3, ty >> 3, [(tx, ty)])[(tx, ty)]
    assert (after[py, px] & 7) == 0 and not after[py, px] & BT.ROCK_BIT          # coral, not rock
    if (tx, ty) in before:
        b = before[(tx, ty)]
        assert (b[py, px] & 7) != 0 and (after[(b & BT.ROCK_BIT) != 0] & BT.ROCK_BIT).all()


@pytest.mark.parametrize("palette", ["day", "night"])
def test_style_marks_them_as_inferred_and_incomplete(palette):
    st = style.compose("x", palette, {C.LAYER: {"vector_layers": [C.SOURCE_LAYER]}})
    ly = [x for x in st["layers"] if x.get("source") == C.LAYER]
    assert len(ly) == 2
    for x in ly:
        assert x["metadata"]["gisnav:inferred"] is True
        assert "depth not known" in x["metadata"]["gisnav:inferred-note"] and "Not every head is found" in x["metadata"]["gisnav:inferred-note"]
