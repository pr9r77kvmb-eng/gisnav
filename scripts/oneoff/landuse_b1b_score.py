"""Build 1b against the printed maps (#1184): the test sample, closed roads, kilometres per district before and after.

Run from the repo root: PYTHONPATH=src python scripts/oneoff/landuse_b1b_score.py WORK_DIR BEFORE_ROOT AFTER_ROOT
(roots as landuse_b1_workroot.sh makes them; the sample was drawn and read before the build)
"""
import csv
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from gisnav.land import agency, landuse, printed

B, BEFORE, AFTER = map(Path, sys.argv[1:4])
G = "data/work/greater-yellowstone/land/"
NAME = {"011103": "Gardiner", "011104": "Livingston", "011106": "Bozeman", "011107": "Hebgen Lake"}
cal = lambda v: landuse.parse(v.split("@")[0]) if isinstance(v, str) and v else np.full(366, landuse.SILENT)


def read(root, layer):
    g = gpd.read_file(root / G / "land-full.gpkg", layer=layer, bbox=(-111.35, 44.4, -109.2, 45.25)).to_crs(5070)
    use = [c for c in g if c.startswith("u_") or c in ("name", "ref")]
    g[use] = g[use].astype(object).where(g[use].notna(), "")
    return g


def sample(road, trail, folder, file):
    """The pack's answer at the marked place against the blind reader's table lines, all 366 days, every motor class.
    right: the days of one of the lines read. stricter: closed on days the print opens. open wrongly: open on a day no line read opens."""
    g = gpd.read_file(B / "print" / folder / "sample.geojson").to_crs(5070).set_index("tag")
    rows = {}
    for r in csv.DictReader(open(B / "print" / folder / file, encoding="utf-8"), delimiter="\t"):
        rows.setdefault(r["tag"], []).append(r)
    tally, out = {}, []
    for t, p in g.iterrows():
        lines = [r for r in rows[t] if r["section"]]
        c = pd.concat([x[x.geometry.dwithin(p.geometry, 45)] for x in (road, trail)])
        c = c.assign(d=c.distance(p.geometry)).sort_values("d")
        want = [{u: cal(v) for u, v in printed.answers([r], False).items()} for r in lines]
        for w, r in zip(want, lines):                    # a motorcycle with plates follows the cars (0065, 11)
            w["mc"] = [w["mc"], w["car"]] if r["section"].startswith("HL") else [w["mc"]]
        T = tally.setdefault(p.district, {})
        res = "no line of ours" if not len(c) else "reader could not tell" if not want else ""
        if not res:
            near = c[c.d <= c.d.iloc[0] + 12]
            named = [k for k, q in zip(near.index, near.itertuples()) if printed.number(q.ref) == printed.number(rows[t][0]["number"])]
            tried = []
            for _, q in (near.loc[named] if named else near).iterrows():
                got = {u: cal(q.get(f"u_{u}")) for u in printed.MOTOR}
                if all((a == landuse.SILENT).all() for a in got.values()):
                    tried.append("not known")
                elif any(all((got[u] == w[u]).all() for u in ("car", "ohv", "atv")) and any((got["mc"] == x).all() for x in w["mc"]) for w in want):
                    tried.append("right")
                elif any((got[u] == landuse.YES)[np.all([w[u] != landuse.YES for w in want], axis=0)].any() for u in ("car", "ohv", "atv")) or \
                        (got["mc"] == landuse.YES)[np.all([x != landuse.YES for w in want for x in w["mc"]], axis=0)].any():
                    tried.append("open wrongly")
                else:
                    tried.append("stricter")
            res = next(k for k in ("open wrongly", "right", "stricter", "not known") if k in tried)
        T[res] = T.get(res, 0) + 1
        if res != "right":
            out.append((t, p.district, "label", p.label, "read", rows[t][0]["number"], res, [(r["section"], r["dates"]) for r in lines],
                        "| map:", [(r["name"] or r.ref, r["class"], round(r.d), r.u_car, r.u_atv, r.u_mc, r.u_note) for _, r in c.head(3).iterrows()]))
    return tally, out


def km(road, units):
    out = {}
    use = road[road["u_mot"].notna() & (road["u_mot"].astype(str) != "")]
    for code, area in units.items():
        q = use[use.intersects(area)]
        L = q.geometry.intersection(area).length.values / 1000
        unk = q["u_mot"].astype(str).str.startswith("?").values.astype(bool)
        nocar = np.array([v.startswith("n") and "," not in v for v in q["u_mot"].astype(str).str.split("@").str[0]], dtype=bool)
        out[NAME[code]] = {"known": round(L[~unk].sum(), 1), "of these closed all year": round(L[~unk & nocar].sum(), 1), "not known": round(L[unk].sum(), 1)}
        if "u_note" in q:
            n = q["u_note"].astype(str).str.split(",").str[0].values
            out[NAME[code]]["why"] = {k: round(L[unk & (n == k)].sum(), 1) for k in sorted(set(n[unk]))}
    return out


def main():
    m = json.loads((AFTER / G / "agency-metas.json").read_text())
    D = agency._read(m["usfs-edw/districts"]).to_crs(5070)
    box = gpd.GeoSeries([shapely.segmentize(shapely.box(-111.30, 42.70, -109.20, 45.20), 0.05)], crs=4326).to_crs(5070).iloc[0]
    units = {c: shapely.union_all(D[D.districtorgcode.astype(str) == c].geometry.make_valid().values).intersection(box) for c in NAME}
    res = {}
    for tag, root in (("before", BEFORE), ("after", AFTER)):
        road, trail = read(root, "transportation"), read(root, "trails")
        res[tag] = {"roads km": km(road, units)}
        tm = trail[[isinstance(v, str) and v != "" for v in trail["u_atv"]] if "u_atv" in trail else slice(0)]
        res[tag]["trails with a motor answer km"] = {NAME[c]: round(tm[tm.intersects(a)].intersection(a).length.sum() / 1000, 1) for c, a in units.items()}
        op = trail[trail["u_mot"].notna() & (trail["u_mot"].astype(str) != "")]
        res[tag]["trails open to motors on some days km"] = {NAME[c]: round(op[op.intersects(a)].intersection(a).length.sum() / 1000, 1) for c, a in units.items()}
        if tag == "after":
            bad = []
            for name, folder, file in (("sample", "check", "reader3.tsv"), ("second sample", "check2", "reader4.tsv")):
                if (B / "print" / folder / file).exists():
                    res[name], x = sample(road, trail, folder, file)
                    bad += x
    print(json.dumps(res, indent=1))
    for b in bad:
        print(*b)
    (B / "score.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
