"""The built Bahamas pack draws the inferred spot depths from z6, not only from z10 (owner, 2026-12-27; Bahamas 0.1.28). Skipped without the pack."""
import gzip
import json

import pytest

from gisnav import paths, serve
from gisnav.sdb import layers as L
from gisnav.sdb import overview as O

PACK = paths.PACKS / "bahamas"
pytestmark = pytest.mark.skipif(not (PACK / "tiles" / "depth-sdb.pmtiles").exists(), reason="Bahamas pack not built")


def _spots(name: str, zoom: int) -> dict:
    """{(x, y) in world pixels at z13: depth_ft} of one zoom's sdb_spot features, read from the tiles; buffers dropped."""
    import mapbox_vector_tile as mvt
    from pmtiles.reader import MmapSource, all_tiles
    out = {}
    f = 1 << (13 - zoom)
    with (PACK / "tiles" / f"{name}.pmtiles").open("rb") as fh:
        for (z, tx, ty), data in all_tiles(MmapSource(fh)):
            if z != zoom:
                continue
            raw = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
            lay = mvt.decode(raw, default_options={"y_coord_down": True}).get("sdb_spot")
            for q in lay["features"] if lay else []:
                pts = q["geometry"]["coordinates"]
                for u, v in [pts] if q["geometry"]["type"] == "Point" else pts:
                    if 0 <= u < lay["extent"] and 0 <= v < lay["extent"]:
                        out[(tx + u / lay["extent"]) * 256 * f, (ty + v / lay["extent"]) * 256 * f] = q["properties"]["depth_ft"]
    return out


def test_pack_carries_the_overview_figures_and_none_is_deeper_than_its_cell():
    m = json.loads((PACK / "manifest.json").read_text(encoding="utf-8"))
    lyr = next((x for x in m["layers"] if x["id"] == O.LAYER), None)
    assert lyr and (lyr["minzoom"], lyr["maxzoom"]) == O.ZOOMS and lyr["vector_layers"] == ["sdb_spot"]
    st = json.loads((PACK / "styles" / "day.json").read_text(encoding="utf-8"))
    assert next(x for x in st["layers"] if x["id"] == "sdb-overview-spot")["maxzoom"] == 10
    assert "Thomas" in st["sources"][O.LAYER]["attribution"]
    z10 = {**_spots(L.LAYER, 10), **_spots(L.HD.layer, 10)}
    assert len(z10) > 5000
    n = {}
    for cell, zoom, _ in O.LATTICE:
        far = _spots(O.LAYER, zoom)
        n[zoom] = len(far)
        # 1 px margin: tile rounding may carry a figure over its cell's edge
        cells = {}
        for (x, y), ft in far.items():
            if min(x % cell, y % cell, cell - x % cell, cell - y % cell) > 1:
                k = (int(x // cell), int(y // cell))
                cells[k] = min(cells.get(k, 999), ft)
        seen = 0
        for (x, y), ft in z10.items():
            k = (int(x // cell), int(y // cell))
            if k in cells and min(x % cell, y % cell, cell - x % cell, cell - y % cell) > 1:
                seen += 1
                assert cells[k] <= ft, (zoom, k)
        assert seen > 1000
    assert n[6] < n[7] < n[8], n


def test_viewer_draws_them_beside_the_chart_figures_at_phone_size():
    pw = pytest.importorskip("playwright.sync_api")
    from test_viewer import Server
    js = """() => { const m = window.gisnav.map, r = {};
      for (const id of ['sdb-overview-spot', 'marine-soundg', 'sdb-spot', 'sdb-hd-spot']) r[id] = m.getLayer(id) ? new Set(
        m.queryRenderedFeatures({layers: [id]}).map((f) => f.geometry.coordinates.map((c) => c.toFixed(3)).join())).size : 0;
      return r; }"""
    with Server(serve.create_app(packs_dir=paths.PACKS)) as srv, pw.sync_playwright() as p:
        br = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = br.new_context(viewport={"width": 393, "height": 852}, device_scale_factor=3, is_mobile=True, has_touch=True).new_page()

        def drawn(z, lat, lon):
            page.evaluate("([z, x, y]) => window.gisnav.map.jumpTo({center: [x, y], zoom: z})", [z, lon, lat])
            page.wait_for_timeout(300)
            page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=60000)
            page.wait_for_timeout(700)
            return page.evaluate(js)
        page.goto(f"{srv.url}/?pack=bahamas&sw=0#map=7/24.5/-78.6")
        page.wait_for_function("document.body.dataset.ready === '1'", timeout=60000)
        assert drawn(7, 24.5, -78.6)["sdb-overview-spot"] == 0                     # the switch is off
        page.evaluate("document.querySelector('#inferred').click()")
        for z in (6, 7, 8, 9):
            r = drawn(z, 24.5, -78.6)
            assert r["sdb-overview-spot"] >= 25 and r["marine-soundg"] >= 25, (z, r)
        far = drawn(9.9, 23.9, -76.2)
        near = drawn(10, 23.9, -76.2)
        br.close()
    assert far["sdb-overview-spot"] >= 15 and far["sdb-spot"] == 0
    assert near["sdb-overview-spot"] == 0 and near["sdb-spot"] + near["sdb-hd-spot"] >= 10       # z10 on: as before
