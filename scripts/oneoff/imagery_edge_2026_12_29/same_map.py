"""Proof that only colours change (#1292): the drawn style and every drawn feature of the real pack, old viewer against new.

python same_map.py OLD_VIEWER_DIR [packs dir]
"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from shoot import start

GET = """() => { const m = window.gisnav.map, s = m.getStyle(), by = {};
  for (const f of m.queryRenderedFeatures()) { const k = f.layer.id; (by[k] = by[k] || []).push(JSON.stringify([f.properties, f.geometry.type])); }
  for (const k in by) by[k].sort(); return { layers: s.layers, sources: Object.keys(s.sources).sort(), by }; }"""


def main():
    packs = sys.argv[2] if len(sys.argv) > 2 else "/data/gisnav/packs"
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        for name, viewer in (("old", Path(sys.argv[1])), ("new", None)):
            url = start(packs, viewer)
            for img in ("false", "true"):
                ctx = b.new_context(viewport={"width": 393, "height": 852})
                ctx.add_init_script(f"localStorage.setItem('gisnav:imagery:bahamas','{img}');localStorage.setItem('gisnav:inferred:bahamas','true');")
                page = ctx.new_page()
                page.goto(url + "/?sw=0&pack=bahamas")
                page.wait_for_function("document.body.dataset.ready === '1'", timeout=60000)
                for at in ("[-77.60, 25.02], zoom: 10", "[-79.30, 25.70], zoom: 12"):
                    page.evaluate(f"window.gisnav.map.jumpTo({{center: {at}}})")
                    page.wait_for_timeout(300)
                    page.wait_for_function("window.gisnav.map.loaded() && window.gisnav.map.areTilesLoaded()", timeout=60000)
                    page.wait_for_timeout(500)
                    out[name, img, at] = page.evaluate(GET)
                ctx.close()
        b.close()
    bad = 0
    for (n, img, at), o in out.items():
        if n == "new":
            continue
        w = out["new", img, at]
        new = [l for l in w["layers"] if l["id"] != "gisnav-imagery-edge"]
        assert [l["id"] for l in new] == [l["id"] for l in o["layers"]], "layer order"
        diff = [(a["id"], sorted(k for k in {*a.get("paint", {}), *c.get("paint", {})} if a.get("paint", {}).get(k) != c.get("paint", {}).get(k)))
                for a, c in zip(o["layers"], new) if json.dumps(a, sort_keys=True) != json.dumps(c, sort_keys=True)]
        same = o["by"] == w["by"]
        bad += not same or any(d[1] != ["fill-color"] for d in diff)
        print(f"imagery {img}, {at}: layers changed {diff}; drawn features {sum(map(len, o['by'].values()))} in {len(o['by'])} layers, same: {same}")
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
