"""Imagery trial, method A (task #1162), step 2: published satellite upscaling models on the trial's areas.

    flock /data/runner/locks/gpu-sr.lock PY scripts/oneoff/imagery_trial_a_published_2026_12_27.py MODEL WORK [--from s2|composite]
        [--areas O1 O2] [--samples 1] [--seed 0]

PY = WORK/venv/bin/python (torch). MODEL: sen2srlite | carn | ldsr | ldsr50 | esrgan1 | esrgan8. Reads WORK/area, WORK/utm (step 1).
Writes WORK/out/<MODEL>-<from>[-s<seed>]/<area>.tif: today's picture (bicubic) plus what the model adds to it, z17, RGB; and, with
--samples above 1, <area>-mean.tif and <area>-spread.npy (the standard deviation of the samples' log brightness).

--from s2: the Sentinel-2 median on its own 10 m grid, as the models were trained; --from composite: today's z15 composite
(Sentinel-2 colour, mosaic detail) taken as if it were a 10 m picture, which gives pixels of 1.2 m.
Weights are read as safetensors, as ONNX or with weights_only=True. Package code used: the network of sen2sr 0.8.5 (CC0) and
opensr-model 1.2.3 (MIT), unpacked and read first; the ESRGAN network is written out here from the paper's layout.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
import torch
import torch.nn as nn
import torch.nn.functional as F
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject

RIM = 32
TCI = 0.00099                    # reflectance of one count of the 8-bit picture: fitted, medians against reflectance, 9 crops, 0.00089 to 0.0011
DEV = "cuda"


# ---------------------------------------------------------------- models: (b, 4, h, w) reflectance R G B NIR -> (b, 3, sh, sw)

class RDB(nn.Module):
    def __init__(self, n=64, g=32):
        super().__init__()
        for i in range(1, 6):
            setattr(self, f"conv{i}", nn.Conv2d(n + (i - 1) * g, g if i < 5 else n, 3, 1, 1))

    def forward(self, x):
        c = [x]
        for i in range(1, 5):
            c.append(F.leaky_relu(getattr(self, f"conv{i}")(torch.cat(c, 1)), 0.2))
        return self.conv5(torch.cat(c, 1)) * 0.2 + x


class RRDB(nn.Module):
    def __init__(self):
        super().__init__()
        self.rdb1, self.rdb2, self.rdb3 = RDB(), RDB(), RDB()

    def forward(self, x):
        return self.rdb3(self.rdb2(self.rdb1(x))) * 0.2 + x


class ESRGAN(nn.Module):
    def __init__(self, n_in):
        super().__init__()
        self.conv_first = nn.Conv2d(n_in, 64, 3, 1, 1)
        self.body = nn.Sequential(*[RRDB() for _ in range(23)])
        for k, o in (("conv_body", 64), ("conv_up1", 64), ("conv_up2", 64), ("conv_hr", 64), ("conv_last", 3)):
            setattr(self, k, nn.Conv2d(64, o, 3, 1, 1))

    def forward(self, x):
        f = self.conv_first(x)
        f = f + self.conv_body(self.body(f))
        for c in (self.conv_up1, self.conv_up2):
            f = F.leaky_relu(c(F.interpolate(f, scale_factor=2, mode="nearest")), 0.2)
        return self.conv_last(F.leaky_relu(self.conv_hr(f), 0.2))


def load(name: str, work: Path):
    """(function, scale, tile size, batch)."""
    w = work / "weights"
    if name == "sen2srlite":
        from safetensors.torch import load_file
        spec = importlib.util.spec_from_file_location("cnn", work / "pkgs/s/sen2sr/models/opensr_baseline/cnn.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        net = m.CNNSR(4, 4, 24, 4, True, False, 6)
        net.load_state_dict(load_file(w / "sen2srlite.safetensors"))
        net.eval().to(DEV)
        mask = load_file(w / "sen2srlite_hc.safetensors")["weights"].to(DEV)

        def run(x):                                     # the published wrapper: low waves come from the input
            sr = net(x).clamp(min=0)
            up = F.interpolate(x, size=sr.shape[-2:], mode="bicubic", antialias=True)
            a, b = (torch.fft.fftshift(torch.fft.fftn(v, dim=(-2, -1))) for v in (sr, up))
            return torch.real(torch.fft.ifft2(torch.fft.ifftshift(b * mask + a * (1 - mask))))[:, :3]
        return run, 4, 128, 16
    if name == "carn":
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = 4
        s = ort.InferenceSession(str(w / "carn_x2.onnx"), so, providers=["CPUExecutionProvider"])

        def run(x):                                     # B02 B03 B04 B08 B05 B06 B07 B8A B11 B12, x 10000
            r, g, b, n = (x[:, i] for i in range(4))    # bands we do not hold: water, so near the near infrared
            v = torch.stack([b, g, r, n, (r + n) / 2, n, n, n, n / 2, n / 3], 1).cpu().numpy() * 1e4
            return torch.from_numpy(s.run(None, {"input": v.astype(np.float32)})[0][:, [2, 1, 0]] / 1e4).to(DEV)
        return run, 2, 128, 8
    if name.startswith("esrgan"):
        k = int(name[6:])
        net = ESRGAN(3 * k)
        net.load_state_dict(torch.load(w / f"esrgan_{k}S2.pth", map_location="cpu", weights_only=True)["params_ema"])
        net.eval().to(DEV)

        def run(x):                                     # the 8-bit picture over 255; k images: the same one k times
            return net((x[:, :3] / TCI / 255).clamp(0, 1).repeat(1, k, 1, 1)) * 255 * TCI
        return run, 4, 128, 4
    if name.startswith("ldsr"):                             # ldsr: the 3 steps its authors now give; ldsr50: 50 DDIM steps
        sys.path.insert(0, str(work / "pkgs/o"))
        import opensr_model
        from omegaconf import OmegaConf
        cfg = OmegaConf.load(work / "pkgs/o/opensr_model/configs/config_10m.yaml")
        m = opensr_model.SRLatentDiffusion(cfg, device=DEV)
        m.load_pretrained(str(w / "ldsr_v1.ckpt"))
        m.eval()

        def run(x):
            with torch.autocast("cuda", dtype=torch.bfloat16):
                kw = dict(sampler="ddim", sampling_steps=50) if name == "ldsr50" else dict(sampler="dpm_solver++", sampling_steps=3)
                return m(x.clamp(min=1e-4), spectral_correction="none", **kw).float()[:, :3]
        return run, 4, 128, 1
    raise SystemExit(name)


@torch.no_grad()
def tiled(run, scale: int, n: int, batch: int, x: np.ndarray, lap: int = 32) -> np.ndarray:
    """run over tiles of n px that lap, blended with a cosine ramp. x: (4, h, w)."""
    _, h, w = x.shape
    ph, pw = max(n - h, 0), max(n - w, 0)
    x = np.pad(x, ((0, 0), (0, ph), (0, pw)), mode="reflect")
    H, W = x.shape[1:]
    rows = sorted({*range(0, H - n + 1, n - lap), H - n})
    cols = sorted({*range(0, W - n + 1, n - lap), W - n})
    m = n * scale
    r = np.clip((np.minimum(np.arange(m), np.arange(m)[::-1]) + 0.5 - 4 * scale) / ((lap - 8) * scale), 1e-4, 1)
    r = 0.5 - 0.5 * np.cos(np.pi * r)
    ramp = torch.from_numpy(np.outer(r, r).astype(np.float32)).to(DEV)
    out, wt = torch.zeros((3, H * scale, W * scale), device=DEV), torch.zeros((H * scale, W * scale), device=DEV)
    t = torch.from_numpy(x.astype(np.float32)).to(DEV)
    jobs = [(i, j) for i in rows for j in cols]
    for k in range(0, len(jobs), batch):
        q = jobs[k:k + batch]
        y = run(torch.stack([t[:, i:i + n, j:j + n] for i, j in q]))
        for (i, j), v in zip(q, y):
            s = np.s_[i * scale:i * scale + m, j * scale:j * scale + m]
            out[(slice(None), *s)] += v * ramp
            wt[s] += ramp
    return (out / wt).cpu().numpy()[:, :h * scale, :w * scale]


def up(x: np.ndarray, scale: int) -> np.ndarray:
    return F.interpolate(torch.from_numpy(x[None].astype(np.float32)), scale_factor=scale, mode="bicubic")[0].numpy()


def low(d: np.ndarray, sig: float) -> np.ndarray:
    from scipy.ndimage import gaussian_filter
    return np.stack([gaussian_filter(v, sig) for v in d])


def write(path: Path, a: np.ndarray, b):
    path.parent.mkdir(parents=True, exist_ok=True)
    a = np.clip(np.rint(a), 0, 255).astype(np.uint8)
    with rasterio.open(path, "w", driver="GTiff", width=a.shape[2], height=a.shape[1], count=a.shape[0], dtype="uint8", crs="EPSG:3857",
                       transform=from_bounds(*b, a.shape[2], a.shape[1]), compress="deflate", tiled=True, blockxsize=256,
                       blockysize=256) as d:
        d.write(a)


def base17(z) -> np.ndarray:
    """Today's Sentinel-2 picture at z17, bicubic, on the area without its rim: (3, H, W) float32."""
    a = up(np.moveaxis(z["s2"][..., :3], -1, 0), 4)
    return a[:, RIM * 4:-RIM * 4, RIM * 4:-RIM * 4]


def added(run, scale, n, batch, area: str, src: str, work: Path, z) -> np.ndarray:
    """What the model adds to plain bicubic, in counts of the 8-bit picture, at z17 on the area: (3, H, W). Waves longer than
    about 80 m are taken out of it: today's colours stay."""
    if src == "composite":
        with rasterio.open(work.parent / "inputs" / area / "composite-mosaic-only-z15.tif") as d:
            rgb = d.read([1, 2, 3]).astype(np.float32)
        nir = z["nir"][RIM:-RIM, RIM:-RIM] / 1e4
        x = np.concatenate([rgb * TCI, nir[None]])
        y = tiled(run, scale, n, batch, x) / TCI
        add = y - up(rgb, scale)
        add = add - low(add, 80 / 4 / (4.777 / scale) * 1.1)
        # at 1.2 m pixels already (x4), else drawn up; and the composite's own detail over Sentinel-2
        add = add if scale == 4 else up(add, 4 // scale)
        return add + up(rgb, 4) - base17(z)
    b = z["bounds"]
    H, W = (z["s2"].shape[0] - 2 * RIM) * 4, (z["s2"].shape[1] - 2 * RIM) * 4
    r = (b[2] - b[0]) / z["s2"].shape[1]
    core = (b[0] + RIM * r, b[1] + RIM * r, b[2] - RIM * r, b[3] - RIM * r)
    out = np.zeros((3, H, W), np.float32)
    for f in sorted((work / "utm").glob(f"{area}-*.npz")):        # later files on top, as today's picture is made
        u = np.load(f)
        rgba, refl = u["rgba"], u["refl"]
        ok = rgba[..., 3] > 0
        rgb = np.moveaxis(rgba[..., :3], -1, 0).astype(np.float32)
        x = np.concatenate([rgb * TCI, refl[3][None] / 1e4])
        if u["refl_res"] == 10:                                    # finer steps than 8 bit where the project holds them
            m = (refl[:3] > 0).all(0) & ok
            x[:3] = np.where(m, refl[[2, 1, 0]] / 1e4, x[:3])
        y = tiled(run, scale, n, batch, x)
        add = (y - up(x[:3], scale)) / TCI
        add = add - low(add, 80 / 4 / (10 / scale))
        ok4 = np.repeat(np.repeat(ok, scale, 0), scale, 1).astype(np.float32)
        ub, st = u["bounds"], from_bounds(*u["bounds"], x.shape[2] * scale, x.shape[1] * scale)
        dst = np.zeros((4, H, W), np.float32)
        reproject(np.concatenate([add * ok4, ok4[None]]), dst, src_transform=st, src_crs=f"EPSG:{int(u['epsg'])}",
                  dst_transform=from_bounds(*core, W, H), dst_crs="EPSG:3857", resampling=Resampling.cubic, num_threads=2)
        a = dst[3] > 0.99
        out[:, a] = dst[:3, a]
        del ub
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("work")
    ap.add_argument("--from", dest="src", default="s2", choices=["s2", "composite"])
    ap.add_argument("--areas", nargs="*", default=["O1", "O2", "O3", "O4", "O5", "O6"])
    ap.add_argument("--samples", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    work = Path(a.work)
    run, scale, n, batch = load(a.model, work)
    out = work / "out" / f"{a.model}-{a.src}"
    log = {}
    for area in a.areas:
        z = dict(np.load(work / "area" / f"{area}.npz"))
        r = 6378137 * 2 * np.pi / 256 / 2 ** 15
        b = z["bounds"] + np.array([1, 1, -1, -1]) * RIM * r
        t0, base, tone = time.time(), base17(z), []
        mean = np.zeros_like(base)
        for k in range(a.samples):
            torch.manual_seed(a.seed + k)
            add = added(run, scale, n, batch, area, a.src, work, z)
            mean += add / a.samples
            if k == 0:
                write(out / f"{area}.tif", base + add, b)
            if a.samples > 1:
                tone.append(np.log(np.maximum((base + add).mean(0), 0) + 10).astype(np.float32))
        if a.samples > 1:
            write(out.with_name(out.name + "-mean") / f"{area}.tif", base + mean, b)
            np.save(out / f"{area}-spread.npy", np.std(tone, 0).astype(np.float16))
        log[area] = round(time.time() - t0, 1)
        print(a.model, a.src, area, base.shape, f"{log[area]} s", f"peak {torch.cuda.max_memory_allocated() / 2 ** 30:.1f} GB", flush=True)
    (out / "seconds.json").write_text(json.dumps(log))


if __name__ == "__main__":
    main()
