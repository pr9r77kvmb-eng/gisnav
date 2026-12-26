"""Offline name index (owner item O2): gisnav.search builds search/names.json from the workstreams' GeoPackages."""
import geopandas as gpd
from shapely.geometry import LineString, Point, Polygon

from gisnav import paths, search


def _write(path, layer, rows, cols=("name", "class")):
    path.parent.mkdir(parents=True, exist_ok=True)
    g = gpd.GeoDataFrame([dict(zip(cols, r[:-1])) for r in rows], geometry=[r[-1] for r in rows], crs=4326)
    g.to_file(path, layer=layer, driver="GPKG")


def test_index_merges_names_and_skips_amenities(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    work = tmp_path / "work" / "r"
    land = work / "land" / "land-full.gpkg"
    _write(land, "places", [("Jackson", "place", Point(-110.76, 43.48)),
                            ("Jackson", "place", Point(-110.75, 43.49)),           # 1.3 km: same place
                            ("Moose", "place", Point(-110.71, 43.65))])
    _write(land, "poi", [("Grand Teton", "peak", Point(-110.802, 43.741)),
                         ("Grand Teton", "peak", Point(-110.8021, 43.7411)),       # OSM + NPS copy: one entry
                         ("Lupine Meadows Toilet", "toilets", Point(-110.73, 43.73)),
                         ("Death Canyon Trailhead", "trailhead", Point(-110.78, 43.65))])
    _write(land, "trails", [("Cascade Canyon Trail", "trail", LineString([(-110.75, 43.76), (-110.78, 43.77)])),
                            ("Cascade Canyon Trail", "trail", LineString([(-110.78, 43.77), (-110.81, 43.78)])),
                            ("Cascade Canyon Trail", "trail", LineString([(-111.5, 44.5), (-111.51, 44.51)]))])
    _write(work / "inland" / "inland-full.gpkg", "water",
           [("Jenny Lake", "lake", Polygon([(-110.74, 43.75), (-110.72, 43.75), (-110.72, 43.77), (-110.74, 43.77)])),
            ("", "lake", Polygon([(-110.6, 43.6), (-110.59, 43.6), (-110.59, 43.61)]))])
    _write(work / "marine" / "marine-full.gpkg", "seaare",
           [("Outside", Point(-100.0, 30.0))], cols=("objnam",))                    # outside the bbox below
    idx = search.build("r", bbox=[-112, 43, -110, 45])
    kinds = [k for k, _ in idx["kinds"]]
    by = {}
    for r in idx["names"]:
        by.setdefault((r[0], kinds[r[1]]), []).append(r)
    assert len(by[("Jackson", "place")]) == 1 and len(by[("Grand Teton", "peak")]) == 1
    assert ("Moose", "place") in by and ("Death Canyon Trailhead", "trailhead") in by
    assert not any("Toilet" in n for n, _ in by)                                    # amenities are not searchable
    trails = by[("Cascade Canyon Trail", "trail")]
    assert len(trails) == 2                                                          # two touching pieces + one far away
    near = min(trails, key=lambda r: abs(r[2] + 110.78))
    assert near[4:8] == [-110.81, 43.76, -110.75, 43.78]            # bbox of both pieces
    assert len(near) == 10 and near[8]                                                # and the tiles it runs through (0062)
    lake = by[("Jenny Lake", "lake")][0]
    assert -110.74 <= lake[2] <= -110.72 and 43.75 <= lake[3] <= 43.77
    assert ("Outside", "sea") not in by and "" not in {n for n, _ in by}
    p, n = search.write("r", tmp_path / "pack", bbox=[-112, 43, -110, 45])
    assert p == tmp_path / "pack" / "search" / "names.json" and n == len(idx["names"])
