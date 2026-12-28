"""Outlines of three closures that no office publishes as data (#1176) -> src/gisnav/config/landrules_outlines.geojson, 5 decimals (1 m).

bald-ridge, east-fork: read from BLM's own georeferenced maps in the search round (closures/*.geojson with their .json: map, checksum, method).
spence-west: the state's outline of Spence & Moriarity, the part west of the East Fork county road, which is the part the rule closes.
Run from the repo root: python scripts/oneoff/landuse_b2_outlines.py CLOSURES_DIR WHMA_GEOJSON LAND_FULL_GPKG
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import shapely

folder, whma, land = map(Path, sys.argv[1:4])
w = gpd.read_file(whma)
w = w[w.WHMA_Name.str.startswith("Spence")]
road = gpd.read_file(land, layer="transportation", bbox=tuple(w.total_bounds)).to_crs(5070)
road = road[road.name == "East Fork Road"].union_all().buffer(8)
parts = shapely.get_parts(shapely.union_all(w.to_crs(5070).geometry.values).difference(road))
west = max(parts, key=lambda q: q.area)
print("parts of Spence & Moriarity, km2:", [round(q.area / 1e6, 2) for q in parts], "west of the road:", round(west.area / 1e6, 2))
rows = {"bald-ridge": ("blm-wy-maps", "2019-08-01", gpd.read_file(folder / "blm-bald-ridge-from-map.geojson").geometry.iloc[0]),
        "east-fork": ("blm-wy-maps", "2019-08-01", gpd.read_file(folder / "blm-east-fork-acec-parcels.geojson").geometry.iloc[0]),
        "spence-west": ("wgfd-land", "2025-07-14", gpd.GeoSeries([west], crs=5070).to_crs(4326).iloc[0])}
out = []
for k, (src, date, g) in rows.items():
    g = shapely.make_valid(shapely.set_precision(g, 1e-5))
    out.append(json.dumps({"type": "Feature", "properties": {"id": k, "src": src, "src_date": date}, "geometry": json.loads(shapely.to_geojson(g))}, separators=(",", ":")))
Path("src/gisnav/config/landrules_outlines.geojson").write_text('{"type":"FeatureCollection","features":[\n' + ",\n".join(out) + "\n]}\n")
