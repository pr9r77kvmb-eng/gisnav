"""Opt-in GPU for the composite imagery's filters (GISNAV_GPU=1 or `composite build --gpu`); CPU is the default and the
fallback.

Only gisnav.imagery.composite uses it: there a timing on one real MGRS tile showed the GPU winning on wall time with the
output within 1 of 255 per channel before WebP (tests/test_gpu.py states the tolerance). The other heavy steps
(compaction, the depth mask, the routing grids) are not array-bound and stay on the CPU.

ndimage() gives gaussian_filter, shift and distance_transform_edt, numpy in and numpy out: scipy.ndimage, or CuPy's
versions when GISNAV_GPU=1 and CuPy finds a device (`pip install cupy-cuda12x[ctk]`, the `gpu` extra). The check runs
in the process that first filters, so a process pool's forked workers each start CUDA themselves. If CuPy is missing or
fails, the step warns once and runs on the CPU.
"""
from __future__ import annotations

import os
import warnings
from types import SimpleNamespace

ENV = "GISNAV_GPU"
MIN_SIZE = 128 * 128        # smaller arrays stay on the CPU: the copy to the device costs more than the filter
_state: dict = {}


def enabled() -> bool:
    return os.environ.get(ENV, "") == "1"


def _cupy():
    """(cupy, cupyx.scipy.ndimage) or None; tried once per process."""
    if "mods" not in _state:
        try:
            import cupy as cp
            import cupyx.scipy.ndimage as cnd
            if cp.cuda.runtime.getDeviceCount() < 1:
                raise RuntimeError("no CUDA device")
            cnd.gaussian_filter(cp.zeros((8, 8), cp.float32), 1.0)      # loads the CUDA libraries now, not mid-step
            _state["mods"] = (cp, cnd)
        except Exception as e:                                          # missing, no device, driver or library
            warnings.warn(f"{ENV}=1 but CuPy is unavailable ({type(e).__name__}: {e}); running on the CPU",
                          RuntimeWarning, stacklevel=3)
            _state["mods"] = None
    return _state["mods"]


def _gpu_fn(name: str, cpu, cp, cnd):
    gfn = getattr(cnd, name)

    def f(a, *args, **kw):
        import numpy as np
        a = np.asarray(a)
        if a.size < MIN_SIZE:
            return cpu(a, *args, **kw)
        return cp.asnumpy(gfn(cp.asarray(a), *args, **kw))
    f.__name__ = name
    return f


def ndimage():
    """Namespace with gaussian_filter, shift, distance_transform_edt (numpy arrays in and out)."""
    import scipy.ndimage as nd
    names = ("gaussian_filter", "shift", "distance_transform_edt")
    mods = _cupy() if enabled() else None
    if mods is None:
        return SimpleNamespace(gpu=False, **{n: getattr(nd, n) for n in names})
    return SimpleNamespace(gpu=True, **{n: _gpu_fn(n, getattr(nd, n), *mods) for n in names})
