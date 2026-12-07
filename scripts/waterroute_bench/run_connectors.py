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
            if x["reason"] == MEM_REASON and not x["opt"] and x["variant"] in variants:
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


def _owner_offsets(coords) -> dict:
    """Farthest point of a route from the owner's Bimini - Morgan's Bluff line, and from that line together with
    the Andros Town - Nicholls line (km, UTM 17N)."""
    import geopandas as gpd
    import numpy as np
    import shapely
    feats = json.loads((REPO / "curated" / "bahamas-channels-owner.geojson").read_text(encoding="utf-8"))["features"]
    g = {f["id"]: shapely.geometry.shape(f["geometry"]) for f in feats
         if f.get("id") in ("own-bimini-morgans-bluff", "rt-andros-town-nicholls")}
    to = lambda geom: gpd.GeoSeries([geom], crs=4326).to_crs(32617).iloc[0]
    r = to(shapely.LineString(coords))
    mb, both = to(g["own-bimini-morgans-bluff"]), to(shapely.union_all(list(g.values())))
    pts = [r.interpolate(t) for t in np.linspace(0, r.length, 600)]
    return {"max_off_mb_km": round(max(mb.distance(q) for q in pts) / 1000, 1),
            "max_off_both_km": round(max(both.distance(q) for q in pts) / 1000, 1),
            "km_over_500m_off_both": round(sum(both.distance(q) > 500 for q in pts) / len(pts) * r.length / 1000, 1)}


def summary(out_dir: Path) -> None:
    """summary.json and summary.md in out_dir."""
    from gisnav import routebench as RB
    rows = [json.loads(s) for s in (out_dir / "legs.jsonl").read_text(encoding="utf-8").splitlines()]
    base = {(x["variant"], x["id"], x["ft"]): x for x in rows if not x["opt"]}
    hi = {(x["variant"], x["id"], x["ft"]): x for x in rows if x["opt"]}
    variants = sorted({x["variant"] for x in rows}, key=["none", "pilot", "full", "first"].index)
    keys = sorted({(x["id"], x["ft"]) for x in rows})
    name = {x["id"]: x["name"] for x in rows}
    straight = {g["id"]: RB.lineKm([g["a"], g["b"]]) for g in legs()}
    S: dict = {"checks": {}, "too_long": {}, "pilot_to_full": [], "price": [], "first": []}
    for v in variants:
        rv = [x for x in rows if x["variant"] == v]
        S["checks"][v] = {"routes": len(rv), "found": sum(x["found"] for x in rv),
                          "under_not_red": sum(x["under_not_red"] for x in rv),
                          "red_on_deep": sum(x["red_on_deep"] for x in rv),
                          "conn_found": sum(x["conn"] == "found" for x in rv),
                          "conn_first_found": sum(x.get("conn_first") == "found" for x in rv)}
        S["too_long"][v] = [{"leg": name[i], "id": i, "ft": ft,
                             "at_256": (lambda h: None if h is None else {"found": h["found"], "km": h["km"],
                                                                           "red_km": h["red_km"], "held_mb": h["held_mb"],
                                                                           "reason": h["reason"]})(hi.get((v, i, ft)))}
                            for (vv, i, ft), x in base.items() if vv == v and x["reason"] == MEM_REASON]
    sig = lambda x: (x["found"], x["reason"], json.dumps(x["coords"]))
    for i, ft in keys:
        p, f, n = base.get(("pilot", i, ft)), base.get(("full", i, ft)), base.get(("none", i, ft))
        if p and f and sig(p) != sig(f):
            S["pilot_to_full"].append({"leg": name[i], "id": i, "ft": ft,
                                       "pilot": {k: p[k] for k in ("found", "reason", "km", "red_km", "conn")},
                                       "full": {k: f[k] for k in ("found", "reason", "km", "red_km", "conn")}})
        if n and f and f["conn"] == "found":
            S["price"].append({"leg": name[i], "id": i, "ft": ft, "km_none": n["km"] if n["found"] else None,
                               "red_none": n["red_km"], "reason_none": n["reason"], "km_full": f["km"],
                               "ratio": round(f["km"] / n["km"], 3) if n["found"] and n["km"] else None})
        fs = base.get(("first", i, ft))
        if f and fs and straight[i] >= FIRST_KM:
            S["first"].append({"leg": name[i], "id": i, "ft": ft, "straight_km": round(straight[i], 1),
                               "full": {k: f[k] for k in ("found", "reason", "km", "red_km", "held_mb", "ms", "conn")},
                               "first": {k: fs[k] for k in ("found", "reason", "km", "red_km", "held_mb", "ms",
                                                            "conn_first")},
                               "same_route": sig(f) == sig(fs)})
    tf = out_dir / "times.jsonl"
    if tf.exists():
        tr = [json.loads(s) for s in tf.read_text(encoding="utf-8").splitlines()]
        for e in S["first"]:
            for v in ("full", "first"):
                ms = [t["ms"] for t in tr if t["id"] == e["id"] and t["ft"] == e["ft"] and t["variant"] == v]
                if ms:
                    e[v]["ms_median"] = statistics.median(ms)
                    e[v]["reps"] = len(ms)
    a3 = base.get(("full", "bench00", 3))
    if a3 and a3["found"]:
        S["andros_3ft_full"] = {"km": a3["km"], "red_km": a3["red_km"], "conn": a3["conn"], **_owner_offsets(a3["coords"])}
    ap = base.get(("pilot", "bench00", 3))
    if ap and ap["found"]:
        S["andros_3ft_pilot"] = {"km": ap["km"], **_owner_offsets(ap["coords"])}
    (out_dir / "summary.json").write_text(json.dumps(S, indent=1), encoding="utf-8")
    print(json.dumps({k: S[k] for k in ("checks", "too_long")}, indent=1))
    print("pilot -> full changed:", len(S["pilot_to_full"]))
    for e in S["pilot_to_full"]:
        print("  ", json.dumps(e))
    pr = [e for e in S["price"] if e["ratio"]]
    print("connector routes:", len(S["price"]), "with a route without connectors:", len(pr),
          "> 1 % longer:", sum(e["ratio"] > 1.01 for e in pr), "max:", max((e["ratio"] for e in pr), default=None))
    for e in sorted(S["price"], key=lambda e: -(e["ratio"] or 0))[:12]:
        print("  ", json.dumps(e))
    print("item 29, long legs:")
    for e in S["first"]:
        print("  ", json.dumps(e))
    for k in ("andros_3ft_full", "andros_3ft_pilot"):
        print(k, S.get(k))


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
