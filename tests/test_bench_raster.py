"""Aggregation of the Bahamas raster bench rows (gisnav.bench_raster report functions), on synthetic rows."""
from gisnav import bench_raster as B


def _row(z, x, cls, b90, b75, b65, sha, snap=None):
    r = {"src": "t", "z": z, "x": x, "y": 0, "cls": cls,
         "bytes": {"V_q90": b90, "V_q75": b75, "V_q65": b65}, "ssim": {"V_q75": 0.97, "V_q65": 0.95},
         "sha_V": sha}
    if snap:
        r["bytes"]["V_snap"] = 10
        r["ssim"]["V_snap"] = 0.99
        r["snap_V"] = snap
    return r


def test_option_bytes_quality_snap_dedup():
    sel = lambda z: "V"  # noqa: E731
    rows = [_row(15, 0, 1, 100, 60, 50, "a"), _row(15, 1, 3, 100, 60, 50, "b"),
            _row(15, 2, 4, 100, 60, 50, "b"), _row(15, 3, 4, 100, 60, 50, "c", snap="s"),
            _row(15, 4, 4, 100, 60, 50, "d", snap="s")]
    assert B.option_bytes(rows, sel)["bytes"] == 500
    c = B.option_bytes(rows, sel, by_class=True)
    assert c["bytes"] == 100 + 60 + 3 * 50          # P1 q90, P3 q75, P4 q65
    assert c["ssim"]["P1"]["mean"] == 1.0 and c["ssim"]["P4"]["mean"] == 0.95
    d = B.option_bytes(rows, sel, snap=True, dedup=True)
    assert d["bytes"] == 100 + 100 + 10             # "b" twice -> once; two snapped tiles share "s"
    assert d["unique"] == 3


def test_option_512_ratio():
    tiles = [_row(15, x, 1, 100, 60, 50, str(x)) for x in (0, 1)]
    joins = [{"kind": "512", "var": "V", "z": 14, "x": 0, "y": 0, "cls": 1, "bytes": {"q90": 150},
              "ssim": {"q90_vs_256q90": 0.99}}]
    e = B.option_512(tiles, joins, "V")
    assert e["bytes_256"] == 200 and e["ratio"] == 0.75
