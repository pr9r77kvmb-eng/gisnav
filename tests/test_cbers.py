"""imagery-cbers (decision 0068): the numerics, its place in the style, and that it stays a picture."""
import json
import re

import jsonschema
import numpy as np
import pytest

from gisnav import paths
from gisnav.imagery import cbers as C

SRC = paths.REPO / "src" / "gisnav"
RNG = np.random.default_rng(7)


# ---------------------------------------------------------------- the guard: a picture only

ALLOWED = {"imagery/cbers.py", "style/fragments/imagery.json"}


def test_nothing_but_the_picture_code_knows_the_layer():
    """No depth, coral, channel, routing or viewer code may read the layer, its module or its raw scenes."""
    hits = set()
    for f in SRC.rglob("*"):
        if f.suffix in {".py", ".js", ".json", ".yaml", ".html"} and f.name != "packs.json":
            if re.search(r"cbers", f.read_text(encoding="utf-8", errors="replace"), re.I):
                hits.add(f.relative_to(SRC).as_posix())
    assert hits == ALLOWED


def test_the_picture_code_writes_only_its_own_files():
    t = (SRC / "imagery" / "cbers.py").read_text(encoding="utf-8")
    assert not re.search(r"import .*(waterroute|coralheads|connectors|channelnet|reef|depthconf|routing|inferred)", t)
    assert re.findall(r'paths\.pack\(REGION\) / "([^"]+)" / f"([^"]+)"', t) == [("tiles", "{LAYER}.pmtiles")]


def _pack():
    m = paths.pack("bahamas") / "manifest.json"
    if not m.exists() or C.LAYER not in m.read_text(encoding="utf-8"):
        pytest.skip("no Bahamas pack with the layer here")
    return json.loads(m.read_text(encoding="utf-8"))


def test_in_the_pack_only_the_layer_itself_cites_the_scenes():
    m = _pack()
    assert [l["id"] for l in m["layers"] if C.SOURCE_ID in l.get("sources", [])] == [C.LAYER]
    assert C.SOURCE_ID not in json.dumps(m.get("routing", {})) and C.LAYER not in json.dumps(m.get("routing", {}))
    day = json.loads((paths.pack("bahamas") / "styles" / "day.json").read_text(encoding="utf-8"))
    used = [l for l in day["layers"] if l.get("source") == C.LAYER]
    assert [l["type"] for l in used] == ["raster"] and used[0]["metadata"]["gisnav:group"] == "Imagery"
    ids = [l["id"] for l in day["layers"]]
    assert ids.index("imagery-composite") < ids.index(C.LAYER) < ids.index("imagery-orbview3") < ids.index("imagery-noaa")


# ---------------------------------------------------------------- style and manifest

def test_style_draws_it_above_the_composite_and_under_orbview_and_noaa():
    from gisnav.style import compose
    ids = ["imagery-s2", "imagery-composite", C.LAYER, "imagery-orbview3", "imagery-noaa"]
    st = compose("bahamas", "day", set(ids), groups=["imagery"])
    assert [l["id"] for l in st["layers"] if l["id"].startswith("imagery")] == ids
    s = st["sources"][C.LAYER]
    assert (s["minzoom"], s["maxzoom"], s["attribution"]) == (16, 16, C.ATTRIBUTION)
    assert "INPE" in s["attribution"] and "CC BY 4.0" in s["attribution"] and "Copernicus" in s["attribution"]


def test_layer_and_source_entries_fit_the_schema(monkeypatch):
    monkeypatch.setattr(C, "scenes_of", lambda a: [s for s, v in C.SCENES.items() if v["area"] == a])
    rep = {"areas": {"acklins": {"drawn_km2": 12.3, "drawn_two_dates_km2": 4.0}, "exuma": {"drawn_km2": 1.0}}}
    lyr = C.layer_entry(rep, [-77.0, 22.0, -73.0, 24.0], list(C.SCENES))
    schema = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate({**lyr, "size_bytes": 1, "sha256": "0" * 64}, {**schema["properties"]["layers"]["items"], "$defs": schema["$defs"]})
    jsonschema.validate(C.source_entry(list(C.SCENES)), {**schema["properties"]["sources"]["items"], "$defs": schema["$defs"]})
    assert lyr["optional"] and "NC" not in C.source_entry(list(C.SCENES))["licence"]


# ---------------------------------------------------------------- numerics

def _bottom(n=512):
    return C.gauss(RNG.normal(size=(n, n)), 3) * 1.2


def test_detail_comes_where_the_pictures_agree_and_nowhere_else():
    n, px = 512, 2.2
    a = _bottom(n)
    ts = 4.5 + C.gauss(a, 3)
    use = np.ones((n, n), bool)
    d, t = C.detail(6 + a, ts, use, px)
    assert np.median(t) > 0.9 and np.corrcoef(d.ravel(), C.band(a, use, 5, 15, px).ravel())[0, 1] > 0.8
    d, t = C.detail(6 + _bottom(n), ts, use, px)                     # another bottom: waves, a wrong place
    assert np.mean(t > C.TRUST_MIN) < 0.1 and np.abs(d).mean() < 0.002


def test_two_dates_keep_only_what_both_show():
    a, b = np.array([0.3, 0.1, -0.2, 0.3, 0.0]), np.array([0.1, 0.4, -0.3, -0.3, 0.2])
    assert np.allclose(C.both(a, b), [0.1, 0.1, -0.2, 0, 0])


def test_alpha_fades_over_the_edge_and_drops_specks():
    t = np.zeros((200, 200), np.float32)
    t[40:160, 40:160] = 1
    t[10:14, 180:184] = 1
    a = C.alpha(t, 9.0)
    assert a[100, 100] == 1 and a[12, 182] == 0
    row = a[100, 30:60]
    assert (np.diff(row) >= -1e-6).all() and np.diff(row).max() <= 9.0 / C.EDGE_M + 1e-6


def test_colour_is_unchanged_without_detail_and_bounded_with_it():
    rgb = np.full((4, 4, 3), 100, np.uint8)
    assert (C.colour(rgb, np.zeros((4, 4))) == 100).all()
    assert C.colour(rgb, np.full((4, 4), 9.0)).max() == round(110 * C.RATIO[1] - 10)


def test_match_finds_a_shift():
    a = _bottom(256)
    b = np.roll(a, (3, -5), (0, 1))
    dx, dy, r, o = C.match(a, np.ones(a.shape, bool), b, 12, 4)
    assert abs(dx + 5) < 0.2 and abs(dy - 3) < 0.2 and r > 0.9 > o


def test_cloud_and_shadow_are_found_and_the_bottom_is_not():
    n, px = 256, 8.8
    w = np.ones((n, n), bool)
    ref = np.full((n, n), 100.0)
    ref[150:200, 150:200] = 600                                                # drying sand, bright in both
    nir = 50 + 0.11 * np.maximum(ref - 60, 0) + RNG.normal(size=(n, n))
    nir[40:60, 40:60] += 60
    c = C.cloud(nir, ref, w, px, 0.11)
    assert c[50, 50] and not c[160:190, 160:190].any() and c.mean() < 0.02
    ts = 4.5 + C.gauss(RNG.normal(size=(n, n)), 4) * 2
    tp = 6 + (ts - 4.5)
    tp[100:125, 60:90] -= 0.5
    s = C.shadow(tp, ts, w, px)
    assert s[112, 75] and s.mean() < 0.03
