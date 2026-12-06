"""Composite imagery layer (decision 0036): detail ratio, gates, registration, cloud mask, style and manifest entry.
Synthetic arrays only: no mosaic, no pack."""
import json

import jsonschema
import numpy as np
import pytest
from scipy.ndimage import gaussian_filter, maximum_filter

from gisnav import paths
from gisnav.imagery import composite as C
from gisnav.imagery import orbview3 as O

N = 512                 # two by two z15 tiles
PX_M = 4.3              # a z15 pixel at 25.7 N


def _texture(n=N, seed=0, sig=1.5, margin=40):
    t = gaussian_filter(np.random.default_rng(seed).normal(size=(n + 2 * margin, n + 2 * margin)), sig)
    return (t / t.std()).astype(np.float32)


def _rgba(tex, base=(60, 140, 150), amp=0.15):
    a = np.zeros(tex.shape + (4,), np.uint8)
    a[..., :3] = np.clip(np.array(base, np.float32) * (1 + amp * tex[..., None]), 0, 255).astype(np.uint8)
    a[..., 3] = 255
    return a


def _crop(t, dx=0, dy=0, m=40):
    """The n x n window of a margin-padded texture, its content moved right by dx and down by dy."""
    return t[m - dy:m - dy + N, m - dx:m - dx + N]


# ---------------------------------------------------------------- detail ratio

def test_detail_ratio_keeps_fine_detail_and_is_one_on_flat_and_outside():
    a = np.zeros((128, 128, 4), np.uint8)
    a[..., :3], a[..., 3] = 120, 255
    a[::2, :, :3] = 150                                 # 1 px stripes: far finer than the 6 m blur
    a[60:64, 60:64, :3] = 255                           # a small bright object
    a[:, 100:, 3] = 0                                   # transparent strip
    r, ok = C.detail(a, C.DETAIL_M / 1.0)
    assert not ok[:, 100:].any() and np.all(r[:, 100:] == 1.0)
    inner = r[10:50, 10:50]
    assert inner.mean() == pytest.approx(1.0, abs=0.02)          # detail only: the mean brightness is unchanged
    assert inner[::2].mean() > 1.05 and inner[1::2].mean() < 0.95
    assert r.min() >= C.RATIO[0] and r.max() <= C.RATIO[1]


def test_detail_ratio_of_a_flat_picture_is_one():
    a = np.zeros((64, 64, 4), np.uint8)
    a[..., :3], a[..., 3] = (40, 120, 130), 255
    r, _ = C.detail(a, 2.0)
    assert np.allclose(r, 1.0, atol=1e-3)


# ---------------------------------------------------------------- gates

def test_agree_null_case_and_identity():
    rng = np.random.default_rng(3)
    a = gaussian_filter(rng.normal(size=(256, 256)), C.GATE_SIG)
    b = gaussian_filter(rng.normal(size=(256, 256)), C.GATE_SIG)
    ok = np.ones((256, 256), bool)
    assert abs(C.agree(a, ok, b, ok)) < 0.1 < C.MIN_AGREE              # unrelated pictures do not pass
    assert C.agree(a, ok, a, ok) == pytest.approx(1.0)
    few = np.zeros_like(ok)
    few[:40] = True                                                     # under a fifth of the tile in common
    assert C.agree(a, few, a, ok) is None


def test_blend_uses_agreeing_detail_and_rejects_an_unrelated_picture():
    tex = _texture(seed=1)
    ref = _rgba(gaussian_filter(_crop(tex), 2.5))       # Sentinel-2: the same scene, soft
    pl = _rgba(_crop(tex))                              # mosaic: the scene, sharp, on the same grid
    alpha = np.full((N, N), 255, np.uint8)
    same = _rgba(_crop(tex), amp=0.2)                   # OrbView-3 showing the same bottom
    other = _rgba(_crop(_texture(seed=9)), amp=0.2)     # OrbView-3 showing another bottom (moved sand, cloud)
    _, st = C.blend(ref, alpha, pl, {"imagery-orbview3": same}, PX_M)
    assert st["gates"]["imagery-orbview3"] == [4, 4] and st["share"]["orbview3"] > 0.99
    _, st = C.blend(ref, alpha, pl, {"imagery-orbview3": other}, PX_M)
    assert st["gates"]["imagery-orbview3"] == [0, 4]
    assert st["share"]["orbview3"] == 0.0 and st["share"]["planet"] > 0.99


def test_blend_keeps_the_reference_colour_and_puts_noaa_over_orbview():
    tex = _texture(seed=2)
    ref = _rgba(gaussian_filter(_crop(tex), 2.5))
    pl = _rgba(_crop(tex))
    alpha = np.full((N, N), 255, np.uint8)
    alpha[:, :64] = 0                                   # land
    hi = {"imagery-orbview3": _rgba(_crop(tex)), "imagery-noaa": _rgba(_crop(tex))}
    out, st = C.blend(ref, alpha, pl, hi, PX_M)
    assert st["share"]["noaa"] > 0.99 and st["share"]["orbview3"] == 0.0
    assert np.all(out[:, :64, 3] == 0) and np.all(out[:, 64:, 3] == 255)
    diff = out[:, 64:, :3].astype(float).mean(axis=(0, 1)) - ref[:, 64:, :3].astype(float).mean(axis=(0, 1))
    assert np.all(np.abs(diff) < 2.0)                   # colour and brightness are the reference's


# ---------------------------------------------------------------- registration

@pytest.mark.parametrize("dx,dy", [(3, 2), (-2, 4), (0, 0)])
def test_align_finds_the_mosaic_shift_with_the_right_sign_and_moves_it_back(dx, dy):
    tex = _texture(seed=4, sig=2.0)
    ref = _rgba(_crop(tex))
    pl = _rgba(_crop(tex, dx, dy))                      # the mosaic sits dx right and dy down of the reference
    pr, pok = C.detail(pl, 1.4)
    rr, _ = C.detail(ref, 1.4)
    moved, mok, (gx, gy, clear) = C.align(pr, pok, ref, pl)
    assert clear and gx == pytest.approx(dx, abs=0.2) and gy == pytest.approx(dy, abs=0.2)
    s = np.s_[20:-20, 20:-20]
    ok = np.ones_like(rr[s], bool)
    assert C.agree(moved[s], ok, rr[s], ok) > 0.95                     # back on the reference grid
    if dx or dy:
        assert C.agree(pr[s], ok, rr[s], ok) < 0.6                      # unmoved it was not


def test_align_falls_back_to_the_median_shift_without_a_clear_peak():
    ref = _rgba(_crop(_texture(seed=5)))
    pl = _rgba(_crop(_texture(seed=6)))
    pr, pok = C.detail(pl, 1.4)
    _, _, (gx, gy, clear) = C.align(pr, pok, ref, pl)
    assert not clear and (gx, gy) == C.SHIFT0


# ---------------------------------------------------------------- cloud mask

@pytest.mark.parametrize("r", [2, 9, 23])
def test_grow_equals_a_disc_maximum_filter(r):
    m = np.random.default_rng(r).random((96, 96)) > 0.995
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    disc = maximum_filter(m.astype(np.uint8), footprint=(xx * xx + yy * yy <= r * r)).astype(bool)
    assert np.array_equal(C.grow(m, r), disc)


def test_mosaic_cloud_finds_a_white_cumulus_and_not_bright_cyan_water():
    tex = _texture(seed=7)
    ref = _rgba(gaussian_filter(_crop(tex), 2.5))
    pl = _rgba(_crop(tex))
    water = np.ones((N, N), bool)
    assert not C.mosaic_cloud(pl, ref, water, PX_M).any()
    cyan = pl.copy()
    cyan[200:300, 200:300, :3] = (90, 230, 240)          # bright but saturated: shallow sand under clear water
    assert not C.mosaic_cloud(cyan, ref, water, PX_M).any()
    cloud = pl.copy()
    cloud[200:300, 200:300, :3] = 235                    # white, far brighter than the median
    m = C.mosaic_cloud(cloud, ref, water, PX_M)
    assert m[250, 250] and m[200:300, 200:300].all()
    g = int(round(C.GROW_M / PX_M))                      # grown by about 150 m
    assert m[250, 300 + g - 8] and not m[250, min(N - 1, 300 + g + 12)]


# ---------------------------------------------------------------- style and manifest

def test_style_draws_the_composite_above_sentinel_and_under_orbview_and_noaa():
    from gisnav.style import compose
    ids = {"imagery-s2", "imagery-composite", "imagery-orbview3", "imagery-noaa"}
    st = compose("bahamas", "day", ids, groups=["imagery"])
    order = [lyr["id"] for lyr in st["layers"] if lyr["id"].startswith("imagery")]
    assert order == ["imagery-s2", "imagery-composite", "imagery-orbview3", "imagery-noaa"]
    src = st["sources"]["imagery-composite"]
    assert (src["minzoom"], src["maxzoom"]) == (C.ZMIN, C.ZMAX) == (15, 15)
    assert src["attribution"] == C.attribution()
    assert "Planet" in src["attribution"] and "CC BY-NC-SA 4.0" in src["attribution"]
    for other in ("imagery-s2", "imagery-orbview3", "imagery-noaa"):
        assert st["sources"][other]["attribution"] in src["attribution"]
        assert "NC" not in st["sources"][other]["attribution"]          # the free layers keep no NC term


def test_layer_entry_is_optional_marks_the_licence_and_fits_the_schema():
    rep = {"km2": 1234.5, "detail_share": {"none": 0.01, "planet": 0.9, "orbview3": 0.04, "noaa": 0.05}}
    lyr = C.layer_entry(rep, [-80.0, 20.9, -72.7, 27.5])
    assert lyr["optional"] is True and "CC BY-NC-SA 4.0" in lyr["licence"]
    assert C.MOSAIC_SOURCE_ID in lyr["sources"] and "sentinel-2" in lyr["sources"]
    schema = json.loads((paths.REPO / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    item = schema["properties"]["layers"]["items"]
    jsonschema.validate({**lyr, "size_bytes": 1, "sha256": "0" * 64},
                        {**item, "$defs": schema["$defs"]})
    src = C.source_entry()
    jsonschema.validate(src, {**schema["properties"]["sources"]["items"], "$defs": schema["$defs"]})
    assert "non-commercial" in src["licence"]


def test_constants_follow_decision_0036():
    assert (C.ZMIN, C.ZMAX, C.BLOCK_Z) == (15, 15, 13)
    assert C.DETAIL_M == 6.0 and C.RATIO == O.RATIO and C.MIN_AGREE == 0.3 and C.GATE_SIG == 2.0
    assert C.GROW_M == O.CLOUD_GROW_M


def test_pack_index_matches_pmtiles_reader(tmp_path, monkeypatch):
    """The per-process tile-index cache returns the same bytes as pmtiles' Reader.get, through leaf directories,
    runs of identical tiles and misses, and reopens a rewritten file."""
    from pmtiles.reader import MmapSource, Reader
    from gisnav.imagery import composite as C
    from gisnav.imagery import tiles as T
    rng = np.random.default_rng(1)
    blobs = {}
    for x in range(200):
        for y in range(200):                  # ~32,000 sparse entries of random size: forces leaf directories
            if rng.random() < 0.8:
                blobs[(15, 9000 + x, 14000 + y)] = (b"same" if (x + y) % 7 == 0
                                                    else rng.bytes(int(rng.integers(1, 300))))
    f = tmp_path / "a.pmtiles"
    T.write_pmtiles(f, blobs, "WEBP", [-80, 20, -79, 21], {})
    monkeypatch.setattr(C._PackIndex, "LEAVES", 2)    # exercise eviction
    ix = C.pack_index(f)
    assert ix.h["leaf_directory_length"] > 0
    with open(f, "rb") as fh:
        rd = Reader(MmapSource(fh))
        for x, y in rng.integers(-2, 202, (300, 2)).tolist() + [(0, 0), (199, 199)]:
            assert ix.get(15, 9000 + x, 14000 + y) == rd.get(15, 9000 + x, 14000 + y)
    assert C.pack_index(f) is ix
    T.write_pmtiles(f, {(15, 1, 1): b"new"}, "WEBP", [-80, 20, -79, 21], {})
    ix2 = C.pack_index(f)
    assert ix2 is not ix and ix2.get(15, 1, 1) == b"new" and ix2.get(15, 9000, 14000) is None
