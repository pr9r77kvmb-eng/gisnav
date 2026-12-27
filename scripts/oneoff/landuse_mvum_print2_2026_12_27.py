"""Seasons printed on two 2025 motor vehicle use maps (read from the picture) against the national data set (#1174).

Usage: python -I landuse_mvum_print2_2026_12_27.py fs-mvum-roads.geojson
Sources: Bridger-Teton, Pinedale back sheet (FS-873-0402 series); Shoshone South Zone back sheet (FS-873-0214), both 2025.
"""
import collections
import json
import sys

PIN = {   # printed number, leading 37 of the data left out
    "04/15-12/15": "0740A 0740B 0740C 0747 0747A 0741 0749G",
    "05/01-11/30": "0744 0744A 0745 0746 0753G 0755 0756 0757 0758A 0758B 0758E 0762 0762A 0763 0763B 0766 0767 0767A 0768 0768A "
                   "0768B 0769 0864 0864A 0864B 0864D 0865 0868 0869 0870 0871 0872 0873 0758",
    "01/01-12/31": "0743A 0752 0753 0753A 0753B 0753E 0783 0850A 0851 0853 0854 0855 0856 0857 0858 0858A 0862 0862A 0874 0875 0880 "
                   "0880A 0880B 0881 0881B 0882 0882A 0882B 0884 0886 0887 0887A 0888 0888A 0888B 0888C 0889 0890 0892 0893 0894 "
                   "0894A 0895 0895A 0896 0896A 0896B 0897 0898 0899 0899A 0899B 0899C 0899D 0899E 0899F 0899G"}
SHO = {"05/15-12/16": "277 277.2A 277.2B 277.2D 501 503 505 505.1C 505.1E 505.1F 505.1G 506 506.1A 506.1B 556 556.2A 556.2B 719 730",
       "07/01-03/30": "514 513 511",
       "04/15-12/01": "300 302 304 305 306 307 308 309 310 335 355"}
data = collections.defaultdict(set)
for f in json.load(open(sys.argv[1]))["features"]:
    p = f["properties"]
    for k, v in p.items():
        if k.endswith("_datesopen") and v:
            data[p["id"]].add(v)
for name, table, pre in (("Pinedale", PIN, "37"), ("Shoshone South", SHO, "")):
    tot = collections.Counter()
    for dates, roads in table.items():
        for r in roads.split():
            got = data.get(pre + r)
            res = "not in the pack box" if got is None else "same" if dates in got else "differs"
            tot[res] += 1
            if res == "differs":
                print(name, r, "print", dates, "data", sorted(got))
    print(name, dict(tot))
