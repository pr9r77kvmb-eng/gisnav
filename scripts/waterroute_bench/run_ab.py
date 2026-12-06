"""Before / after bench of the water router (decision 0053; the method of pg-run #237): a base revision of
viewer/waterrouting.js and the working tree's, run alternately in a headless browser on the same legs.

    python scripts/waterroute_bench/run_ab.py <base-rev> <out.jsonl> [--browser chromium|webkit] [--dft 4,6,12,16]
        [--reps 2] [--only text] [--raster packs/bahamas/routing/depth.pmtiles] [--long]
    python scripts/waterroute_bench/run_ab.py --summary <out.jsonl> [more.jsonl ...]

Legs: every pair of six Bahamas places (15), the owner line Bimini - Morgan's Bluff both ways, and with --long two
legs far over any search limit (436 and 783 km), for the memory figures. Each run is one leg in a fresh browser
(cold tile cache, clean memory), base and head in turn, `reps` times. Recorded per run: time, whether a route was
found, a hash of its coordinates and pieces, expansion counts, the longest gap between 10 ms timer ticks (how long
the page could not draw or take a tap), and the peak memory of the browser's processes above their level before the
leg (sum of Pss from /proc, sampled every 30 ms; Linux only). In the summary a leg is identical when both versions
give the same route (or the same reason) with the same expansion counts; "yes, searched further" is the same
answer after more expansions (head's known-channel search ran and found nothing).
The raster is read from disk range by range; nothing is held in memory or leaves the machine.
"""
import argparse
import hashlib
import itertools
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
VIEWER = REPO / "src" / "gisnav" / "viewer"
ORIGIN = "http://routebench.local/"
P = {"Bimini entrance": (-79.2954, 25.7585), "Gun Cay cut": (-79.3031, 25.5713), "Mackie Shoal": (-78.6461, 25.6981),
     "Chub Cay": (-77.9021, 25.4054), "Nassau harbour": (-77.3523, 25.0840), "Great Harbour Cay": (-77.8455, 25.7544)}
LONG = {"Bimini entrance->George Town (436 km)": (P["Bimini entrance"], (-75.77, 23.50)),
        "Bimini entrance->Matthew Town (783 km)": (P["Bimini entrance"], (-73.69, 20.95))}

PAGE = """<!doctype html><html><head><meta charset="utf-8"><script src="pmtiles.js"></script></head><body>
<script type="module">
import * as WR from './waterrouting.js';
window.runLeg = async (a, b, d) => {
  const p = new pmtiles.PMTiles(new pmtiles.FetchSource('depth.pmtiles')); await p.getHeader();
  let n = 0, bytes = 0, gap = 0, last = performance.now();
  const iv = setInterval(() => { const t = performance.now(); gap = Math.max(gap, t - last); last = t; }, 10);
  const depth = new WR.Depth(async (z, x, y) => { const r = await p.getZxy(z, x, y); if (!r) return null; const u = new Uint8Array(r.data); n++; bytes += u.length; return u; });
  const t0 = performance.now(); let r = null, err = null;
  try { r = await WR.routeLeg(depth, a, b, d, {}); } catch (e) { err = String(e); }
  const ms = performance.now() - t0;
  clearInterval(iv);
  const s = r ? r.stats : {};
  return { err, ms: Math.round(ms), found: !!(r && r.coords), reason: r ? r.reason ?? null : null,
           km: r && r.coords ? WR.lineKm(r.coords) : 0, red: r ? r.shallow_km : 0,
           route: r ? JSON.stringify([r.coords, r.pieces, r.reason ?? null, r.shoalest ?? null, r.thin_km ?? null, r.zoc_km ?? null]) : null,
           tiles: n, tile_bytes: bytes, gap_ms: Math.round(gap), cexp: s.coarse_exp ?? 0, fexp: s.fine_exp ?? 0,
           caps: s.coarse_caps ?? [], flood_cells: s.flood_cells ?? 0, repairs: s.repairs ?? 0, paged: s.paged ?? 0,
           held_bytes: s.mem_peak ?? null, straight_km: WR.lineKm([a, b]) };
};
window.ready = true;
</script></body></html>"""


def legs(long_: bool):
    gpx = (REPO / "tests/fixtures/owner-route-morgans-bluff-bimini-20261206.gpx").read_text()
    line = [(float(lo), float(la)) for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', gpx)]
    out = [(f"{a}->{b}", P[a], P[b]) for a, b in itertools.combinations(P, 2)]
    out += [("Bimini->Morgan's Bluff", line[-1], line[0]), ("Morgan's Bluff->Bimini", line[0], line[-1])]
    if long_:
        out += [(k, a, b) for k, (a, b) in LONG.items()]
    return out


def _descendants(root: int) -> list[int]:
    kids: dict[int, list[int]] = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                stat = Path(f"/proc/{d}/stat").read_text()
                kids.setdefault(int(stat.rsplit(")", 1)[1].split()[1]), []).append(int(d))
            except OSError:
                pass
    out, todo = [], [root]
    while todo:
        for k in kids.get(todo.pop(), []):
            out.append(k)
            todo.append(k)
    return out


def _pss_kb(pids) -> int:
    kb = 0
    for pid in pids:
        try:
            m = re.search(r"^Pss:\s+(\d+)", Path(f"/proc/{pid}/smaps_rollup").read_text(), re.M)
            kb += int(m.group(1)) if m else 0
        except OSError:
            pass
    return kb


class Peak:
    """Peak Pss of this process's descendants (the Playwright driver and the browser) while it runs."""

    def __init__(self):
        self.pids = _descendants(os.getpid())
        self.base = _pss_kb(self.pids)
        self.peak = self.base
        self.stop = False
        self.th = threading.Thread(target=self.run, daemon=True)
        self.th.start()

    def run(self):
        while not self.stop:
            self.peak = max(self.peak, _pss_kb(self.pids))
            time.sleep(0.03)

    def done(self) -> float:
        self.stop = True
        self.th.join()
        return (self.peak - self.base) / 1024


def run(args):
    from playwright.sync_api import sync_playwright
    raster = Path(args.raster)
    size = raster.stat().st_size
    base = subprocess.check_output(["git", "-C", str(REPO), "show", f"{args.base}:src/gisnav/viewer/waterrouting.js"])
    head = (VIEWER / "waterrouting.js").read_bytes()
    small = {"index.html": PAGE.encode(), "pmtiles.js": (VIEWER / "vendor" / "pmtiles" / "pmtiles.js").read_bytes()}
    fh = raster.open("rb")

    def handler(module):
        def h(route):
            name = route.request.url.split(ORIGIN, 1)[1].split("?")[0]
            if name == "depth.pmtiles":                       # a range of the raster, read from disk
                rng = route.request.headers.get("range", "bytes=0-")
                s, e = rng[6:].split("-")
                s = int(s)
                e = min(int(e) if e else size - 1, size - 1)
                fh.seek(s)
                return route.fulfill(status=206, body=fh.read(e - s + 1), content_type="application/octet-stream",
                                     headers={"Content-Range": f"bytes {s}-{e}/{size}", "Accept-Ranges": "bytes"})
            body = module if name == "waterrouting.js" else small.get(name)
            if body is None:
                return route.fulfill(status=404)
            route.fulfill(status=200, body=body, content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")
        return h

    todo = [l for l in legs(args.long) if not args.only or args.only in l[0]]
    with sync_playwright() as pw, open(args.out, "a") as out:
        for d in [float(x) for x in args.dft.split(",")]:
            for name, a, b in todo:
                for rep in range(args.reps):
                    for tag, module in (("base", base), ("head", head)):
                        br = getattr(pw, args.browser).launch()
                        page = br.new_page()
                        errs = []
                        page.on("pageerror", lambda e: errs.append(str(e)))
                        page.on("crash", lambda *_: errs.append("PAGE CRASHED"))
                        page.route(ORIGIN + "**", handler(module))
                        page.goto(ORIGIN + "index.html")
                        page.wait_for_function("window.ready === true", timeout=30000)
                        page.set_default_timeout(300000)
                        pk = Peak()
                        try:
                            r = page.evaluate("([a, b, d]) => window.runLeg(a, b, d)", [list(a), list(b), d])
                        except Exception as e:                # noqa: BLE001 (a crashed page is a result here)
                            r = {"err": str(e)[:300]}
                        r["peak_mb"] = round(pk.done(), 1)
                        route = r.pop("route", None)
                        r["sig"] = hashlib.sha1(route.encode()).hexdigest()[:16] if route else None
                        rec = dict(browser=args.browser, leg=name, dft=d, v=tag, rep=rep, load=os.getloadavg()[0],
                                   page_errors=errs, **r)
                        out.write(json.dumps(rec) + "\n")
                        out.flush()
                        print(json.dumps({k: rec.get(k) for k in ("leg", "dft", "v", "ms", "found", "peak_mb", "gap_ms",
                                                                   "held_bytes", "sig", "err")}), flush=True)
                        br.close()


def summary(files):
    rows: dict[tuple, dict[str, list[dict]]] = {}
    for f in files:
        for line in Path(f).read_text().splitlines():
            r = json.loads(line)
            rows.setdefault((r["browser"], r["dft"], r["leg"]), {}).setdefault(r["v"], []).append(r)
    print("| Browser | Draft | Leg | Result | Time base -> head (s, best) | Peak memory base -> head (MB, median) "
          "| Held by the leg (MB) | Longest gap base -> head (ms) | Identical |")
    print("|---|---|---|---|---|---|---|---|---|")
    tot = {}
    for (browser, dft, leg), v in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        b, h = v.get("base", []), v.get("head", [])
        if not b or not h:
            continue
        med = lambda xs: sorted(xs)[len(xs) // 2]                                      # noqa: E731
        key = lambda r: (r.get("sig"), r.get("found"), r.get("reason"), r.get("cexp"), r.get("fexp"),   # noqa: E731
                         r.get("flood_cells"), r.get("repairs"), tuple(r.get("caps") or []))
        same = len({key(r) for r in b + h}) == 1 and not any(r.get("err") for r in b + h)
        # the same answer (route or reason) after more searching: the known-channel search ran and found nothing
        more = not same and len({key(r)[:3] for r in b + h}) == 1 and not any(r.get("err") for r in b + h)
        tb, th = min(r["ms"] for r in b) / 1000, min(r["ms"] for r in h) / 1000
        res = f"{b[0]['km']:.1f} km, {b[0]['red']:.1f} red" if b[0].get("found") else (b[0].get("reason") or b[0].get("err"))
        if h[0].get("reason") != b[0].get("reason") or h[0].get("found") != b[0].get("found"):
            res += " -> " + (f"{h[0]['km']:.1f} km" if h[0].get("found") else str(h[0].get("reason") or h[0].get("err")))
        held = max((r.get("held_bytes") or 0) for r in h) / 1e6
        print(f"| {browser} | {dft:g} ft | {leg} | {res} | {tb:.2f} -> {th:.2f} | {med([r['peak_mb'] for r in b]):.0f} -> "
              f"{med([r['peak_mb'] for r in h]):.0f} | {held:.0f} | {max(r['gap_ms'] for r in b)} -> "
              f"{max(r['gap_ms'] for r in h)} | {'yes' if same else 'yes, searched further' if more else 'NO'} |")
        t = tot.setdefault((browser, dft), dict(n=0, tb=0.0, th=0.0, same=0, pb=0.0, ph=0.0, held=0.0, o2b=0, o2h=0, o3b=0, o3h=0))
        t["n"] += 1; t["tb"] += tb; t["th"] += th; t["same"] += same or more              # noqa: E702
        t["pb"] = max(t["pb"], med([r["peak_mb"] for r in b])); t["ph"] = max(t["ph"], med([r["peak_mb"] for r in h]))   # noqa: E702
        t["held"] = max(t["held"], held)
        t["o2b"] += tb > 2; t["o2h"] += th > 2; t["o3b"] += tb > 3; t["o3h"] += th > 3   # noqa: E702
    print()
    print("| Browser | Draft | Legs | Identical | Total time base -> head (s) | Over 2 s | Over 3 s | Largest peak base -> head (MB) "
          "| Most held (MB) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for (browser, dft), t in sorted(tot.items()):
        print(f"| {browser} | {dft:g} ft | {t['n']} | {t['same']} | {t['tb']:.1f} -> {t['th']:.1f} ({t['th'] / t['tb']:.2f}) | "
              f"{t['o2b']} -> {t['o2h']} | {t['o3b']} -> {t['o3h']} | {t['pb']:.0f} -> {t['ph']:.0f} | {t['held']:.0f} |")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--summary":
        summary(sys.argv[2:])
        sys.exit(0)
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("out")
    ap.add_argument("--browser", default="chromium")
    ap.add_argument("--dft", default="4,6,12,16")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--only", default="")
    ap.add_argument("--long", action="store_true")
    ap.add_argument("--raster", default=None)
    a = ap.parse_args()
    if a.raster is None:
        from gisnav import paths
        a.raster = str(paths.PACKS / "bahamas" / "routing" / "depth.pmtiles")
    run(a)
