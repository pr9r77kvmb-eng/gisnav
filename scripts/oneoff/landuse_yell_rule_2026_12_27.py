"""Yellowstone's trail layer (USESTOCK) against the trails its Superintendent's Compendium of 2026-09-17 closes to stock (#1174).

Usage: python -I landuse_yell_rule_2026_12_27.py DATA_DIR   (needs yell-trails.geojson)
"""
import sys

import geopandas as gpd

CLOSED = ["artist paint", "artist point", "point sublime", "avalanche peak", "beaver pond", "bunsen peak", "clear lake", "duck lake",
          "dunanda falls", "elephant back", "fairy falls", "ferris fork", "harlequin lake", "lava creek", "lost lake",
          "monument geyser", "natural bridge", "north rim", "south rim", "osprey falls", "pelican valley nature",
          "pelican creek nature", "purple mountain", "riverside", "seven mile", "sevenmile", "sheepeater", "shoshone geyser",
          "storm point", "tower fall", "trout lake", "union falls overlook", "north fork", "upper terrace", "washburn hot",
          "west thumb overlook", "wraith falls"]
g = gpd.read_file(f"{sys.argv[1]}/yell-trails.geojson").to_crs(32612)
g["km"] = g.length / 1000
print("km by USESTOCK", g.groupby("USESTOCK").km.sum().round().to_dict())
g["k"] = [next((c for c in CLOSED if c in str(n).lower()), None) for n in g.TRLNAME]
m = g[g.k.notna()]
print("named closed by the compendium, km by what the layer says", m.groupby("USESTOCK").km.sum().round(1).to_dict())
print(m[m.USESTOCK == "Yes"].groupby("TRLNAME").km.sum().round(1).to_dict())
