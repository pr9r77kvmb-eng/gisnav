"""Imagery module tests (workstream E). Fast tests need no network or data; slow ones hit the STAC API."""
import json
from pathlib import Path

import numpy as np
import pytest

from gisnav.imagery import extrapolate as EX
from gisnav.imagery import gdalio, sizing as S, tiles as T

FRAGMENT = Path(__file__).resolve().parents[1] / "src" / "gisnav" / "style" / "fragments" / "imagery.json"


def _tile(seed=0, alpha=255):
    rng = np.random.default_rng(seed)
    base = np.linspace(0, 255, 256, dtype=np.float32)
    img = np.stack([np.tile(base, (256, 1)), np.tile(base[:, None], (1, 256)), np.full((256, 256), 90, np.float32)], axis=2)
    img = np.clip(img + rng.normal(0, 6, img.shape), 0, 255).astype(np.uint8)
    return np.concatenate([img, np.full((256, 256, 1), alpha, np.uint8)], axis=2)


def test_tile_math():
    # one z15 tile is four z16 tiles and 16 z17 tiles; ground area shrinks with latitude
    assert T.res(15) * 2 == pytest.approx(T.res(14))
    x0, y0, x1, y1 = T.tile_range([-110.90, 43.40, -110.55, 43.90], 15)
    assert x1 > x0 and y1 > y0
    b = T.tile_lonlat_bbox(15, x0, y0)
    assert b[0] <= -110.90 and b[3] >= 43.90
    assert T.tile_area_km2(15, y0) < T.tile_area_km2(15, 13700)   # a Wyoming tile has less ground area than a Florida one
    # equator tile area ~ (res*256)^2
    mid = 2 ** 14
    assert T.tile_area_km2(15, mid) == pytest.approx((T.res(15) * 256) ** 2 / 1e6, rel=0.01)


def test_reduce_level_alpha_weighted():
    t = _tile(alpha=255)
    parents = T.reduce_level({(2, 2): t})
    assert list(parents) == [(1, 1)]
    p = parents[(1, 1)]
    # only one child present: that child covers one quadrant at full alpha, the rest empty
    assert p[..., 3].max() == 255 and p[:128, :128, 3].min() == 255 and p[128:, :, 3].max() == 0
    assert T.reduce_level({}) == {}


def test_encodings_and_quality():
    t = _tile()
    sizes = {e: len(T.encode(t, e)) for e in ("jpeg75", "jpeg85", "webp75", "webp85", "png")}
    assert sizes["jpeg75"] < sizes["jpeg85"] and sizes["webp75"] < sizes["webp85"] and sizes["png"] > sizes["jpeg85"]
    src = t[..., :3]
    dec = T.decode(T.encode(t, "jpeg85"))
    s = T.ssim(src, dec)
    assert 0.5 < s < 1.0 and T.psnr(src, dec) > 28
    assert T.ssim(src, src) == pytest.approx(1.0)


def test_masked_tile_keeps_alpha_in_webp_only():
    t = _tile()
    t[:, :128, 3] = 0
    from PIL import Image
    import io
    w = Image.open(io.BytesIO(T.encode(t, "webp85")))
    assert w.mode == "RGBA" and np.asarray(w)[:, :128, 3].max() == 0
    j = Image.open(io.BytesIO(T.encode(t, "jpeg85")))
    assert j.mode == "RGB"   # JPEG cannot carry the mask: shallow layer must use WebP/PNG


def test_pmtiles_roundtrip(tmp_path):
    from pmtiles.reader import MmapSource, Reader
    t = _tile()
    blobs = {(14, 3, 4): T.encode(t, "webp85"), (15, 6, 8): T.encode(t, "webp85")}
    p = tmp_path / "x.pmtiles"
    T.write_pmtiles(p, blobs, "WEBP", [-110.9, 43.4, -110.55, 43.9], {"name": "t"})
    with open(p, "rb") as f:
        r = Reader(MmapSource(f))
        h = r.header()
        assert h["min_zoom"] == 14 and h["max_zoom"] == 15
        assert h["tile_type"].name == "WEBP"
        assert r.get(14, 3, 4) == blobs[(14, 3, 4)]
        assert r.get(15, 0, 0) is None


def test_curl_trace_byte_parser():
    trace = "\n".join([
        "> HEAD /a.tif?sig=1 HTTP/1.1", "", "< HTTP/1.1 200 OK", "", "< Content-Length: 400000000", "",
        "> GET /a.tif HTTP/1.1", "", "Range: bytes=0-16383", "", "< HTTP/1.1 206 Partial Content", "",
        "> GET /a.tif HTTP/1.1", "", "Range: bytes=1000-1999,5000-5999", "",
    ])
    assert gdalio.parse_bytes(trace) == (16384 + 1000 + 1000, 2)   # HEAD's Content-Length is not a download


def test_choose_encoding_prefers_smallest_not_worse_than_jpeg85():
    def q(s):
        return {"ssim_mean": s, "ssim_min": s, "psnr_mean": 35, "n": 3}
    m = {"sizes_bytes": {14: {"jpeg75": 80, "jpeg85": 100, "webp75": 60, "webp85": 90},
                         15: {"jpeg75": 80, "jpeg85": 100, "webp75": 60, "webp85": 90}},
         "quality": {14: {"jpeg75": q(.90), "jpeg85": q(.93), "webp75": q(.91), "webp85": q(.94)}}}
    c = S.choose_encoding(m)
    assert c["chosen"] == "webp85"    # webp75 is smaller but worse than JPEG q85 by more than the tolerance


def test_cumulative_projection():
    d = {z: {"mean": 1000.0 * 2 ** (z - 10)} for z in range(10, 18)}
    out = EX.cumulative(10.0, d)
    assert out[14] == pytest.approx(10 * 1000 * (1 + 2 + 4 + 8 + 16))
    assert out[17] > out[16] > out[15] > out[14]


def test_box_area():
    assert EX.box_area_km2([-110.90, 43.40, -110.55, 43.90]) == pytest.approx(1600, rel=0.05)


def test_style_fragment():
    frag = json.loads(FRAGMENT.read_text(encoding="utf-8"))
    assert frag["group"] == "imagery"
    assert "imagery-shallow" in frag["sources"]
    for lyr in frag["layers"]:
        md = lyr["metadata"]
        assert md["gisnav:order"] == 200 and md["gisnav:group"] and md["gisnav:display"] in ("base", "standard", "full")
        assert lyr["source"] in frag["sources"]
        assert frag["sources"][lyr["source"]]["url"].startswith("pmtiles://{PACK}/tiles/")
        assert lyr["id"] in frag["night"]


@pytest.mark.slow
def test_stac_latest_naip_sub_boxes():
    from gisnav.imagery import stac
    for bbox, state in (([-110.90, 43.40, -110.55, 43.90], "wy"), ([-80.45, 25.25, -80.10, 25.80], "fl")):
        items = stac.latest_items(bbox)
        assert items and {i["state"] for i in items} == {state}
        assert len({i["year"] for i in items}) == 1
