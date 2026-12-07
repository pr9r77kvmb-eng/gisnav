"""The owner's South Bight lines (owner, 2026-12-07; scripts/oneoff/owner_lines_south_bight_2026_12_07.py): six
owner-channel lines snapped to the traced channel network from four georeferenced screenshots. The lines stay where the
sketch is, join where the owner drew them joining, and carry no depth (none stated). On a pack built with them (0.1.26),
the east-west crossing of Andros follows them."""
import json
import math
from pathlib import Path

import pytest

from gisnav import paths

CUR = paths.REPO / "curated" / "bahamas-channels-owner.geojson"
SKETCH = Path(__file__).parent / "fixtures" / "south-bight-owner-sketch.json"
IDS = ["entrance", "north-west-branch", "south-east-branch", "cross-link", "north-exit", "south-exit"]
K = (101_000.0, 110_700.0)            # metres per degree of lon / lat at 24 N


def _lines():
    o = json.loads(CUR.read_text(encoding="utf-8"))
    return {f["id"].removeprefix("own-andros-south-bight-"): f for f in o["features"]
            if f["id"].startswith("own-andros-south-bight-")}


def _m(a, b):
    return math.hypot((a[0] - b[0]) * K[0], (a[1] - b[1]) * K[1])


def _seg_dist(p, a, b):
    ax, ay, bx, by, px, py = a[0] * K[0], a[1] * K[1], b[0] * K[0], b[1] * K[1], p[0] * K[0], p[1] * K[1]
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _to_line(p, cs):
    return min(_seg_dist(p, a, b) for a, b in zip(cs[:-1], cs[1:]))


def test_six_owner_lines_without_a_depth():
    L = _lines()
    assert sorted(L) == sorted(IDS)
    for f in L.values():
        p = f["properties"]
        assert p["kind"] == "owner-channel" and p["source"] == "owner" and p["confidence"] == "owner"
        assert p["depth_ft"] is None and p["depth_m"] is None            # the owner stated none
        assert p["updated"] == p["imported"] == "2026-12-07"
        assert f["geometry"]["type"] == "LineString" and len(f["geometry"]["coordinates"]) >= 2
        for lo, la in f["geometry"]["coordinates"]:
            assert -78.0 < lo < -77.55 and 23.95 < la < 24.25              # Andros, the South Bight


def test_lines_join_where_the_owner_drew_them_joining():
    L = {k: f["geometry"]["coordinates"] for k, f in _lines().items()}
    split_tiamo = L["entrance"][-1]
    assert _m(L["north-west-branch"][0], split_tiamo) < 1 and _m(L["south-east-branch"][0], split_tiamo) < 1
    assert _to_line(L["north-west-branch"][-1], L["south-east-branch"]) < 10          # the bend
    split_west = L["south-east-branch"][-1]
    assert _m(L["north-exit"][0], split_west) < 1 and _m(L["south-exit"][0], split_west) < 1
    assert _to_line(L["cross-link"][0], L["north-west-branch"]) < 10
    assert _to_line(L["cross-link"][-1], L["south-east-branch"]) < 10
    # the exits end on the west coast of Andros (about 77.84 W here), the entrance starts off Driggs Hill
    assert L["north-exit"][-1][0] < -77.83 and L["south-exit"][-1][0] < -77.83
    assert L["entrance"][0][0] > -77.61 and L["entrance"][0][1] > 24.22


@pytest.mark.parametrize("lid", IDS)
def test_line_stays_on_the_sketch(lid):
    """Every vertex within 400 m of the owner's stroke (its centre line, every 5th point; georeferenced, the fit good to
    about 60 m at a screenshot's edge; the snap may leave the sketch by up to the 520 m corridor where deeper water or a
    traced piece runs beside it), and half the line within 90 m (measured at writing: max 320 m, median 72 m on the
    branches)."""
    sk = json.loads(SKETCH.read_text(encoding="utf-8"))["sketch"][lid]
    cs = _lines()[lid]["geometry"]["coordinates"]
    d = sorted(_to_line(p, sk) for p in cs)
    assert d[-1] < 400, d[-1]
    assert d[len(d) // 2] < 90, d[len(d) // 2]


RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
CONN = paths.PACKS / "bahamas" / "routing" / "connectors.pmtiles"


def _pack_has_lines() -> bool:
    """The pack's routing raster marks the entrance line's middle as a known channel (plane 4 = 0)."""
    if not RASTER.exists():
        return False
    import gzip

    import numpy as np
    from pmtiles.reader import MmapSource, Reader

    from gisnav import waterroute as W
    cs = _lines()["entrance"]["geometry"]["coordinates"]
    lo, la = cs[len(cs) // 2]
    gx, gy = W.global_cell(lo, la, 14)
    with RASTER.open("rb") as fh:
        d = Reader(MmapSource(fh)).get(14, gx // 256, gy // 256)
    if d is None:
        return False
    a = np.frombuffer(gzip.decompress(d), np.uint8)
    if a.size < 4 * 65536:
        return False
    win = a[3 * 65536:].reshape(-1, 256, 256)[0][max(0, gy % 256 - 2):gy % 256 + 3, max(0, gx % 256 - 2):gx % 256 + 3]
    return bool((win == 0).any())


@pytest.mark.slow
@pytest.mark.skipif(not _pack_has_lines(), reason="Bahamas pack built without the South Bight owner lines")
@pytest.mark.parametrize("ft", [3, 4])
def test_east_west_crossing_follows_the_owner_lines(ft):
    pytest.importorskip("playwright.sync_api")
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "sbc", paths.REPO / "scripts" / "oneoff" / "south_bight_cases_2026_12_07.py")
    sbc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sbc)
    from gisnav import routebench as RB
    c = next(c for c in sbc.cases() if c["ft"] == ft and c["name"].startswith("Driggs Hill -> open water west (north"))
    (r,) = RB.run_legs([tuple(c["pts"])], ft, RASTER, {}, connectors=CONN)
    assert r["found"], r["reason"]
    assert sbc.near_owner_km(r["coords"], sbc.owner_lines()) >= 0.5 * r["km"], r["km"]
    assert r["km"] < 52, r["km"]
