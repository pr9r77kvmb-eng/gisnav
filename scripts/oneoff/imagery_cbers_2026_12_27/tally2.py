"""Counts of the fresh readers C and D over the mixed set (README, changes): tally2.py"""
import collections
import csv
import json
from pathlib import Path

O = Path("/data/runner/scratch/cbers-spots")
H = Path(__file__).parent / "reads"
key = {r["n"]: r for r in json.loads((O / "key-mixed.json").read_text())}
got = {}
for w in "CD":
    got[w] = {int(r["spot"]): (r["verdict"].strip(), r["reason"]) for r in csv.DictReader(open(O / f"read-{w}/mixed.csv"))}
    assert set(got[w]) == set(key), set(key) ^ set(got[w])
    (H / f"mixed-{w}.csv").write_text("spot,area,number_in_area,verdict,reason\n" + "".join(
        f"{n},{key[n]['set']},{key[n]['old']},{v},{t}\n" for n, (v, t) in sorted(got[w].items())))
    for a in ("grand-bahama", "acklins-one", "exuma"):
        c = collections.Counter(v for n, (v, _) in got[w].items() if key[n]["set"] == a)
        print("reader", w, a, dict(c), "| rule:", f"{c['false'] + c['unsure']} of 9 known false caught, 7 needed" if a == "grand-bahama" else f"{c['false']} false of 40, 2 allowed")
for n, r in sorted(key.items(), key=lambda v: (v[1]["set"], v[0])):
    if any(got[w][n][0] != "good" for w in "CD"):
        print(r["set"], r["old"], r["lonlat"], "|", *(f"{w}: {got[w][n][0]} ({got[w][n][1]})" for w in "CD"))
