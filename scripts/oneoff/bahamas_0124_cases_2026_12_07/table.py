"""table.py before-checks.json after-checks.json [--tier 1,2] : markdown tables of the 0.1.24 route cases (pg-run #311).
before: the 0.1.23 pack (no connectors: the 0.1.23 app); after: 0.1.24 with variants app / pilot_off / none.
Columns per variant: km, red km, time (s; a busy box), connector use; A = blocking cells (un-red over cells under the
slider on the shipped raster / of them published); B = raw satellite disagreements: isolated / runs (m)."""
import json
import sys


def key(r):
    return (r["id"], r["variant"])


def cell(r):
    if r is None:
        return "-"
    if r.get("err"):
        return "ERROR"
    if not r["found"]:
        why = [x for x in r["reason"] if x]
        return "not found" + (f" ({why[0][:40]})" if why else "")
    conn = [c for c in r.get("conn") or [] if c]
    s = f"{r['km']:.2f} km, red {r['red_km']:.3f}, {r['ms'] / 1000:.1f} s"
    if conn:
        s += f", conn {'/'.join(map(str, conn))}"
    return s


def chk(r):
    if r is None or r.get("err") or "A" not in r:
        return "-"
    a, b = r["A"], r["B"]
    return f"{a['under'] + a['nodata']}/{a['published_under']}; {b['isolated']} / {b['runs']} ({b['run_m']} m)"


def main():
    before = {key(r): r for r in json.load(open(sys.argv[1]))}
    after = {key(r): r for r in json.load(open(sys.argv[2]))}
    tiers = {int(t) for t in (sys.argv[4].split(",") if len(sys.argv) > 4 else ["1", "2"])}
    ids = sorted({(r["id"], r["tier"], r["name"], r["ft"]) for r in after.values()})
    print("| case | ft | 0.1.23 (app, no connectors) | 0.1.24 app (connectors + traced pieces) | 0.1.24 traced off | "
          "0.1.24 no connectors | A blocking (app/off/none) | B sat isolated / runs (app) |")
    print("|---|---|---|---|---|---|---|---|")
    for i, t, n, ft in ids:
        if t not in tiers:
            continue
        b = before.get((i, "none"))
        ap, po, no = after.get((i, "app")), after.get((i, "pilot_off")), after.get((i, "none"))
        A = " / ".join(chk(x).split(";")[0] if x else "-" for x in (ap, po, no))
        B = chk(ap).split("; ")[1] if ap and "A" in ap else "-"
        print(f"| {n} | {ft} | {cell(b)} | {cell(ap)} | {cell(po)} | {cell(no)} | {A} | {B} |")


if __name__ == "__main__":
    main()
