"""OrbView-3 imagery layer (decision 0033): registration, cloud test and colour numerics. No network, no scenes."""
import numpy as np
import pytest
from scipy.ndimage import gaussian_filter

from gisnav.imagery import orbview3 as O


def _texture(n=256, seed=0):
    return gaussian_filter(np.random.default_rng(seed).normal(size=(n + 80, n + 80)).astype(np.float32), 3)


@pytest.mark.parametrize("dx,dy", [(7, -4), (-12, 9), (0, 0), (3, 15)])
def test_phase_shift_recovers_a_known_shift(dx, dy):
    big = _texture()
    a = big[40:296, 40:296]
    b = big[40 - dy:296 - dy, 40 - dx:296 - dx]           # b is a moved by (dx, dy): right and down
    gx, gy, peak = O.phase_shift(a, b)
    assert gx == pytest.approx(dx, abs=0.2) and gy == pytest.approx(dy, abs=0.2)
    assert peak > O.MIN_PEAK


def test_phase_shift_gives_no_clear_peak_on_unrelated_pictures():
    _, _, peak = O.phase_shift(_texture(seed=1)[:256, :256], _texture(seed=2)[:256, :256])
    assert peak < O.MIN_PEAK


def test_cloud_is_bright_where_the_sentinel_median_is_not():
    lin = (10.0, 0.0)                                      # counts -> reflectance x 10000
    #                deep water, cloud, bright sand, mangrove (NIR-bright in both), no Sentinel-2 value
    pan = np.array([30.0, 450.0, 330.0, 320.0, 450.0])
    s2 = np.array([250.0, 400.0, 2600.0, 2500.0, np.nan])
    assert O.cloud_test(pan, s2, lin).tolist() == [False, True, False, False, False]
    # a shadow (darker than the median) is not flagged: the pan only contributes detail finer than 10 m
    assert not O.cloud_test(np.array([20.0]), np.array([2500.0]), lin)[0]


def test_grow_is_a_disc():
    m = np.zeros((21, 21), bool)
    m[10, 10] = True
    g = O.grow(m, 5)
    assert g[10, 15] and g[5, 10] and not g[5, 5] and not g[10, 16]
    assert g.sum() == 81                                   # lattice points within radius 5


def test_line_fit_ignores_the_bright_tail():
    rng = np.random.default_rng(0)
    x = rng.uniform(100, 400, 5000)
    y = 0.5 * x + 10 + rng.normal(0, 2, 5000)
    x[:300], y[:300] = rng.uniform(900, 2000, 300), 60.0   # cloud: bright in the scene, dark in the composite
    a, c = O.line_fit(x, y)
    assert a == pytest.approx(0.5, abs=0.02) and c == pytest.approx(10, abs=5)


def test_pan_colour_keeps_the_composite_and_adds_detail_within_limits():
    n = 128
    ref = np.zeros((n, n, 4), np.uint8)
    ref[..., :3], ref[..., 3] = (60, 140, 150), 255
    pan = np.full((1, n, n), 400, np.uint16)
    pan[0, ::2] += 80                                      # 1 px stripes: detail far finer than 10 m
    pan[0, 60:68, 60:68] = 2000                            # a small very bright object: limited by RATIO
    s2pan = np.full((n // 8, n // 8), 500.0, np.float32)
    rgb, cloud = O.colour(pan, ref, s2pan, {"dark": 150.0, "lin": [1.0, 0.0]}, px_m=1.0)   # too dim on the line to be cloud
    assert not cloud.any()
    flat = rgb[10:40, 10:40].reshape(-1, 3).astype(float)
    assert np.allclose(flat.mean(axis=0), (60, 140, 150), atol=3)          # the mean colour is the composite's
    assert flat[:, 1].std() > 5                                             # the stripes are in
    assert rgb.max() <= int(150 * O.RATIO[1]) + 1


def test_only_pan_scenes_are_drawn_and_scene_ids_are_well_formed():
    assert {O.kind(e) for e, _ in O.SCENES} == {"P", "M"}
    assert all(len(e) == 43 and e.startswith("3V") for e, _ in O.SCENES) and len({e for e, _ in O.SCENES}) == 12
    assert O.drawn({"kind": "P", "cal": {"ok": True}}) and not O.drawn({"kind": "M", "cal": {"ok": True}})
    assert not O.drawn({"kind": "P", "cal": {"ok": False}})


def test_style_draws_orbview_between_sentinel_and_the_noaa_aerials():
    from gisnav.style import compose
    st = compose("bahamas", "day", {"imagery-s2", "imagery-orbview3", "imagery-noaa"}, groups=["imagery"])
    ids = [l["id"] for l in st["layers"] if l["id"].startswith("imagery")]
    assert ids == ["imagery-s2", "imagery-orbview3", "imagery-noaa"]
    src = st["sources"]["imagery-orbview3"]
    assert (src["minzoom"], src["maxzoom"]) == (O.ZMIN, O.ZMAX) and src["attribution"] == O.ATTRIBUTION
