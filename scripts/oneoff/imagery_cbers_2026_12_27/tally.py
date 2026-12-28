"""The two readers' counts against the key: tally.py <area> [scratch folder]"""
import csv
import json
import sys
from pathlib import Path

O = Path("/data/runner/scratch/cbers-spots")
a = sys.argv[1]
key = {r["n"]: r for r in json.loads((O / f"key-{a}.json").read_text())}
got = {}
for w in "AB":
    d = {int(r["spot"]): (r["verdict"].strip(), r["reason"]) for r in csv.DictReader(open(O / f"read-{w}" / f"{a}.csv"))}
    assert set(d) == set(key), set(key) ^ set(d)
    got[w] = d
    n = {k: {v: sum(1 for s, (x, _) in d.items() if x == v and key[s]["kind"] == k) for v in ("false", "unsure", "good")} for k in ("spot", "control")}
    print("reader", w, n)
for s, r in sorted(key.items()):
    if r["kind"] == "control" or any(got[w][s][0] != "good" for w in "AB"):
        print(s, r["kind"], r["lonlat"], r["date"], "|", *(f"{w}: {got[w][s][0]} ({got[w][s][1]})" for w in "AB"))
