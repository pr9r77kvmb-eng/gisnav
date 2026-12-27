"""Share of a pack box per PAD-US fee manager, and what is blank (private or unknown). pg-run #1174, read only.
Usage: PROJ_DATA=... python -I scripts/oneoff/landuse_ownership_2026_12_27.py PACKS_DIR region w s e n"""
import sys
import warnings

import pyogrio
import shapely

warnings.filterwarnings("ignore")
packs, r, *b = sys.argv[1:]
box = shapely.box(*map(float, b))
import geopandas as gpd  # noqa: E402

g = pyogrio.read_dataframe(f"{packs}/{r}/features/land.gpkg", layer="protected").to_crs(5070)
boxm = gpd.GeoSeries([box], crs=4326).segmentize(0.02).to_crs(5070).iloc[0]
A = boxm.area / 1e6
fee = g[g.feat_class == "fee"]
print(r, "box km2", round(A))
for (m, a), x in sorted(fee.groupby(["manager", "access"]), key=lambda t: -t[1].area.sum()):
    s = x.area.sum() / 1e6
    if s > A * 0.0005:
        print(f"  {m:5s} {a}  {s:8.0f} km2 {100 * s / A:5.1f} %  parts {len(x)}")
u = shapely.union_all(shapely.make_valid(shapely.simplify(fee.geometry.values, 5)), grid_size=0.1).area / 1e6
print(f"  blank (no fee owner in the pack): {A - u:.0f} km2 {100 * (A - u) / A:.1f} %")
e = g[g.feat_class == "easement"]
print("  easements km2", round(e.area.sum() / 1e6), e.area.groupby(e.access).sum().div(1e6).round().to_dict())
