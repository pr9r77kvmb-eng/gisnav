"""Bahamas compaction, raster pilot on real shipped tiles.

For each imagery layer, N tiles sampled at random (seed 0) with probability proportional to stored bytes (so the
zooms that weigh most are sampled most). Per tile:
  - re-encodes of the stored decode: q90 (generation control), q90 with lossy alpha (alpha_quality 90/80/60),
    q85, q80; bytes and SSIM against the stored decode (over grey, as compact.ssim_rgba);
  - near-uniform (snap tolerance of water.SNAP_TOL) and fully transparent flags;
  - redundancy: for z15 NOAA / OrbView-3 tiles, SSIM against the composite's z15 tile at the same address and its
    alpha cover; for every tile above the layer's min zoom, SSIM against its parent tile upsampled 2x (what the map
    would show if this zoom were dropped and the parent overzoomed).
Writes out/compaction/raster-pilot.jsonl and raster-pilot-summary.json.

    python scripts/compaction_raster_pilot.py [n_per_layer=300] [workers=16]
"""
from __future__ import annotations

import io
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compaction_measure import entries  # noqa: E402

LAYERS = ("imagery-composite", "imagery-s2", "imagery-noaa", "imagery-noaa-detail", "imagery-orbview3")
OUT = Path(__file__).resolve().parents[1] / "out" / "compaction"
VARIANTS = {"q90": (90, 100), "q90a90": (90, 90), "q90a80": (90, 80), "q90a60": (90, 60), "q85": (85, 100),
            "q80": (80, 100)}
QUALITY_ONLY = {f"q{q}": (q, 100) for q in (90, 89, 88, 87, 86, 85)}     # second pass: --quality


def _tiles_dir() -> Path:
    from gisnav import paths
    return paths.PACKS / "bahamas" / "tiles"


class Layer:
    def __init__(self, name: str):
        from pmtiles.reader import MmapSource, deserialize_header
        self.path = _tiles_dir() / f"{name}.pmtiles"
        self.f = open(self.path, "rb")
        self.get = MmapSource(self.f)
        self.base = deserialize_header(self.get(0, 127))["tile_data_offset"]
        # first tile of each run only (a run repeats one blob over consecutive ids; it counts once in the sample)
        self.idx = {(z, x, y): (off, ln) for z, x, y, off, ln, _run in entries(self.path)}

    def raw(self, k):
        off, ln = self.idx[k]
        return self.get(self.base + off, ln)

    def rgba(self, k):
        return np.asarray(Image.open(io.BytesIO(self.raw(k))).convert("RGBA"))


def enc(t: np.ndarray, q: int, aq: int) -> bytes:
    opaque = bool((t[..., 3] == 255).all())
    b = io.BytesIO()
    Image.fromarray(t[..., :3] if opaque else t).save(b, "WEBP", quality=q, method=6, alpha_quality=aq)
    return b.getvalue()


def dec(b: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(b)).convert("RGBA"))


def up2(parent: np.ndarray, x: int, y: int) -> np.ndarray:
    """The quarter of a parent tile under child (x, y), upsampled 2x (bilinear, as the map overzooms)."""
    h = parent.shape[0] // 2
    q = parent[(y & 1) * h:(y & 1) * h + h, (x & 1) * h:(x & 1) * h + h]
    return np.asarray(Image.fromarray(q).resize((2 * h, 2 * h), Image.BILINEAR))


_L: dict = {}


def _layer(name):
    if name not in _L:
        _L[name] = Layer(name)
    return _L[name]


def one(arg) -> dict:
    from gisnav.imagery import compact as K
    from gisnav.imagery.water import SNAP_TOL
    name, k, variants = arg
    L = _layer(name)
    raw = L.raw(k)
    t = dec(raw)
    z, x, y = k
    r = {"layer": name, "z": z, "x": x, "y": y, "bytes": len(raw), "opaque": bool((t[..., 3] == 255).all()),
         "alpha_mean": float(t[..., 3].mean() / 255), "empty": bool((t[..., 3] == 0).all()),
         "near_uniform": K.is_near_uniform(t, SNAP_TOL), "has_alpha_chunk": b"ALPH" in raw[:64]}
    for v, (q, aq) in variants.items():
        if aq < 100 and r["opaque"]:
            r[v] = r["q90"]
            continue
        b = enc(t, q, aq)
        r[v] = {"bytes": len(b), "ssim": K.ssim_rgba(t, dec(b))}
    if variants is QUALITY_ONLY:
        return r
    pk = (z - 1, x >> 1, y >> 1)
    if pk in L.idx:
        r["ssim_parent_up"] = K.ssim_rgba(t, up2(L.rgba(pk), x, y))
    if z == 15 and name in ("imagery-noaa", "imagery-orbview3"):
        C = _layer("imagery-composite")
        if k in C.idx:
            c = C.rgba(k)
            r["composite_ssim"] = K.ssim_rgba(t, c)
            r["composite_covers"] = bool((c[..., 3] >= t[..., 3]).all())
        else:
            r["composite_ssim"], r["composite_covers"] = None, False
    return r


def sample(name: str, n: int, rng: random.Random) -> list:
    L = _layer(name)
    keys = sorted(L.idx)
    w = [L.idx[k][1] for k in keys]
    return [(name, k) for k in rng.choices(keys, weights=w, k=n)]


def summarise_quality(rows: list) -> dict:
    out = {}
    for name in LAYERS:
        rs = [r for r in rows if r["layer"] == name]
        b = sum(r["bytes"] for r in rs)
        out[name] = {"n": len(rs)}
        for v in QUALITY_ONLY:
            ss = np.array([r[v]["ssim"] for r in rs])
            out[name][v] = {"bytes_ratio": sum(r[v]["bytes"] for r in rs) / b, "ssim_mean": float(ss.mean()),
                            "ssim_p5": float(np.percentile(ss, 5)), "ssim_min": float(ss.min())}
    return out


def summarise(rows: list) -> dict:
    out = {}
    for name in LAYERS:
        rs = [r for r in rows if r["layer"] == name]
        if not rs:
            continue
        s = {"n": len(rs), "bytes": sum(r["bytes"] for r in rs),
             "opaque_share": np.mean([r["opaque"] for r in rs]), "near_uniform": int(sum(r["near_uniform"] for r in rs)),
             "empty": int(sum(r["empty"] for r in rs))}
        for v in VARIANTS:
            ss = np.array([r[v]["ssim"] for r in rs])
            s[v] = {"bytes_ratio": sum(r[v]["bytes"] for r in rs) / s["bytes"], "ssim_mean": float(ss.mean()),
                    "ssim_min": float(ss.min()), "ssim_p5": float(np.percentile(ss, 5))}
        alpha_rs = [r for r in rs if not r["opaque"]]
        if alpha_rs:
            s["alpha_tiles"] = len(alpha_rs)
            for v in ("q90a90", "q90a80", "q90a60"):
                ss = np.array([r[v]["ssim"] for r in alpha_rs])
                s[v + "_alpha_tiles"] = {
                    "bytes_vs_q90": sum(r[v]["bytes"] for r in alpha_rs) / sum(r["q90"]["bytes"] for r in alpha_rs),
                    "ssim_mean": float(ss.mean()), "ssim_min": float(ss.min())}
        pu = np.array([r["ssim_parent_up"] for r in rs if "ssim_parent_up" in r])
        if len(pu):
            s["parent_up"] = {"n": len(pu), "ssim_mean": float(pu.mean()), "ssim_p5": float(np.percentile(pu, 5)),
                              "share_ge_0.97": float((pu >= 0.97).mean())}
        zs = sorted({r["z"] for r in rs})
        s["by_zoom"] = {}
        for z in zs:
            rz = [r for r in rs if r["z"] == z]
            pz = [r["ssim_parent_up"] for r in rz if "ssim_parent_up" in r]
            s["by_zoom"][z] = {"n": len(rz), "parent_up_mean": float(np.mean(pz)) if pz else None,
                               "parent_up_p5": float(np.percentile(pz, 5)) if pz else None,
                               "q85_mean": float(np.mean([r["q85"]["ssim"] for r in rz]))}
        cs = [r for r in rs if "composite_ssim" in r]
        if cs:
            got = [r["composite_ssim"] for r in cs if r["composite_ssim"] is not None]
            s["z15_vs_composite"] = {"n": len(cs), "composite_has_tile": len(got),
                                     "composite_covers_alpha": int(sum(r["composite_covers"] for r in cs)),
                                     "ssim_mean": float(np.mean(got)) if got else None,
                                     "ssim_min": float(np.min(got)) if got else None}
        out[name] = s
    return out


def main() -> None:
    """[n_per_layer=300] [workers=16] [--quality] [--seed S]: --quality runs the WebP quality ladder only and writes
    raster-quality-s<seed>.json (seed 0 = the pilot sample, seed 1 = the confirmation sample)."""
    argv = sys.argv[1:]
    seed = 0
    if "--seed" in argv:
        i = argv.index("--seed")
        seed = int(argv[i + 1])
        del argv[i:i + 2]
    args = [a for a in argv if not a.startswith("--")]
    n = int(args[0]) if args else 300
    workers = int(args[1]) if len(args) > 1 else 16
    rng = random.Random(seed)
    quality = "--quality" in sys.argv
    jobs = [(*j, QUALITY_ONLY if quality else VARIANTS) for name in LAYERS for j in sample(name, n, rng)]
    OUT.mkdir(parents=True, exist_ok=True)
    if quality:
        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(one, jobs, chunksize=8))
        s = summarise_quality(rows)
        (OUT / f"raster-quality-s{seed}.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
        with open(OUT / f"raster-quality-s{seed}.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        print(json.dumps(s, indent=1))
        return
    with ProcessPoolExecutor(workers) as ex:
        rows = list(ex.map(one, jobs, chunksize=8))
    with open(OUT / "raster-pilot.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    s = summarise(rows)
    (OUT / "raster-pilot-summary.json").write_text(json.dumps(s, indent=1, default=float), encoding="utf-8")
    print(json.dumps(s, indent=1, default=float))


if __name__ == "__main__" and "--uniform" not in sys.argv:
    main()


# ---------------------------------------------------------------- uniform check (red-team, 2026-12-03)
CHOSEN = {"imagery-composite": 87, "imagery-s2": 87, "imagery-noaa": 86, "imagery-noaa-detail": 86,
          "imagery-orbview3": 87}


def _uniform_job(arg):
    from gisnav.imagery import compact as K
    name, k, q = arg
    t = dec(_layer(name).raw(k))
    return name, K.ssim_rgba(t, dec(enc(t, q, 100)))


def uniform(n: int = 1000, workers: int = 18, seed: int = 2) -> dict:
    """n tiles per layer drawn uniformly without replacement (small, near-flat tiles count as much as big ones),
    re-encoded at the chosen quality: SSIM quantiles and the count under 0.90."""
    rng = random.Random(seed)
    jobs = [(name, k, CHOSEN[name]) for name in LAYERS
            for k in rng.sample(sorted(_layer(name).idx), min(n, len(_layer(name).idx)))]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_uniform_job, jobs, chunksize=8))
    out = {}
    for name in LAYERS:
        ss = np.array([s for nm, s in res if nm == name])
        out[name] = {"q": CHOSEN[name], "n": len(ss), "mean": float(ss.mean()), "p1": float(np.percentile(ss, 1)),
                     "p0.1": float(np.percentile(ss, 0.1)), "min": float(ss.min()), "under_0.90": int((ss < 0.90).sum())}
    (OUT / "raster-uniform.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__" and "--uniform" in sys.argv:
    uniform()
    sys.exit(0)
