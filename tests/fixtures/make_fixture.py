"""Regenerate the tiny synthetic test pack tests/fixtures/pack-root/fixture-tiny/ (committed; tests do not run this).

Needs GDAL (PMTiles driver), spreet, and the cached Open Sans glyphs (gisnav.assets). Run:
    python tests/fixtures/make_fixture.py
Synthetic features near Biscayne Bay; not real chart data. Not for navigation.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from gisnav import assets, manifest  # noqa: E402

PACK = HERE / "pack-root" / "fixture-tiny"
BBOX = [-80.30, 25.50, -80.20, 25.60]
SRC = {"src": "fixture", "src_date": "2026-11-28"}


def fc(features):
    return {"type": "FeatureCollection", "features": features}


def feat(geom, **props):
    return {"type": "Feature", "geometry": geom, "properties": {**SRC, **props}}


def write_sources(tmp: Path) -> list[Path]:
    areas = fc([
        feat({"type": "Polygon", "coordinates": [[[-80.29, 25.51], [-80.25, 25.51], [-80.25, 25.55],
                                                   [-80.29, 25.55], [-80.29, 25.51]]]},
             name="Shoal area", depth_ft=2, depth_m=0.6),
        feat({"type": "Polygon", "coordinates": [[[-80.25, 25.51], [-80.21, 25.51], [-80.21, 25.59],
                                                   [-80.25, 25.59], [-80.25, 25.51]]]},
             name="Deep area", depth_ft=14, depth_m=4.3),
    ])
    lines = fc([feat({"type": "LineString", "coordinates": [[-80.29, 25.57], [-80.24, 25.56], [-80.21, 25.52]]},
                     name="Test channel", kind="channel")])
    points = fc([
        feat({"type": "Point", "coordinates": [-80.27, 25.53]}, name="Rock A", kind="rock"),
        feat({"type": "Point", "coordinates": [-80.23, 25.57]}, name="Marker 2", kind="aid"),
        feat({"type": "Point", "coordinates": [-80.25, 25.55]}, name="Centre", kind="poi"),
    ])
    out = []
    for name, data in (("areas", areas), ("lines", lines), ("points", points)):
        p = tmp / f"{name}.geojson"
        p.write_text(json.dumps(data), encoding="utf-8")
        out.append(p)
    return out


def meta(order, group, display):
    return {"gisnav:order": order, "gisnav:group": group, "gisnav:display": display}


def style(palette: str) -> dict:
    night = palette == "night"
    return {
        "version": 8, "name": f"fixture-tiny ({palette}) - Not for navigation",
        "metadata": {"gisnav:palette": palette, "gisnav:not_for_navigation": True},
        "center": [-80.25, 25.55], "zoom": 11,
        "glyphs": "{PACK}/assets/glyphs/{fontstack}/{range}.pbf",
        "sprite": "{PACK}/assets/sprites/sprite",
        "sources": {"fixture": {"type": "vector", "url": "pmtiles://{PACK}/tiles/fixture.pmtiles"}},
        "layers": [
            {"id": "background", "type": "background", "metadata": meta(0, "base", "base"),
             "paint": {"background-color": "#101418" if night else "#f2efe6"}},
            {"id": "fx-areas", "type": "fill", "source": "fixture", "source-layer": "areas",
             "metadata": meta(100, "areas", "base"),
             "paint": {"fill-color": ["case", ["<", ["get", "depth_ft"], 3],
                                      "#1d3b5a" if night else "#73b6e6", "#0b1620" if night else "#ffffff"],
                       "fill-outline-color": "#4a6a8a"}},
            {"id": "fx-lines", "type": "line", "source": "fixture", "source-layer": "lines",
             "metadata": meta(800, "lines", "standard"),
             "paint": {"line-color": "#a04080" if not night else "#803060", "line-width": 3,
                       "line-dasharray": [2, 1]}},
            {"id": "fx-points", "type": "circle", "source": "fixture", "source-layer": "points",
             "metadata": meta(900, "points", "base"),
             "paint": {"circle-radius": 7, "circle-color": "#d02020", "circle-stroke-color": "#ffffff",
                       "circle-stroke-width": 2}},
            {"id": "fx-labels", "type": "symbol", "source": "fixture", "source-layer": "points",
             "metadata": meta(1000, "points", "full"),
             "layout": {"text-field": ["get", "name"], "text-font": ["Open Sans Regular"], "text-size": 13,
                        "text-offset": [0, 1.2], "text-anchor": "top", "icon-image": "fixture-star",
                        "icon-allow-overlap": True, "icon-ignore-placement": True},
             "paint": {"text-color": "#e0e0e0" if night else "#202020",
                       "text-halo-color": "#000000" if night else "#ffffff", "text-halo-width": 1.5}},
        ],
    }


def main() -> None:
    if PACK.exists():
        shutil.rmtree(PACK)
    (PACK / "tiles").mkdir(parents=True)
    tmp = HERE / "_tmp"
    tmp.mkdir(exist_ok=True)
    srcs = write_sources(tmp)
    vrt = tmp / "all.vrt"
    vrt.write_text("<OGRVRTDataSource>" + "".join(
        f'<OGRVRTLayer name="{p.stem}"><SrcDataSource>{p}</SrcDataSource><SrcLayer>{p.stem}</SrcLayer></OGRVRTLayer>'
        for p in srcs) + "</OGRVRTDataSource>", encoding="utf-8")
    subprocess.run(["ogr2ogr", "-f", "PMTiles", str(PACK / "tiles" / "fixture.pmtiles"), str(vrt),
                    "-dsco", "MINZOOM=0", "-dsco", "MAXZOOM=12", "-dsco", "NAME=fixture-tiny"], check=True)
    shutil.rmtree(tmp)
    (PACK / "styles").mkdir()
    for pal in ("day", "night"):
        (PACK / "styles" / f"{pal}.json").write_text(json.dumps(style(pal), indent=1), encoding="utf-8")
    g = PACK / "assets" / "glyphs" / "Open Sans Regular"
    g.mkdir(parents=True)
    shutil.copyfile(assets.glyph_cache() / "Open Sans Regular" / "0-255.pbf", g / "0-255.pbf")
    shutil.copyfile(assets.glyph_cache() / "LICENSE.txt", PACK / "assets" / "glyphs" / "LICENSE.txt")
    assets.build_sprites(PACK / "assets" / "sprites", HERE / "icons")
    base = {
        "pack_id": "fixture-tiny", "pack_version": "0.0.1",
        "region": {"id": "fixture-tiny", "name": "Fixture (synthetic, Biscayne Bay)", "bbox": BBOX},
        "units": {"internal": "m", "display": {"depth": "ft", "contours": "ft"}},
        "layers": [{"id": "fixture", "file": "tiles/fixture.pmtiles", "kind": "vector", "encoding": "mvt",
                    "minzoom": 0, "maxzoom": 12, "bounds": BBOX, "sources": ["fixture"],
                    "vector_layers": ["areas", "lines", "points"]}],
        "sources": [{"id": "fixture", "name": "Synthetic test features", "url": "tests/fixtures/make_fixture.py",
                     "licence": "public domain (synthetic)", "edition": "1", "edition_date": "2026-11-28",
                     "retrieved": "2026-11-28"}, assets.source_entry()],
        "styles": [{"id": "day", "file": "styles/day.json", "palette": "day"},
                   {"id": "night", "file": "styles/night.json", "palette": "night"}],
    }
    m = manifest.write(PACK, base)
    print("fixture written:", PACK, m["total_bytes"], "bytes,", len(m["files"]), "files")


if __name__ == "__main__":
    main()
