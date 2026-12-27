"""Imagery trial review (#1165): combinations of A, B and C, scored by the unchanged scorer at the open and the sealed sites.

    flock GPU_LOCK TORCH_PY this ai SITES_DIR CACHE          A's delivered network with B's stack in place of today's picture
    PY this fit OPEN_DIR CACHE                                best linear mix per wave band, learnt on the open sites
    PY this score SITES_DIR CACHE OUT_DIR RECIPE [...]        score recipes (names in RECIPES)

A picture = today's colours times exp(d), d = change of log brightness: that way details of several methods add up."""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
T = Path("/data/gisnav/data/work/bahamas/sr-trial")
D = {"A": "A/own-x1.5", "Ak": "A/own-x1.5-keep", "Bs": "B/stack", "Bm": "B/stack-mosaic", "Bf": "B/stack-full", "C": "C/cbers-2020"}
RIM = 32
BANDS = ((5, 10), (10, 20), (20, 40))


def areas():
    return json.loads((T / "areas.json").read_text())


def of(b):
    return next(a["id"] for a in areas() if a["bounds_3857"][0] <= b[0] + 1 and a["bounds_3857"][1] <= b[1] + 1
                and a["bounds_3857"][2] >= b[2] - 1 and a["bounds_3857"][3] >= b[3] - 1)


def ai(src, cache):
    import rasterio, torch
    from rasterio.enums import Resampling
    from rasterio.windows import from_bounds
    import imagery_trial_a_tune_2026_12_27 as N
    cache.mkdir(parents=True, exist_ok=True)
    nets = []
    for m in (0, 1):
        c = torch.load(T / f"deliver/A/member{m}.pt", weights_only=True, map_location="cpu")
        net = N.Net({"s2": 6, "both": 10}[c["inputs"]], *c.get("size", [96, 12]), heads=2 if c["loss"] == "gauss" else 1)
        net.load_state_dict(c["net"])
        nets.append((net.eval().cuda(), c["inputs"], c["loss"]))
    for p in sorted(src.glob("*/site.json")):
        with rasterio.open(p.parent / "truth.tif") as d:
            b = tuple(d.bounds)
        z = np.load(T / f"work-A/area/{of(b)}.npz")
        zb = z["bounds"]
        px = (zb[2] - zb[0]) / z["s2"].shape[1]
        n = round((b[2] - b[0]) / px)
        c, r = round((b[0] - zb[0]) / px) - RIM, round((zb[3] - b[3]) / px) - RIM
        cut = np.s_[max(r, 0):r + n + 2 * RIM, max(c, 0):c + n + 2 * RIM]
        r0, c0 = RIM + min(r, 0), RIM + min(c, 0)
        q = {k: z[k][cut] for k in ("s2", "mosaic", "cloud")}
        for nm, folder in (("today", None), ("stack", "Bs"), ("full", "Bf"), ("mosaic", "Bm")):
            w = dict(q)
            if folder:
                with rasterio.open(T / "deliver" / D[folder] / f"{of(b)}.tif") as d:
                    g = tuple(np.clip((b[0] - RIM * px, b[1] - RIM * px, b[2] + RIM * px, b[3] + RIM * px), (d.bounds[0], d.bounds[1]) * 2, (d.bounds[2], d.bounds[3]) * 2))
                    i, j = round((b[3] + r0 * px - g[3]) / px), round((g[0] - (b[0] - c0 * px)) / px)
                    hh, ww = round((g[3] - g[1]) / px), round((g[2] - g[0]) / px)
                    a = np.moveaxis(d.read(window=from_bounds(*g, d.transform), out_shape=(3, hh, ww), resampling=Resampling.average), 0, -1)
                s = q["s2"].copy()
                s[i:i + hh, j:j + ww, :3] = a
                w["s2"] = s
            y = N.predict(nets, w)[0]
            np.save(cache / f"{p.parent.name}-ai-{nm}.npy", y[r0 * 4:(r0 + n) * 4, c0 * 4:(c0 + n) * 4].astype(np.float32))
    print("ai done")


def load(d, cache):
    import imagery_trial_score_2026_12_27 as S
    s = S.Site(Path(d))
    t0 = S.tone(S.luma(s.today))
    x = {"M": S.tone(S.luma(s.picture(s.dir / "composite.tif"))) - t0}
    for k, f in D.items():
        x[k] = S.tone(S.luma(s.picture(T / "deliver" / f / f"{of(s.bounds)}.tif"))) - t0
    for nm in ("today", "stack", "full", "mosaic"):
        f = cache / f"{s.id}-ai-{nm}.npy"
        if f.exists():
            x["ai-" + nm] = np.load(f)
    return S, s, t0, x


def g(a, m, px):
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(a, m / px, mode="nearest")


def split(a, px):
    return [g(a, .187 * lo, px) - g(a, .187 * hi, px) for lo, hi in BANDS]


def calm(s, t0, d, reach=25.0):
    """d faded out near bright things and land (roofs, docks, beaches): there the stack rings."""
    from scipy.ndimage import distance_transform_edt
    lum = np.exp(t0)
    hot = ~s.water | (t0 > g(t0, 60, s.px) + 0.5)
    k = np.clip(distance_transform_edt(~hot) * s.px / reach - 0.4, 0, 1)
    return d * k


def mix(s, t0, x, w, gain):
    n = [v for k in w["names"] for v in split(t0 if k == "T" else x[k], s.px)]
    fit = sum(c * v for c, v in zip(w["w"], n))
    return (fit - sum(split(t0, s.px))) * gain


def where_c(x, base):
    from scipy.ndimage import gaussian_filter
    k = gaussian_filter((np.abs(x["C"]) > 0.004).astype(np.float32), 8)
    k = np.clip(k * 1.5, 0, 1)
    return x["C"] * k + base * (1 - k)


RECIPES = {
    "A+B-half": lambda s, t0, x, w: (x["Ak"] + x["Bm"]) / 2,
    "A+B-sum": lambda s, t0, x, w: x["Ak"] + x["Bs"],
    "A+B-0.75": lambda s, t0, x, w: 0.75 * (x["A"] + x["Bs"]),
    "Bm-calm": lambda s, t0, x, w: calm(s, t0, x["Bm"]),
    "AI-on-stack": lambda s, t0, x, w: x["Bs"] + 1.0 * x["ai-stack"],
    "AI-on-stack-1.5": lambda s, t0, x, w: x["Bs"] + 1.5 * x["ai-stack"],
    "AI-on-full": lambda s, t0, x, w: x["Bf"] + 1.0 * x["ai-full"],
    "AI-on-mosaic": lambda s, t0, x, w: x["Bm"] + 1.0 * x["ai-mosaic"],
    "C-else-Bm": lambda s, t0, x, w: where_c(x, x["Bm"]),
    "C-else-A+B": lambda s, t0, x, w: where_c(x, 0.75 * (x["A"] + x["Bs"])),
    "linear": lambda s, t0, x, w: mix(s, t0, x, w, 1.0),
    "linear-1.5": lambda s, t0, x, w: mix(s, t0, x, w, 1.5),
    "linear-2": lambda s, t0, x, w: mix(s, t0, x, w, 2.0),
    "linear-1.25": lambda s, t0, x, w: mix(s, t0, x, w, 1.25),
    "C-else-linear": lambda s, t0, x, w: where_c(x, mix(s, t0, x, w, 1.0)),
    "linear-1.5-calm": lambda s, t0, x, w: calm(s, t0, mix(s, t0, x, w, 1.5)),
}


def normal(a):
    d, cache = a
    S, s, t0, x = load(d, Path(cache))
    names = ["T", "M", "ai-today", "Bf"]
    k = s.clear.copy()
    f = [v[k] for nm in names for v in split(t0 if nm == "T" else x[nm], s.px)]
    y = sum(split(S.fill(s.truth, s.water), s.px))[k]
    F = np.stack(f)
    v = float((y * y).mean()) * y.size
    return names, F @ F.T / v, F @ y / v


def picture(s, t0, d):
    lum = s.today.mean(-1)
    r = np.clip(((lum + 10) * np.exp(d) - 10).clip(0) / np.maximum(lum, 1), 0.3, 3)
    return np.rint(np.clip(s.today * r[..., None], 0, 255)).astype(np.float32)


def score(a):
    d, cache, names = a
    cache = Path(cache)
    S, s, t0, x = load(d, cache)
    w = json.loads((cache / "linear.json").read_text()) if (cache / "linear.json").exists() else None
    return s.id, {n: s.score(picture(s, t0, RECIPES[n](s, t0, x, w))) for n in names}, s.marks


def main():
    step, src, cache = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    dirs = [str(p.parent) for p in sorted(src.glob("*/site.json"))]
    if step == "ai":
        return ai(src, cache)
    with ProcessPoolExecutor(4, get_context("spawn")) as ex:
        if step == "fit":
            got = list(ex.map(normal, [(d, str(cache)) for d in dirs]))
            A, b = sum(v[1] for v in got), sum(v[2] for v in got)
            w = np.linalg.solve(A + 1e-4 * np.trace(A) / len(A) * np.eye(len(A)), b)
            (cache / "linear.json").write_text(json.dumps({"names": got[0][0], "w": w.tolist()}))
            print(got[0][0], BANDS, w.reshape(-1, len(BANDS)).round(2).tolist())
            return
        import imagery_trial_score_2026_12_27 as S
        out, names = Path(sys.argv[4]), sys.argv[5:]
        got = list(ex.map(score, [(d, str(cache), names) for d in dirs]))
    base = [json.loads((out / f"{k}.json").read_text())["result"] for k in ("bicubic", "todays-composite")]
    marks = {i: S.Marks(m) for i, _, m in got}
    for n in names:
        r = {i: v[n] for i, v, _ in got}
        v = S.verdict(r, *base, marks)
        (out / f"{n}.json").write_text(json.dumps({"result": r, "verdict": v}))


if __name__ == "__main__":
    main()
