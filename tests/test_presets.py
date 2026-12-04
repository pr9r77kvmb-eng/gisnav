"""Decision 0049 owner direction (2026-12-03): the layer menu is the presets plus one "Include inferred features"
switch. Every drawn style group must be reachable from a preset; inferred layers are marked and orange; published
depths read better and are never inferred, hidden or filtered."""
import yaml

from gisnav import style as G
from gisnav.sdb import style as SS


def _groups():
    out = {}
    for f in G.load_fragments():
        for lyr in f["layers"]:
            md = lyr.get("metadata", {})
            out.setdefault(md.get("gisnav:group", "other"), []).append(lyr)
    return out


def test_every_style_group_is_in_a_preset_or_inferred_or_retired():
    presets = yaml.safe_load(G.PRESETS.read_text(encoding="utf-8"))["presets"]
    in_preset = {g for p in presets for g in p["groups"]}
    orphans = []
    for g, layers in _groups().items():
        inferred = all(l.get("metadata", {}).get(G.INFERRED) for l in layers)
        if g not in in_preset and g not in G.RETIRED_GROUPS and not inferred:
            orphans.append(g)
    assert not orphans, f"style groups no preset reaches (no per-group toggles any more): {orphans}"
    # question D defaults
    by = {p["id"]: p["groups"] for p in presets}
    assert "inland-zones" in by["boating"] and "Slope angle" in by["hiking"]
    assert {"Bottom type", "Data quality (CATZOC)"} <= G.RETIRED_GROUPS
    assert "Data quality (CATZOC)" not in _groups()             # its layers left the marine fragment


def test_satellite_depths_are_inferred_orange_and_ship_hidden():
    sdb = [l for f in G.load_fragments() if f["group"] == "sdb" for l in f["layers"]]
    assert sdb and all(l["metadata"].get(G.INFERRED) is True for l in sdb)
    frag = SS.fragment()
    day = {l["id"]: l for l in frag["layers"]}
    for lid in ("sdb-contour", "sdb-hd-contour"):
        assert day[lid]["paint"]["line-color"] == SS.INK["day"] and frag["night"][lid]["line-color"] == SS.INK["night"]
    for lid in ("sdb-contour-label", "sdb-spot", "sdb-hd-contour-label", "sdb-hd-spot"):
        assert day[lid]["paint"]["text-color"] == SS.INK["day"]
        assert day[lid]["paint"]["text-halo-color"] == "#ffffff" and day[lid]["paint"]["text-halo-width"] >= 1.2
        assert frag["night"][lid]["text-color"] == SS.INK["night"]
    srcs = {s for f in G.load_fragments() for s in f["sources"]}
    st = G.compose("t", "day", srcs)
    inf = [l for l in st["layers"] if l.get("metadata", {}).get(G.INFERRED)]
    assert inf and all(l["layout"]["visibility"] == "none" for l in inf)
    assert all(l.get("layout", {}).get("visibility") != "none" for l in st["layers"]
               if l["id"].startswith(("marine-depcnt", "marine-soundg", "lake-depcnt")))
    assert not any(l.get("metadata", {}).get("gisnav:group") in G.RETIRED_GROUPS for l in st["layers"])


def _lum(h):
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _cr(a, b):
    a, b = _lum(a), _lum(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def test_inferred_orange_contrast():
    """Day: the dark orange on its white halo >= 4.5 (text), on sand imagery >= 4.5 and on the 6 ft+ fills >= 3; the
    shallowest fills are the hard case and the halo carries the line there. Night: lighter orange >= 4.5 on every
    night fill. Orange is never the published contour ink."""
    from gisnav.marine import bands, style as MS
    d = bands.depth_config()
    assert _cr(SS.INK["day"], "#ffffff") >= 4.5
    assert _cr(SS.INK["day"], "#e9dcb5") >= 4.5               # pale sand on the Sentinel-2 / NAIP imagery
    assert all(_cr(SS.INK["day"], c) >= 3 for c in d["day"][2:])
    assert all(_cr(SS.INK["night"], c) >= 4.5 for c in d["night"])
    assert SS.INK["day"] != MS.DAY["contour"] and SS.INK["night"] != MS.NIGHT["contour"]


def test_published_depths_read_better_and_are_never_hidden():
    from gisnav.marine import style as MS
    frag = MS.fragment()
    lay = {l["id"]: l for l in frag["layers"]}
    w = lay["marine-depcnt"]["paint"]["line-width"]
    assert w[:3] == ["interpolate", ["linear"], ["zoom"]] and dict(zip(w[3::2], w[4::2]))[14] >= 1.4   # was 0.9
    lab = lay["marine-depcnt-label"]
    assert lab["minzoom"] <= 10 and lab["layout"]["symbol-spacing"] <= 250                  # was z12, 350
    assert lab["paint"]["text-halo-width"] >= 1.5
    for sid in ("marine-soundg", "marine-soundg-drying"):
        sz = lay[sid]["layout"]["text-size"]
        assert dict(zip(sz[3::2], sz[4::2]))[14] >= 13                                     # was 11
    # darker than before by day (luminance), lighter by night: contrast with the 3-6 ft band up
    assert _cr(MS.DAY["contour"], "#87aedb") > _cr("#6f8fae", "#87aedb") + 1
    assert _cr(MS.NIGHT["contour"], "#1d3a5a") > _cr("#3e5878", "#1d3a5a") + 1
    # published: never inferred, no visibility none, the same filters as before (nothing hidden)
    for lid in ("marine-depcnt", "marine-depcnt-label", "marine-soundg", "marine-soundg-drying"):
        assert not lay[lid]["metadata"].get(G.INFERRED) and lay[lid].get("layout", {}).get("visibility") != "none"
        assert "maxzoom" not in lay[lid]
    assert "filter" not in lay["marine-depcnt"] and "filter" not in lay["marine-depcnt-label"]
    assert lay["marine-soundg"]["filter"] == [">=", ["coalesce", ["get", "depth_ft"], 0], 0]
    assert lay["marine-soundg-drying"]["filter"] == ["<", ["coalesce", ["get", "depth_ft"], 0], 0]
    terr = {l["id"]: l for f in G.load_fragments() if f["group"] == "terrain" for l in f["layers"]}
    assert terr["lake-depcnt-label"]["minzoom"] <= 10 and terr["lake-depcnt"]["paint"]["line-color"] == "#2f5680"
    assert not any(terr[k]["metadata"].get(G.INFERRED) for k in ("lake-depare", "lake-depcnt", "lake-depcnt-label"))


def test_viewer_one_view_groups_match_boating_and_hiking():
    """Owner, 2026-12-04: one view, Boating and Hiking together. app.js carries the union (Imagery excluded: it has
    its own switch) so packs built with older preset lists draw the full view; it must equal presets.yaml."""
    import json
    import re
    from pathlib import Path
    import yaml
    root = Path(__file__).resolve().parents[1]
    js = (root / "src/gisnav/viewer/app.js").read_text(encoding="utf-8")
    got = json.loads(re.search(r"const ONE_VIEW_GROUPS = new Set\((\[.*?\])\);", js).group(1))
    want = []
    for p in yaml.safe_load((root / "src/gisnav/config/presets.yaml").read_text(encoding="utf-8"))["presets"]:
        if p["id"] in ("boating", "hiking"):
            want += [g for g in p["groups"] if g != "Imagery" and g not in want]
    assert got == want
