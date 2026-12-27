"""Imagery trial, method A (task #1162), step 3: a small network of our own, taught on our sharp and blurred pairs.

    flock /data/runner/locks/gpu-sr.lock PY scripts/oneoff/imagery_trial_a_tune_2026_12_27.py train WORK NAME [--inputs s2|both]
        [--minutes 20] [--seed 0] [--loss l2|gauss] [--width 96] [--blocks 12]
    flock ... PY scripts/oneoff/imagery_trial_a_tune_2026_12_27.py apply WORK NAME [NAME2 ...] --out SETTING [--areas ...]
        [--strength 1] [--mask 0]

Pairs from step 1 (NOAA 2019 aerials, OrbView-3 2005), none within 600 m of a trial area. Every sixth pair is kept back and
decides when a model is good; the open sites only choose among finished settings.
The network sees the log brightness of R, G, B of today's Sentinel-2 picture (and, --inputs both, of the mosaic moved onto it) at
z15 and gives what to add to the bicubic picture's log brightness at z17. The error counts only waves under about 40 m, weighted by
how well the two dates agree there, so it learns no colours and nothing of the ground that changed.
--loss gauss: it also gives its own expected error, pixel by pixel; the mask uses it.
apply: several names are averaged (members of one ensemble); their spread and the expected error make the mask.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).parent))
RIM = 32
DEV = "cuda"
PX17 = 1.07                       # ground metres of a z17 pixel, near enough over the Bahamas (1.06 to 1.11)


class Net(nn.Module):
    def __init__(self, n_in: int, w: int = 96, blocks: int = 12, heads: int = 1):
        super().__init__()
        self.a = nn.Conv2d(n_in, w, 3, 1, 1)
        self.b = nn.ModuleList([nn.Sequential(nn.Conv2d(w, w, 3, 1, d, dilation=d), nn.SiLU(), nn.Conv2d(w, w, 3, 1, 1))
                                for d in ([1, 1, 2, 1, 2, 4] * 4)[:blocks]])
        self.c = nn.Conv2d(w, 64 * 4, 3, 1, 1)
        self.d = nn.Conv2d(64, 48 * 4, 3, 1, 1)
        self.e = nn.Conv2d(48, 48, 3, 1, 1)
        self.f = nn.Conv2d(48, heads, 3, 1, 1)
        nn.init.zeros_(self.f.weight)
        nn.init.zeros_(self.f.bias)
        for m in self.b:
            m[2].weight.data *= 0.1

    def forward(self, x):
        h = self.a(x)
        for m in self.b:
            h = h + m(h)
        h = F.silu(F.pixel_shuffle(self.c(h), 2))
        h = F.silu(F.pixel_shuffle(self.d(h), 2))
        return self.f(F.silu(self.e(h)))


def gauss(x, sig: float):
    r = int(math.ceil(3 * sig))
    k = torch.exp(-0.5 * (torch.arange(-r, r + 1, device=x.device, dtype=x.dtype) / sig) ** 2)
    k = k / k.sum()
    n = x.shape[1]
    x = F.pad(x, (r, r, r, r), mode="reflect")
    x = F.conv2d(x, k.view(1, 1, 1, -1).expand(n, 1, 1, -1), groups=n)
    return F.conv2d(x, k.view(1, 1, -1, 1).expand(n, 1, -1, 1), groups=n)


def feats(s2, mosaic, cloud, inputs: str):
    """uint8 pictures (b, 3, h, w) -> network input: log brightness less its own mean over about 150 m, and that mean once."""
    def lg(v):
        return torch.log(v.float() + 10)
    a = lg(s2)
    lo = F.avg_pool2d(F.pad(a, (16, 16, 16, 16), mode="replicate"), 33, 1)
    x = [(a - lo) * 5, lo - 4]
    if inputs == "both":
        m = lg(mosaic)
        ml = F.avg_pool2d(F.pad(m, (16, 16, 16, 16), mode="replicate"), 33, 1)
        good = (~cloud).float()[:, None]
        x += [(m - ml).clamp(-1, 1) * 5 * good, good]
    return torch.cat(x, 1)


def tone17(s2):
    """Log brightness of today's picture drawn up to z17 by bicubic."""
    return torch.log(F.interpolate(s2.float(), scale_factor=4, mode="bicubic").mean(1, keepdim=True).clamp(min=0) + 10)


class Pairs:
    def __init__(self, files, pin=True):
        self.z = []
        from concurrent.futures import ThreadPoolExecutor

        def rd(f):
            z = np.load(f)
            ag = z["agree"].astype(np.float32) / 100
            w = np.clip((ag - 0.3) / 0.4, 0, 1)
            w[z["quiet"]] = np.maximum(w[z["quiet"]], 0.3)
            g = F.interpolate(torch.from_numpy(z["gain"])[None, None], size=(1024, 1024), mode="bilinear")[0, 0].numpy()
            p = F.avg_pool2d(torch.from_numpy(w)[None, None], 32)[0, 0].numpy()       # where to draw patches
            return dict(s2=np.moveaxis(z["s2"][..., :3], -1, 0), mo=np.moveaxis(z["mosaic"][..., :3], -1, 0), cl=z["cloud"],
                        t=z["truth"], w=w.astype(np.float16), g=g.astype(np.float16), p=p, name=Path(f).stem)
        with ThreadPoolExecutor(3) as ex:
            self.z = list(ex.map(rd, files))
        q = np.array([v["p"].sum() for v in self.z])
        self.q = np.sqrt(q) / np.sqrt(q).sum()                 # big blocks count more, but not all

    def draw(self, rng, n: int, size: int = 96):
        o = {k: [] for k in ("s2", "mo", "cl", "t", "w", "g")}
        for _ in range(n):
            z = self.z[rng.choice(len(self.z), p=self.q)]
            c = rng.choice(1024, p=(z["p"] / z["p"].sum()).ravel())
            i = int(np.clip(c // 32 * 32 + rng.integers(0, 32) - size // 2, 0, 1024 - size))
            j = int(np.clip(c % 32 * 32 + rng.integers(0, 32) - size // 2, 0, 1024 - size))
            q, r = np.s_[..., RIM + i:RIM + i + size, RIM + j:RIM + j + size], np.s_[i:i + size, j:j + size]
            k, fl = rng.integers(4), rng.random() < 0.5

            def t(a):
                a = np.rot90(a, k, (-2, -1))
                return torch.from_numpy((a[..., ::-1] if fl else a).copy())
            o["s2"].append(t(z["s2"][q]))
            o["mo"].append(t(z["mo"][q]))
            o["cl"].append(t(z["cl"][q]))
            o["t"].append(t(z["t"][i * 4:(i + size) * 4, j * 4:(j + size) * 4]))
            o["w"].append(t(z["w"][r]))
            o["g"].append(t(z["g"][r]))
        return {k: torch.stack(v).to(DEV, non_blocking=True) for k, v in o.items()}


def target(b):
    """(high-passed answer, weight) at z17: the sharp picture's log brightness in today's contrast, waves under 40 m."""
    t = torch.log(b["t"].float()[:, None] + 10)
    g = F.interpolate(b["g"].float()[:, None], scale_factor=4, mode="bilinear")
    t = (t - gauss(t, 0.187 * 40 / PX17)) * g
    return t.clamp(-1.2, 1.2), F.interpolate(b["w"].float()[:, None], scale_factor=4, mode="bilinear")


def hp(x):
    return x - gauss(x, 0.187 * 40 / PX17)


def losses(net, b, inputs, loss):
    y, w = target(b)
    x = feats(b["s2"], b["mo"], b["cl"], inputs)
    with torch.autocast("cuda", dtype=torch.bfloat16):
        o = net(x)
    o = o.float()
    r = o[:, :1]
    t0 = tone17(b["s2"])
    # smoothed 1.2 m: single waves and camera grain cannot be learnt from 5 m pixels
    e = gauss(hp(t0 + r) - y, 1.1)
    m = w * 1.0
    m[..., :12, :], m[..., -12:, :], m[..., :, :12], m[..., :, -12:] = 0, 0, 0, 0
    n = m.sum().clamp(min=1)
    drift = (gauss(r, 0.187 * 40 / PX17) ** 2).mean()                  # no long waves of its own
    if loss == "gauss":
        s = o[:, 1:2].clamp(-5, 4)
        ee = (e ** 2 * 400).clamp(max=400)
        nll = (m * (ee * torch.exp(-s) + s)).sum() / n
        return nll * 0.05 + (m * ee).sum() / n * 0.05 + drift * 20, (m * e ** 2).sum() / n, (m * (gauss(hp(t0) - y, 1.1)) ** 2).sum() / n
    return (m * e ** 2 * 400).sum() / n * 0.1 + drift * 20, (m * e ** 2).sum() / n, (m * (gauss(hp(t0) - y, 1.1)) ** 2).sum() / n


def train(a):
    work = Path(a.work)
    files = sorted((work / "pairs").glob("*.npz"))
    # whole strips of blocks kept back, so that no neighbour of a test block was trained on more than at one side
    held = [f for f in files if int(f.stem.split("-")[2]) % 6 == 3]
    t0 = time.time()
    tr, va = Pairs([f for f in files if f not in held]), Pairs(held)
    print(len(tr.z), "blocks to learn,", len(va.z), "kept back, read in", round(time.time() - t0), "s", flush=True)
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    net = Net({"s2": 6, "both": 10}[a.inputs], a.width, a.blocks, heads=2 if a.loss == "gauss" else 1).to(DEV).to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(net.parameters(), lr=4e-4, weight_decay=1e-3)
    ema = {k: v.clone() for k, v in net.state_dict().items()}
    vrng = np.random.default_rng(99)
    vb = [va.draw(vrng, 16) for _ in range(24)]
    from concurrent.futures import ThreadPoolExecutor
    t0, k, best, log = time.time(), 0, 1e9, []
    out = work / "train" / a.name
    out.mkdir(parents=True, exist_ok=True)
    ex = ThreadPoolExecutor(2)
    rngs = [np.random.default_rng(a.seed * 100 + i) for i in range(2)]
    q = [ex.submit(tr.draw, rngs[i % 2], 16) for i in range(2)]
    total = a.minutes * 60
    while (el := time.time() - t0) < total:
        b = q.pop(0).result()
        q.append(ex.submit(tr.draw, rngs[k % 2], 16))
        lr = 4e-4 * min(1, (k + 1) / 300) * (0.5 + 0.5 * math.cos(math.pi * el / total)) + 1e-6
        for g in opt.param_groups:
            g["lr"] = lr
        L, _, _ = losses(net, b, a.inputs, a.loss)
        opt.zero_grad(set_to_none=True)
        L.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        with torch.no_grad():
            for n_, v in net.state_dict().items():
                ema[n_].lerp_(v, 0.002 if k > 500 else 0.05)
        k += 1
        if k % 500 == 0 or time.time() - t0 >= total:
            cur = {n_: v.clone() for n_, v in net.state_dict().items()}
            net.load_state_dict(ema)
            with torch.no_grad():
                r = np.array([[float(v) for v in losses(net, b, a.inputs, a.loss)[1:]] for b in vb]).mean(0)
            red = 1 - r[0] / r[1]
            log.append([k, round(el), round(red, 4)])
            if r[0] < best:
                best = r[0]
                torch.save({"net": net.state_dict(), "inputs": a.inputs, "loss": a.loss, "size": [a.width, a.blocks]}, out / "best.pt")
            net.load_state_dict(cur)
            print(k, f"{el:.0f} s, error against plain bicubic on blocks kept back: {-100 * red:+.1f} %", flush=True)
    (out / "log.json").write_text(json.dumps({"args": vars(a), "steps": log}, indent=1))


@torch.no_grad()
def predict(nets, z, n: int = 256, lap: int = 48, turns: int = 4):
    """Mean of the members' answer, their spread, and the expected error, at z17 on the area with its rim."""
    s2, mo = (torch.from_numpy(np.moveaxis(z[k][..., :3], -1, 0).copy())[None].to(DEV) for k in ("s2", "mosaic"))
    cl = torch.from_numpy(z["cloud"])[None].to(DEV)
    H, W = s2.shape[-2:]
    acc = [torch.zeros((H * 4, W * 4), device="cpu") for _ in range(3)]
    for i in range(0, H, n):
        for j in range(0, W, n):
            i0, j0 = max(i - lap, 0), max(j - lap, 0)
            i1, j1 = min(i + n + lap, H), min(j + n + lap, W)
            r, v = [], []
            for net, inputs, loss in nets:
                x, o = feats(s2[..., i0:i1, j0:j1], mo[..., i0:i1, j0:j1], cl[..., i0:i1, j0:j1], inputs), 0
                for k in range(turns):                         # turned, answered, turned back: a grid of the network's own cancels
                    with torch.autocast("cuda", dtype=torch.bfloat16):
                        o = o + torch.rot90(net(torch.rot90(x, k, (-2, -1))), -k, (-2, -1)).float() / turns
                r.append(gauss(o[:, :1], 1.1)[0, 0])             # the error was counted on this blur, so finer is not to be trusted
                v.append(torch.exp(o[0, 1].clamp(-5, 4)) / 400 if loss == "gauss" else torch.zeros_like(r[-1]))
            r, v = torch.stack(r), torch.stack(v)
            s = np.s_[(i - i0) * 4:(min(i + n, H) - i0) * 4, (j - j0) * 4:(min(j + n, W) - j0) * 4]
            d = np.s_[i * 4:min(i + n, H) * 4, j * 4:min(j + n, W) * 4]
            for k, x in enumerate((r.mean(0), r.std(0) if len(r) > 1 else r[0] * 0, v.mean(0).sqrt())):
                acc[k][d] = x[s].cpu()
    return [x.numpy() for x in acc]


def loadnet(work: Path, name: str):
    c = torch.load(work / "train" / name / "best.pt", weights_only=True, map_location="cpu")
    net = Net({"s2": 6, "both": 10}[c["inputs"]], *c.get("size", [96, 12]), heads=2 if c["loss"] == "gauss" else 1)
    net.load_state_dict(c["net"])
    return net.eval().to(DEV), c["inputs"], c["loss"]


def apply(a):
    from imagery_trial_a_published_2026_12_27 import base17, write
    work = Path(a.work)
    nets = [loadnet(work, n) for n in a.name]
    r15 = 6378137 * 2 * np.pi / 256 / 2 ** 15
    secs = {}
    for area in a.areas:
        t0 = time.time()
        z = dict(np.load(work / "area" / f"{area}.npz"))
        r, sp, er = (v[RIM * 4:-RIM * 4, RIM * 4:-RIM * 4] for v in predict(nets, z))
        d = work / "out" / a.out
        d.mkdir(parents=True, exist_ok=True)
        np.savez(d / f"{area}-parts.npz", r=r.astype(np.float16), spread=sp.astype(np.float16), err=er.astype(np.float16))
        base = base17(z)
        write(d / f"{area}.tif", paint(base, r * a.strength), z["bounds"] + np.array([1, 1, -1, -1]) * RIM * r15)
        secs[area] = round(time.time() - t0, 1)
        print(a.out, area, r.shape, secs[area], "s", flush=True)
    (work / "out" / a.out / "seconds.json").write_text(json.dumps(secs))


def paint(base: np.ndarray, r: np.ndarray) -> np.ndarray:
    """The answer (a change of log brightness) on today's colours: every band times the same ratio."""
    lum = np.maximum(base.mean(0), 0)
    ratio = np.maximum(((lum + 10) * np.exp(r) - 10), 0) / np.maximum(lum, 1)
    return base * np.clip(ratio, 0.3, 3.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["train", "apply"])
    ap.add_argument("work")
    ap.add_argument("name", nargs="+")
    ap.add_argument("--inputs", default="both", choices=["s2", "both"])
    ap.add_argument("--loss", default="gauss", choices=["l2", "gauss"])
    ap.add_argument("--minutes", type=float, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--width", type=int, default=96)
    ap.add_argument("--blocks", type=int, default=12)
    ap.add_argument("--out")
    ap.add_argument("--areas", nargs="*", default=["O1", "O2", "O3", "O4", "O5", "O6"])
    ap.add_argument("--strength", type=float, default=1.0)
    a = ap.parse_args()
    if a.step == "train":
        a.name = a.name[0]
        train(a)
    else:
        apply(a)


if __name__ == "__main__":
    main()
