"""Opt-in GPU filters (gisnav.gpu) for the composite imagery: CPU by default, CPU fallback, and the GPU output
against the CPU's. Tolerance: the blended RGBA (before WebP) within 1 of 255 per channel, at most 0.1 % of values
differing, the same gate decisions (on 6 real blocks of MGRS tile 18RTQ the measured run gave max 1 in 0.0016 % of
values). The GPU tests skip without CuPy and a CUDA device (the conda env has neither; run them with the `gpu` extra)."""
import warnings

import numpy as np
import pytest
import scipy.ndimage as nd
from scipy.ndimage import gaussian_filter

from gisnav import gpu
from gisnav.imagery import composite as C

N = 1024                # one z13 block at z15, as the build
PX_M = 4.3


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(gpu, "_state", {})
    yield


def _have_gpu() -> bool:
    try:
        import cupy as cp
        return cp.cuda.runtime.getDeviceCount() > 0
    except Exception:
        return False


needs_gpu = pytest.mark.skipif(not _have_gpu(), reason="needs CuPy and a CUDA device (pip install cupy-cuda12x[ctk])")


def _scene(seed: int):
    """Real-like block: soft reference, sharp mosaic with a white cloud, NOAA detail on half, land strip."""
    rng = np.random.default_rng(seed)
    tex = gaussian_filter(rng.normal(size=(N, N)), 1.5)
    tex = (tex / tex.std()).astype(np.float32)

    def rgba(t, base=(60, 140, 150), amp=0.15):
        a = np.zeros((N, N, 4), np.uint8)
        a[..., :3] = np.clip(np.array(base, np.float32) * (1 + amp * t[..., None]), 0, 255).astype(np.uint8)
        a[..., 3] = 255
        return a
    ref = rgba(gaussian_filter(tex, 2.5))
    pl = rgba(np.roll(tex, (1, 2), axis=(0, 1)))
    pl[300:420, 500:640, :3] = 245                                      # cumulus in the mosaic
    noaa = rgba(tex, amp=0.2)
    noaa[:, : N // 2, 3] = 0                                            # NOAA covers the east half only
    alpha = np.full((N, N), 255, np.uint8)
    alpha[:, :80] = 0                                                   # land
    return ref, alpha, pl, {"imagery-noaa": noaa}


def test_cpu_is_the_default(monkeypatch):
    monkeypatch.delenv(gpu.ENV, raising=False)
    ndi = gpu.ndimage()
    assert ndi.gpu is False
    assert ndi.gaussian_filter is nd.gaussian_filter and ndi.shift is nd.shift
    assert ndi.distance_transform_edt is nd.distance_transform_edt


def test_requested_without_cupy_falls_back_to_the_cpu_with_a_warning(monkeypatch):
    import sys
    monkeypatch.setenv(gpu.ENV, "1")
    monkeypatch.setitem(sys.modules, "cupy", None)                      # import cupy raises ImportError
    with pytest.warns(RuntimeWarning, match="running on the CPU"):
        ndi = gpu.ndimage()
    assert ndi.gpu is False and ndi.gaussian_filter is nd.gaussian_filter
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert gpu.ndimage().gpu is False                               # warned once per process


def test_composite_gpu_flag_sets_the_setting_before_the_pool(monkeypatch):
    monkeypatch.setenv(gpu.ENV, "0")                                    # recorded, so teardown removes main's "1"
    seen = {}
    monkeypatch.setattr(C, "build", lambda workers, log: seen.setdefault("env", gpu.enabled()))
    C.main(["build", "--gpu"])
    assert seen["env"] is True


def test_blend_without_the_setting_is_unchanged(monkeypatch):
    """The CPU path through gisnav.gpu is scipy itself: bit-identical to calling scipy directly."""
    monkeypatch.delenv(gpu.ENV, raising=False)
    ref, alpha, pl, hi = _scene(0)
    a, sa = C.blend(ref, alpha, pl, hi, PX_M)
    r, ok = C.detail(pl, 6.0 / PX_M)
    lum = C.luma(pl)
    w = gaussian_filter(ok.astype(np.float32), 6.0 / PX_M)
    low = gaussian_filter(np.where(ok, lum, 0), 6.0 / PX_M) / np.maximum(w, 1e-3)
    want = np.where(ok, np.clip(np.maximum(lum, 1.0) / np.maximum(low, 1.0), *C.RATIO), 1.0).astype(np.float32)
    assert np.array_equal(r, want)
    assert a.shape == (N, N, 4) and sa["gates"]["imagery-noaa"][1] > 0


@needs_gpu
@pytest.mark.parametrize("seed", [0, 1])
def test_gpu_blend_matches_the_cpu_within_one_level(monkeypatch, seed):
    ref, alpha, pl, hi = _scene(seed)
    monkeypatch.delenv(gpu.ENV, raising=False)
    cpu, scpu = C.blend(ref, alpha, pl, hi, PX_M)
    monkeypatch.setenv(gpu.ENV, "1")
    assert gpu.ndimage().gpu is True
    g, sg = C.blend(ref, alpha, pl, hi, PX_M)
    d = np.abs(cpu.astype(int) - g.astype(int))
    assert d.max() <= 1
    assert (d > 0).mean() <= 1e-3
    assert np.array_equal(cpu[..., 3], g[..., 3])                       # alpha is never filtered
    assert sg["gates"] == scpu["gates"] and sg["shift_px"] == scpu["shift_px"]
    for k, v in scpu["share"].items():
        assert sg["share"][k] == pytest.approx(v, abs=1e-3)


@needs_gpu
def test_gpu_filters_match_scipy(monkeypatch):
    monkeypatch.setenv(gpu.ENV, "1")
    ndi = gpu.ndimage()
    rng = np.random.default_rng(5)
    a = rng.normal(size=(512, 512)).astype(np.float32)
    assert np.abs(ndi.gaussian_filter(a, 2.0) - nd.gaussian_filter(a, 2.0)).max() < 1e-5
    s_g = ndi.shift(a, (0.96, 1.4), order=3, mode="nearest")
    assert np.abs(s_g - nd.shift(a, (0.96, 1.4), order=3, mode="nearest")).max() < 1e-3    # spline prefilter rounding, unit-variance input
    m = rng.random((512, 512)) > 0.999
    assert np.array_equal(ndi.distance_transform_edt(~m) <= 9.0, nd.distance_transform_edt(~m) <= 9.0)
    small = a[:64, :64]                                                 # under MIN_SIZE: scipy itself
    assert np.array_equal(ndi.gaussian_filter(small, 2.0), nd.gaussian_filter(small, 2.0))
