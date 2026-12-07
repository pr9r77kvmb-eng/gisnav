"""Bench of the bank connectors (decision 0054; pg-run #304, owner items 29 and 32): the app's router (headless
Chromium, gisnav.routebench, cold tile cache per leg) on the pack raster with connector sets loaded as the app loads
them, every route checked cell by cell against the raster (routebench.check_route).

    python scripts/waterroute_bench/run_connectors.py run <out_dir> [--variants none,pilot,full,first] [--procs 3]
    python scripts/waterroute_bench/run_connectors.py times <out_dir> [--reps 3]
    python scripts/waterroute_bench/run_connectors.py summary <out_dir>

Variants: none (no connectors), pilot (the #259 Bimini - Andros box), full (the whole-Bahamas set staged for the next
pack), first (full, with connector-first on legs of 100 km or more: item 29's proposal (a), patched into a copy of
waterrouting.js in memory; the app's file is not changed). Legs: the 13 bench legs of #259 / #260 at their sliders and
#260's 40 random bank legs (scripts/waterroute_bench/rand_legs_260.json, seed 260) at 2, 3, 4 and 6 ft. A leg that
ends "too long for this device" at the 200 MB ceiling is routed again at 256 MB (memMax), for the record only.
`times`: the long legs (>= 100 km straight) one at a time, reps x, full against first, median time.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import re
import statistics
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
from gisnav import paths  # noqa: E402

RASTER = paths.PACKS / "bahamas" / "routing" / "depth.pmtiles"
CONN = paths.DATA / "work" / "bahamas" / "connectors"
SETS = {"none": None, "pilot": CONN / "pilot-bimini-andros-259" / "connectors.pmtiles",
        "full": CONN / "connectors.pmtiles", "first": CONN / "connectors.pmtiles"}
FIRST_KM = 100.0
MEM_REASON = "leg too long for this device: add a point between"

BIM, AT = (-79.300, 25.722), (-77.7816, 24.7268)
P = {"BimEnt": (-79.2954, 25.7585), "GunCay": (-79.3031, 25.5713), "Mackie": (-78.6461, 25.6981),
     "Chub": (-77.9021, 25.4054), "Nassau": (-77.3523, 25.0840), "GHC": (-77.8455, 25.7544)}


def _mb_line():
    gpx = (REPO / "tests/fixtures/owner-route-morgans-bluff-bimini-20261206.gpx").read_text(encoding="utf-8")
    return [(float(lo), float(la)) for la, lo in re.findall(r'<trkpt lat="([-\d.]+)" lon="([-\d.]+)"', gpx)]


def legs() -> list[dict]:
    line = _mb_line()
    b = [("Bimini->Andros Town", BIM, AT, 3), ("Bimini->Andros Town", BIM, AT, 4),
         ("Bimini->Morgan's Bluff", line[-1], line[0], 4), ("Morgan's Bluff->Bimini", line[0], line[-1], 4),
         ("BimEnt->Matthew Town 783", P["BimEnt"], (-73.69, 20.95), 4),
         ("BimEnt->Matthew Town 783", P["BimEnt"], (-73.69, 20.95), 3),
         ("BimEnt->George Town 436", P["BimEnt"], (-75.77, 23.50), 4),
         ("Bimini-Chub owner", (-79.230008, 25.689994), (-77.925038, 25.41502), 4),
         ("BimEnt->Gun Cay", P["BimEnt"], P["GunCay"], 4), ("Gun Cay->Mackie", P["GunCay"], P["Mackie"], 4),
         ("Chub->Nassau", P["Chub"], P["Nassau"], 6), ("GHC->Chub", P["GHC"], P["Chub"], 4),
         ("Mackie->Chub", P["Mackie"], P["Chub"], 6)]
    out = [{"id": f"bench{i:02d}", "name": n, "a": a, "b": c, "ft": ft} for i, (n, a, c, ft) in enumerate(b)]
    rl = json.loads((Path(__file__).with_name("rand_legs_260.json")).read_text(encoding="utf-8"))
    for i, (a, c, _) in enumerate(rl):
        for ft in (2, 3, 4, 6):
            out.append({"id": f"rand{i:02d}", "name": f"random {i}", "a": tuple(a[:2]), "b": tuple(c[:2]), "ft": ft})
    return out


def first_module() -> bytes:
    """waterrouting.js with item 29 (a): on a leg of FIRST_KM or more (straight), the connector search first; if it
    finds nothing (or passes the ceiling) its tiles go and the open search runs as today, without a second
    connector attempt."""
    src = (REPO / "src/gisnav/viewer/waterrouting.js").read_text(encoding="utf-8")
    a = """  if (fa && fb) {
    const p = await findPath(depth, fa, fb, modeA(), opt, st);"""
    pre = """  if (fa && fb && depth.cget && opt.connectors !== false && lineKm([a, b]) >= %s) {
    const tc = performance.now(), held = new Set(depth.c.keys());
    st.conn_first = 'tried';
    try {
      const p = await findPath(depth, fa, fb, modeA(), { ...opt, bandOnly: 'conn', flood: false, widenSteps: [(opt.widenSteps ?? WIDEN_STEPS)[0]] }, st);
      if (p) { const r = done(p, false); st.conn_first = 'found'; st.conn_first_ms = performance.now() - tc; return r; }
    } catch (e) { if (!e || e.name !== 'MemLimit') throw e; if (opt.warm && depth.pins === 1) throw e; st.conn_first = 'mem'; }
    st.conn_first_ms = performance.now() - tc; st.proof = undefined;
    for (const k of [...depth.c.keys()]) if (!held.has(k)) depth.drop(k);
    depth.lk = depth.bk = depth.hk = depth.zk = depth.ck = -1; depth.lt = depth.bt = depth.ht = depth.zt = depth.ct = null;
    if (opt.mem) { opt.mem.release(); opt.mem.cor = opt.mem.pt = opt.mem.flood = opt.mem.clear = opt.mem.band = 0; }
  }
""" % FIRST_KM
    b = "  if (limA && fa && fb && depth.cget && !opt.legacy && opt.connectors !== false) {"
    assert src.count(a) == 1 and src.count(b) == 1, "waterrouting.js changed: update the connector-first patch"
    src = src.replace(a, pre + a).replace(b, b.replace(") {", " && !st.conn_first) {"))
    return src.encode()


def _summ(r: dict, chk: dict) -> dict:
    s = r.get("stats") or {}
    return {"found": r["found"], "reason": r["reason"], "km": round(r["km"], 3), "red_km": round(r["shallow_km"] or 0, 4),
            "ms": round(s.get("total_ms") or 0), "held_mb": round((s.get("mem_peak") or 0) / 1e6, 1),
            "conn": s.get("conn"), "conn_first": s.get("conn_first"), "band": bool(s.get("band")),
            "fallback": bool(s.get("fallback")), "cold_retry": bool(s.get("cold_retry")),
            "under_not_red": chk["under_not_red"], "red_on_deep": chk["red_on_deep"], "red": chk["red"],
            "examples": chk["examples"], "coords": r["coords"]}


def _job(args) -> list[dict]:
    variant, ft, group, opt = args
    from gisnav import routebench as RB
    conn = SETS[variant]
    mod = first_module() if variant == "first" else None
    res = RB.run_legs([(g["a"], g["b"]) for g in group], ft, RASTER, opt, module=mod, connectors=conn)
    fine = RB._Fine(RASTER)
    out = []
    for g, r in zip(group, res):
        out.append({**{k: g[k] for k in ("id", "name", "ft")}, "variant": variant, "opt": opt,
                    **_summ(r, RB.check_route(r, RASTER, ft, fine))})
    fine.close()
    return out


def run(out_dir: Path, variants: list[str], procs: int) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    L = legs()
    jobs = []
    for v in variants:
        for ft in sorted({g["ft"] for g in L}):
            grp = [g for g in L if g["ft"] == ft]
            for k in range(0, len(grp), 10):
                jobs.append((v, ft, grp[k:k + 10], {}))
    f = (out_dir / "legs.jsonl").open("a", encoding="utf-8")
    with mp.get_context("spawn").Pool(procs) as pool:
        for rows in pool.imap_unordered(_job, jobs):
            for x in rows:
                f.write(json.dumps(x) + "\n")
            f.flush()
            print(f"{rows[0]['variant']} {rows[0]['ft']} ft: {len(rows)} legs", flush=True)
        # legs over the 200 MB ceiling, again at 256 MB
        rows = [json.loads(s) for s in (out_dir / "legs.jsonl").read_text(encoding="utf-8").splitlines()]
        again = {}
        for x in rows:
            if x["reason"] == MEM_REASON and not x["opt"]:
                g = next(g for g in L if g["id"] == x["id"] and g["ft"] == x["ft"])
                again.setdefault((x["variant"], x["ft"]), []).append(g)
        for rows2 in pool.imap_unordered(_job, [(v, ft, grp, {"memMax": 256e6}) for (v, ft), grp in again.items()]):
            for x in rows2:
                f.write(json.dumps(x) + "\n")
            f.flush()
    f.close()


def times(out_dir: Path, reps: int) -> None:
    """Long legs (>= FIRST_KM straight), full against first, one leg per browser, alternating, reps times."""
    from gisnav import routebench as RB
    long_ = [g for g in legs() if RB.lineKm([g["a"], g["b"]]) >= FIRST_KM]
    f = (out_dir / "times.jsonl").open("a", encoding="utf-8")
    for rep in range(reps):
        for g in long_:
            for v in (("full", "first") if rep % 2 == 0 else ("first", "full")):
                r = _job((v, g["ft"], [g], {}))[0]
                r.pop("coords")
                f.write(json.dumps({**r, "rep": rep}) + "\n")
                f.flush()
        print(f"rep {rep} done", flush=True)
    f.close()


def summary(out_dir: Path) -> None:
    rows = [json.loads(s) for s in (out_dir / "legs.jsonl").read_text(encoding="utf-8").splitlines()]
    by = {(x["variant"], x["id"], x["ft"], json.dumps(x["opt"], sort_keys=True)): x for x in rows}
    print(json.dumps({"rows": len(rows), "under_not_red": sum(x["under_not_red"] for x in rows),
                      "red_on_deep": sum(x["red_on_deep"] for x in rows)}))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "times", "summary"])
    ap.add_argument("out", type=Path)
    ap.add_argument("--variants", default="none,pilot,full,first")
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--reps", type=int, default=3)
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run(a.out, a.variants.split(","), a.procs)
    elif a.cmd == "times":
        times(a.out, a.reps)
    else:
        summary(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
