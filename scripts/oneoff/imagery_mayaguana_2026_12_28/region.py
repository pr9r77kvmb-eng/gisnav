"""The water that may change, EPSG:3857: Mayaguana's box, and of each named square what is drawn from it (its square less the squares on top of it,
borders followed every 500 m: a straight UTM line is a curve on the map)."""
import geopandas as gpd
import shapely

from gisnav.imagery import bahamas as B
from gisnav.imagery import s2
from gisnav.imagery import water as W

BOX = {"mayaguana": (-73.20, 22.20, -72.60, 22.52)}


def changed(areas):
    mask = W.to3857(B.masks(cache_only=True)["s2"])
    sq = {}
    for c in sorted(s2.plan(cache_only=True, job=B.S2_JOB)["tiles"]):
        epsg, g = s2.median_square(c, B.S2_JOB)[:2]
        sq[c] = gpd.GeoSeries([g.segmentize(500)], crs=epsg).to_crs(3857).iloc[0]
    out = []
    for a in areas:
        g = W.to3857(shapely.box(*BOX[a])) if a in BOX else sq[a].difference(shapely.union_all([v for k, v in sq.items() if k < a]))
        out.append(mask.intersection(g))
    return shapely.union_all(out)
