"""Checks on built packs under packs/ (skipped when no pack is built)."""
import json

import pytest

from gisnav import manifest, paths, regions

PACKS = sorted(p for p in paths.PACKS.glob("*/manifest.json")) if paths.PACKS.exists() else []
pytestmark = pytest.mark.pack
EPS = 0.01  # degrees; writers may round header bounds outward


def _header(path):
    from pmtiles.reader import MmapSource, Reader
    with open(path, "rb") as f:
        return Reader(MmapSource(f)).header()


@pytest.mark.skipif(not PACKS, reason="no built packs")
@pytest.mark.parametrize("mpath", PACKS, ids=[p.parent.name for p in PACKS])
def test_manifest_validates_and_hashes_match(mpath):
    m = json.loads(mpath.read_text(encoding="utf-8"))
    manifest.validate(m)
    for f in m["files"]:
        p = mpath.parent / f["path"]
        assert p.stat().st_size == f["size_bytes"], f["path"]
        assert manifest.sha256(p) == f["sha256"], f["path"]
    assert m["total_bytes"] == sum(f["size_bytes"] for f in m["files"])


@pytest.mark.skipif(not PACKS, reason="no built packs")
@pytest.mark.parametrize("mpath", PACKS, ids=[p.parent.name for p in PACKS])
def test_pmtiles_bounds_inside_region(mpath):
    m = json.loads(mpath.read_text(encoding="utf-8"))
    box = regions.get(m["region"]["id"]).box.bbox
    for layer in m["layers"]:
        w, s_, e, n = box
        if layer["id"] == "channels":
            # the offshore passages (owner, 2026-12-04) run whole in both packs: Haulover Inlet to Bimini and West End
            # leave South Florida's box; nothing else may
            from gisnav import channels as CH
            for f in json.loads(CH.PASSAGES.read_text(encoding="utf-8"))["features"]:
                xs = [c[0] for c in f["geometry"]["coordinates"]]
                ys = [c[1] for c in f["geometry"]["coordinates"]]
                if max(xs) >= w and min(xs) <= e and max(ys) >= s_ and min(ys) <= n:
                    w, s_, e, n = min(w, min(xs)), min(s_, min(ys)), max(e, max(xs)), max(n, max(ys))
        h = _header(mpath.parent / layer["file"])
        bw, bs, be, bn = (h["min_lon_e7"] / 1e7, h["min_lat_e7"] / 1e7, h["max_lon_e7"] / 1e7, h["max_lat_e7"] / 1e7)
        assert w - EPS <= bw < be <= e + EPS and s_ - EPS <= bs < bn <= n + EPS, (layer["id"], (bw, bs, be, bn))
        assert h["min_zoom"] == layer["minzoom"] and h["max_zoom"] == layer["maxzoom"], layer["id"]


@pytest.mark.skipif(not PACKS, reason="no built packs")
@pytest.mark.parametrize("mpath", PACKS, ids=[p.parent.name for p in PACKS])
def test_style_sources_exist_and_no_disclaimer(mpath):
    m = json.loads(mpath.read_text(encoding="utf-8"))
    files = {f["path"] for f in m["files"]}
    for st in m["styles"]:
        style = json.loads((mpath.parent / st["file"]).read_text(encoding="utf-8"))
        assert "not for navigation" not in json.dumps(style).lower()     # owner ruling 2026-11-29
        for sid, src in style["sources"].items():
            url = src.get("url", "")
            if url.startswith("pmtiles://{PACK}/"):
                assert url.removeprefix("pmtiles://{PACK}/") in files, (st["file"], sid)


@pytest.mark.skipif(not PACKS, reason="no built packs")
@pytest.mark.parametrize("mpath", PACKS, ids=[p.parent.name for p in PACKS])
def test_marine_pack_carries_cell_editions(mpath):
    m = json.loads(mpath.read_text(encoding="utf-8"))
    if not any(layer["id"] == "marine" for layer in m["layers"]):
        pytest.skip("no marine layer")
    enc = next(s for s in m["sources"] if s["id"] == "noaa-enc")
    assert len(enc.get("cells", [])) > 0
    assert all(c["edition"] and c["update"] is not None for c in enc["cells"])


@pytest.mark.skipif(not PACKS, reason="no built packs")
@pytest.mark.parametrize("mpath", PACKS, ids=[p.parent.name for p in PACKS])
def test_day_style_only(mpath):
    """Night mode removed (owner, 2026-12-01; 0012): packs ship styles/day.json only."""
    m = json.loads(mpath.read_text(encoding="utf-8"))
    assert [s["palette"] for s in m["styles"]] == ["day"]
    assert not any(f["path"].startswith("styles/") and f["path"] != "styles/day.json" for f in m["files"])
