"""Mock pictures for the land-use plan (#1174): today's screenshots with real data drawn over them and a hand-written card.

Nothing here touches the viewer. The lines and areas come from the fetched files, projected onto the screenshot; the card
texts are written by hand from the sources named in docs/research/2026-12-27-land-use-discovery.md.
Usage: python landuse_mocks_2026_12_27.py SHOTS_DIR DATA_DIR LAND_GPKG OUT_DIR
"""
import base64
import math
import re
import sys
from pathlib import Path

import geopandas as gpd
from playwright.sync_api import sync_playwright
from shapely import force_2d, make_valid
from shapely.geometry import box

SHOTS, DATA, LAND, OUT = (Path(a) for a in sys.argv[1:5])
W, H, TODAY = 390, 844, (12, 27)
RANGE = re.compile(r"(\d{1,2})/(\d{1,2})\s*-\s*(\d{1,2})/(\d{1,2})")


def is_open(text):
    spans = RANGE.findall(text or "")
    if not spans:
        return None
    ok = False
    for m1, d1, m2, d2 in spans:
        a, b = (int(m1), int(d1)), (int(m2), int(d2))
        ok |= (a <= TODAY <= b) if a <= b else (TODAY >= a or TODAY <= b)
    return ok


class View:
    """Web Mercator view of the screenshot (512 px tiles, as MapLibre)."""

    def __init__(self, z, lat, lon):
        self.s = 512 * 2 ** z
        self.cx, self.cy = self.merc(lon, lat)

    def merc(self, lon, lat):
        y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
        return (lon + 180) / 360 * self.s, (1 - y / math.pi) / 2 * self.s

    def px(self, lon, lat):
        x, y = self.merc(lon, lat)
        return x - self.cx + W / 2, y - self.cy + H / 2

    def bbox(self):
        def inv(x, y):
            lon = (x - W / 2 + self.cx) / self.s * 360 - 180
            t = math.pi * (1 - 2 * (y - H / 2 + self.cy) / self.s)
            return lon, math.degrees(math.atan(math.sinh(t)))
        (w, n), (e, s) = inv(0, 0), inv(W, H)
        return w, s, e, n

    def path(self, geom):
        def seq(cs, close):
            pts = [self.px(*c[:2]) for c in cs]
            return "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + ("Z" if close else "")
        out = []
        for g in getattr(geom, "geoms", [geom]):
            if g.geom_type == "Polygon":
                out += [seq(r.coords, True) for r in (g.exterior, *g.interiors)]
            elif g.geom_type == "LineString":
                out.append(seq(g.coords, False))
        return "".join(out)


def load(path, v, **kw):
    g = gpd.read_file(path, bbox=v.bbox(), **kw).to_crs(4326)
    g["geometry"] = [force_2d(make_valid(q)) for q in g.geometry]
    return g


def svg_paths(rows, v, style):
    return "".join(f'<path d="{v.path(g)}" {style}/>' for g in rows)


GREEN, RED, BLUE = "#1a7f37", "#c62828", "#1f5fa8"
LINE = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'


def road_overlay(v):
    m = load(DATA / "fs-mvum-roads.geojson", v)
    m["o"] = [is_open(t) for t in m["passengervehicle_datesopen"]]
    s = svg_paths(m.geometry, v, f'{LINE} stroke="#fff" stroke-width="7"')
    s += svg_paths(m[m.o == True].geometry, v, f'{LINE} stroke="{GREEN}" stroke-width="4"')            # noqa: E712
    return s + svg_paths(m[m.o == False].geometry, v, f'{LINE} stroke="{RED}" stroke-width="4" stroke-dasharray="9 6"')  # noqa: E712


def land_overlay(v):
    p = load(LAND, v, layer="protected")
    fee = p[(p.feat_class == "fee") & ~p.geometry.is_empty]
    blank = box(*v.bbox()).difference(fee.geometry.union_all())
    return ('<defs><pattern id="h" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            '<line x1="0" y1="0" x2="0" y2="9" stroke="#8d6e63" stroke-width="1.6" opacity=".55"/></pattern></defs>'
            + svg_paths([blank], v, 'fill="url(#h)" fill-rule="evenodd" stroke="#8d6e63" stroke-width="1"'))


def winter_overlay(v):
    z = load(DATA / "tcd-winter-zones.geojson", v)
    out = ""
    for stat, col in (("Restricted", "#8e6bbf"), ("Closed", "#6a1b9a")):
        out += svg_paths(z[z.TravelStat == stat].geometry, v,
                         f'fill="{col}" fill-opacity=".45" stroke="{col}" stroke-width="1" fill-rule="evenodd"')
    return out


def trail_overlay(v):
    t = load(DATA / "fs-trails.geojson", v)
    t = t[t.trail_name.astype(str).str.contains("POLE CREEK")]
    no = t.bicycle_restricted.notna()
    s = svg_paths(t.geometry, v, f'{LINE} stroke="#fff" stroke-width="7"')
    s += svg_paths(t[~no].geometry, v, f'{LINE} stroke="{GREEN}" stroke-width="4"')
    return s + svg_paths(t[no].geometry, v, f'{LINE} stroke="{BLUE}" stroke-width="4"')


def unknown_overlay(v):
    t = load(LAND, v, layer="transportation")
    t = t[t.maint_level.notna() & t.mvum.isna()]
    return (svg_paths(t.geometry, v, f'{LINE} stroke="#fff" stroke-width="7"')
            + svg_paths(t.geometry, v, f'{LINE} stroke="#777" stroke-width="4" stroke-dasharray="2 7"'))


Y, N = f'<b style="color:{GREEN}">Yes</b>', f'<b style="color:{RED}">No</b>'


def table(rows):
    return "<table>" + "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows) + "</table>"


def legend(items):
    return '<div class="leg">' + "".join(f"<div>{i}</div>" for i in items) + "</div>"


def key(col, text, dash=""):
    return f'<svg width="30" height="8"><path d="M1 4H29" stroke="{col}" stroke-width="4" stroke-dasharray="{dash}"/></svg> {text}'


MOCKS = {
    "A-road": ("2-road-shadow-mountain", (13.3, 43.7120, -110.5950), road_overlay,
               [key(GREEN, "open to cars today"), key(RED, "closed today", "9 6")],
               '<h1>Shadow Mountain Road, FS 30340</h1><div class="sub">Forest road · Bridger-Teton, Jackson Ranger District</div>'
               '<div class="big no">Closed to motor vehicles today (27 Dec). Opens 1 May</div>'
               + table([("Cars, ATVs, motorcycles", "1 May to 30 Nov"), ("E-bikes", "1 May to 30 Nov"),
                        ("Park", "Right beside the road, clear of traffic, no damage. Not off across the land"),
                        ("Camp", "Marked sites only; 5 days at most, 1 May to Labor Day"), ("Dogs", Y + "; on a leash in camp sites")])
               + '<div class="src">Forest Service vehicle map, data of 28 Nov 2026 · Camping order 04-03-24-204, to 10 Jul 2029 · '
                 'Jackson Ranger District 307-739-5400</div>'),
    "B-trail": ("6-wilderness-edge-pole-creek", (14.0, 43.0075, -109.7203), trail_overlay,
                [key(GREEN, "foot, horse, bicycle"), key(BLUE, "foot, horse")],
                '<h1>Pole Creek Trail, 7119</h1><div class="sub">Forest trail · Bridger Wilderness from here on</div>'
                + table([("On foot", Y), ("Horses, pack stock", Y), ("Bicycles, e-bikes", N + " (wilderness)"),
                         ("Motorcycles, ATVs", N), ("Dogs", Y + "; on a leash at trailheads and camps"),
                         ("Camp", "14 days in any 30 at most; food stored bear-safe")])
                + '<div class="src">Forest Service trail data, 28 Nov 2026 · Orders 04-03-328 (to 1 Jul 2030) and 04-03-23-201 · '
                  'Pinedale Ranger District</div>'),
    "C-land": ("3-checkerboard-daniel", (12.2, 42.9900, -110.1850), land_overlay,
               ['<svg width="30" height="12"><rect width="30" height="12" fill="url(#h)" stroke="#8d6e63"/></svg> not recorded as public'],
               '<h1>Not recorded as public land</h1><div class="big unk">Treat as private: ask the owner before you enter</div>'
               '<div class="src">Manager of the land: PAD-US 4.1 (state land of 2012, BLM of 2022)</div>'),
    "E-not-known": ("8-hebgen-horse-butte", (13.0, 44.7587, -111.2150), unknown_overlay,
                    [key("#777", "not known: ask", "2 7")],
                    '<h1>Horse Butte Road, FS 610</h1><div class="sub">Forest road · Custer Gallatin, Hebgen Lake Ranger District</div>'
                    '<div class="big unk">Not known whether it is open to motor vehicles today</div>'
                    + table([("Ask", "Hebgen Lake Ranger District, 406-823-6961"), ("Why", "The national vehicle-map data holds nothing "
                             "for this district; its printed 2025 map does")])
                    + '<div class="src">Forest road list, 28 Nov 2026 · Vehicle map: no data</div>'),
    "D-winter": ("0-overview-z8", (8.0, 43.6, -110.3), winter_overlay,
                 ['<svg width="16" height="12"><rect width="16" height="12" fill="#6a1b9a" opacity=".6"/></svg> closed in winter',
                  '<svg width="16" height="12"><rect width="16" height="12" fill="#8e6bbf" opacity=".6"/></svg> restricted'],
                 '<h1>Porcupine Creek to Poison Creek</h1><div class="sub">Winter range, elk, deer and moose · Bridger-Teton, Jackson</div>'
                 '<div class="big no">No entry today, on foot or on skis either. Opens 1 May, 6 am</div>'
                 '<div class="src">Order 04-03-24-205, to 1 May 2029 · zones: Teton Conservation District, 20 Nov 2026</div>'),
}

CSS = """body{margin:0;font:15px/1.35 system-ui,'DejaVu Sans',sans-serif;color:#111}
#p{position:relative;width:390px;height:844px;overflow:hidden}#p>img,#p>svg.o{position:absolute;left:0;top:0;width:390px;height:844px}
.card{position:absolute;left:0;right:0;bottom:0;background:#fff;border-radius:12px 12px 0 0;padding:12px 14px 14px;
box-shadow:0 -1px 5px #0005}.card h1{font-size:17px;margin:0 0 2px}.sub{color:#444;font-size:13px;margin-bottom:6px}
.big{font-weight:700;font-size:16px;margin:6px 0;padding:6px 9px;border-radius:7px}.no{background:#fdecea;color:#a31515}
.ok{background:#e8f5e9;color:#14612a}.unk{background:#eee;color:#333}table{border-collapse:collapse;width:100%;font-size:14px}
td{padding:4px 4px 4px 0;border-top:1px solid #e4e4e4;vertical-align:top}td:first-child{width:104px;color:#444}
.src{font-size:11.5px;color:#555;margin-top:7px}.leg{position:absolute;right:8px;top:44px;background:#fffd;border-radius:8px;
padding:7px 9px;font-size:12px;line-height:1.6}.tag{position:absolute;right:8px;top:8px;background:#ffd54f;font:700 12px sans-serif;
padding:5px 9px;border-radius:6px}"""

OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    br = p.webkit.launch()
    page = br.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
    for name, (shot, view, overlay, leg, card) in MOCKS.items():
        img = base64.b64encode((SHOTS / f"{shot}.png").read_bytes()).decode()
        page.set_content(f'<style>{CSS}</style><div id="p"><img src="data:image/png;base64,{img}">'
                         f'<svg class="o">{overlay(View(*view)) if overlay else ""}</svg><div class="tag">MOCK, not built</div>'
                         f'{legend(leg) if leg else ""}<div class="card">{card}</div></div>')
        page.evaluate("() => document.querySelector('img').decode()")
        page.screenshot(path=str(OUT / f"{name}.png"))
        print(name)
