"""Bahamas POI review page: the 120 research features with a `review` list, numbered for a one-by-one check.

    python -m gisnav.review_bahamas          # page + decisions template
    python -m gisnav.review_bahamas apply    # verdicts -> poi-verified.geojson (apply_verdicts)

Writes data/work/bahamas/review/review.html (self-contained: data inline, MapLibre and basemaps from the web; open
it from disk in a browser) and, only if it does not exist yet, decisions.json (one empty verdict per item; the
review chat fills it in, so it is never overwritten).

Items are ordered by their first issue in ISSUE_ORDER, then island group, then name, and numbered R001-R120. The
key back to the research file is `poi_idx` (feature index in poi-verified.geojson) plus `name`.
Verdicts the review chat may record (VERDICTS): keep (no change), verified (position confirmed on imagery: confidence
to med), move / redraw (new_geometry, GeoJSON in EPSG:4326), demote (stops driving imagery), drop (removed).
`apply` reads the research file as it was before any verdict (poi-verified.pre-review.geojson, copied once on the
first run), so it can be rerun after verdicts change; poi_idx stays valid because drops are removed last.
Context layers: the other 296 POIs, the 18 m line (`shallow`, decision 0021) and the P1/P2 class areas (0020),
simplified to about 50 m. Basemaps are for looking only; nothing from them goes into a pack.
"""
from __future__ import annotations

import json

import geopandas as gpd
import pyogrio
import shapely
from shapely.geometry import mapping

from . import paths

ISSUE_ORDER = [
    "on_land",
    "single_source_low_confidence_p1",
    "deep_fishing_spot_drives_imagery",
    "route_over_land",
    "oversized_polygon",
    "flat_mostly_on_land",
    "flat_drawn_as_rough_rectangle",
]
ISSUE_LABEL = {
    "on_land": "point on land",
    "single_source_low_confidence_p1": "low-confidence P1 point",
    "deep_fishing_spot_drives_imagery": "deep fishing spot drives imagery",
    "route_over_land": "route over land",
    "oversized_polygon": "polygon over 2,000 km2",
    "flat_mostly_on_land": "flat mostly on land",
    "flat_drawn_as_rough_rectangle": "flat drawn as rough rectangle",
}
VERDICTS = ["keep", "verified", "move", "redraw", "demote", "drop"]
CONF_RANK = {"low": 0, "med": 1, "high": 2}
# attributes computed from the old geometry; cleared when the geometry changes
STALE_ON_MOVE = ("on_land", "land_dist_m", "gebco_depth_m", "gebco_tid", "deep", "depth_uncertain")
GEOM_FAMILY = {"Point": "point", "MultiPoint": "point", "LineString": "line", "MultiLineString": "line",
               "Polygon": "polygon", "MultiPolygon": "polygon"}
SIMPLIFY_DEG = 0.0005  # about 50 m


def out_dir():
    p = paths.DATA / "work" / "bahamas" / "review"
    p.mkdir(parents=True, exist_ok=True)
    return p


def issue_key(text: str) -> str:
    return text.split(":", 1)[0].strip()


def items(src=None) -> tuple[list[dict], list[dict]]:
    """Review items (sorted, numbered) and the other POIs, as GeoJSON features."""
    src = src or paths.DATA / "work" / "bahamas" / "research" / "poi-verified.geojson"
    feats = json.loads(src.read_text(encoding="utf-8"))["features"]
    rev, other = [], []
    for i, f in enumerate(feats):
        p = f["properties"]
        if not p.get("review"):
            other.append({"type": "Feature", "geometry": f["geometry"],
                          "properties": {"name": p.get("name"), "kind": p.get("kind"), "poi_idx": i}})
            continue
        keys = sorted({issue_key(r) for r in p["review"]}, key=ISSUE_ORDER.index)
        rev.append({"type": "Feature", "geometry": f["geometry"], "properties": {
            **{k: p.get(k) for k in ("name", "kind", "subkind", "island_group", "confidence", "coord_method",
                                     "notes", "priority_guess", "gebco_depth_m", "land_dist_m", "drives_imagery",
                                     "depth_min_m", "depth_max_m", "confidence_reason")},
            "sources": p.get("sources") or [], "review": p["review"], "issue": keys[0], "issues": keys,
            "poi_idx": i}})
    rev.sort(key=lambda f: (ISSUE_ORDER.index(f["properties"]["issue"]), f["properties"]["island_group"] or "",
                            f["properties"]["name"] or ""))
    for n, f in enumerate(rev, 1):
        f["properties"]["id"] = f"R{n:03d}"
        g = shapely.geometry.shape(f["geometry"])
        f["properties"]["bbox"] = [round(v, 5) for v in g.bounds]
    return rev, other


def context() -> dict:
    """18 m line and P1/P2 areas, simplified, as GeoJSON FeatureCollections."""
    out = {}
    mk = paths.mask_gpkg("bahamas")
    cl = paths.DATA / "work" / "bahamas" / "priority" / "classes.gpkg"
    for name, path, layer in (("shallow", mk, "shallow"), ("P1", cl, "P1"), ("P2", cl, "P2")):
        g = pyogrio.read_dataframe(path, layer=layer).geometry
        geom = shapely.simplify(shapely.union_all(g.values), SIMPLIFY_DEG, preserve_topology=True)
        geom = shapely.set_precision(geom, 1e-5)
        out[name] = {"type": "FeatureCollection",
                     "features": [{"type": "Feature", "properties": {}, "geometry": mapping(geom)}]}
    return out


def decisions_template(rev: list[dict]) -> list[dict]:
    return [{"id": f["properties"]["id"], "poi_idx": f["properties"]["poi_idx"], "name": f["properties"]["name"],
             "issues": f["properties"]["issues"], "verdict": None, "new_geometry": None, "note": ""} for f in rev]


def build() -> dict:
    rev, other = items()
    ctx = context()
    data = {"review": {"type": "FeatureCollection", "features": rev},
            "other": {"type": "FeatureCollection", "features": other},
            "context": ctx, "issue_order": ISSUE_ORDER, "issue_label": ISSUE_LABEL}
    d = out_dir()
    html = PAGE.replace("/*DATA*/null", json.dumps(data, separators=(",", ":"), ensure_ascii=False))
    (d / "review.html").write_text(html, encoding="utf-8")
    dec = d / "decisions.json"
    if not dec.exists():
        dec.write_text(json.dumps(decisions_template(rev), indent=1, ensure_ascii=False), encoding="utf-8")
    counts = {k: sum(1 for f in rev if k in f["properties"]["issues"]) for k in ISSUE_ORDER}
    return {"items": len(rev), "other": len(other), "by_issue": counts,
            "html_mb": round((d / "review.html").stat().st_size / 1e6, 2)}


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bahamas POI review</title>
<link rel="stylesheet" href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css">
<script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
<style>
 html,body{margin:0;height:100%;font:14px/1.4 system-ui,sans-serif;color:#1b1b1b}
 #wrap{display:flex;height:100%}
 #side{width:380px;display:flex;flex-direction:column;border-right:1px solid #ccc;background:#fafafa}
 #map{flex:1}
 #top{padding:8px;border-bottom:1px solid #ddd;display:flex;flex-wrap:wrap;gap:6px;align-items:center}
 #top select,#top button{font:inherit;padding:3px 6px}
 #list{flex:0 0 38%;overflow:auto;border-bottom:1px solid #ddd}
 #list div{padding:3px 8px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 #list div:hover{background:#eee} #list div.sel{background:#dbe8ff}
 #list .id{font-variant-numeric:tabular-nums;color:#555;margin-right:6px}
 .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;vertical-align:middle}
 #detail{flex:1;overflow:auto;padding:8px}
 #detail h3{margin:0 0 4px} #detail table{border-collapse:collapse} #detail td{padding:1px 6px 1px 0;vertical-align:top}
 #detail td:first-child{color:#666;white-space:nowrap} .iss{color:#a00}
 #click{position:absolute;bottom:8px;left:396px;background:#fff;padding:4px 8px;border-radius:4px;
        box-shadow:0 1px 4px #0004;font-variant-numeric:tabular-nums}
 #legend{position:absolute;top:8px;right:8px;background:#fffe;padding:6px 8px;border-radius:4px;box-shadow:0 1px 4px #0004}
 #legend label{display:block}
</style></head><body>
<div id="wrap">
 <div id="side">
  <div id="top">
   <button id="prev" title="previous (p)">&larr;</button><button id="next" title="next (n)">&rarr;</button>
   <select id="filter"><option value="">all issues</option></select>
   <span id="count"></span>
  </div>
  <div id="list"></div>
  <div id="detail">Pick an item. Keys: n / p for next and previous. Click the map to read a position.</div>
 </div>
 <div id="map"></div>
</div>
<div id="click">click the map for lon, lat</div>
<div id="legend">
 <b>Basemap</b>
 <label><input type="radio" name="bm" value="esri" checked> Esri World Imagery (view only)</label>
 <label><input type="radio" name="bm" value="eox"> Sentinel-2 cloudless 2023 (EOX)</label>
 <label><input type="radio" name="bm" value="osm"> OpenStreetMap</label>
 <b>Context</b>
 <label><input type="checkbox" data-l="shallow" checked> 18 m line (GEBCO)</label>
 <label><input type="checkbox" data-l="P1" checked> P1 areas</label>
 <label><input type="checkbox" data-l="P2"> P2 areas</label>
 <label><input type="checkbox" data-l="other" checked> other POIs</label>
</div>
<script>
const D = /*DATA*/null;
const COL = {on_land:'#e41a1c', single_source_low_confidence_p1:'#ff7f00', deep_fishing_spot_drives_imagery:'#984ea3',
  route_over_land:'#377eb8', oversized_polygon:'#a65628', flat_mostly_on_land:'#f781bf', flat_drawn_as_rough_rectangle:'#4daf4a'};
const colExpr = ['match', ['get','issue'], ...Object.entries(COL).flat(), '#000'];
const BM = {
 esri: {tiles:['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
        attribution:'Esri, Maxar, Earthstar Geographics and the GIS user community', maxzoom:19},
 eox: {tiles:['https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2023_3857/default/g/{z}/{y}/{x}.jpg'],
        attribution:'Sentinel-2 cloudless 2023 by EOX IT Services GmbH (contains modified Copernicus Sentinel data 2023)', maxzoom:15},
 osm: {tiles:['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], attribution:'&copy; OpenStreetMap contributors', maxzoom:19}};
// Labels need glyphs; MapLibre's demo glyph server is free to use.
const style = {version:8, glyphs:'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf', sources:{}, layers:[]};
for (const [k,v] of Object.entries(BM)) {
  style.sources['bm-'+k] = {type:'raster', tiles:v.tiles, tileSize:256, maxzoom:v.maxzoom, attribution:v.attribution};
  style.layers.push({id:'bm-'+k, type:'raster', source:'bm-'+k, layout:{visibility: k==='esri'?'visible':'none'}});
}
const map = new maplibregl.Map({container:'map', style, bounds:[[-80.75,20.8],[-72.6,27.6]], maxZoom:19});
map.addControl(new maplibregl.NavigationControl(), 'top-left');
map.addControl(new maplibregl.ScaleControl({unit:'metric'}), 'bottom-right');
const feats = D.review.features;
let shown = feats, cur = -1;
map.on('load', () => {
  for (const k of ['shallow','P1','P2']) map.addSource(k, {type:'geojson', data:D.context[k]});
  map.addLayer({id:'shallow', type:'line', source:'shallow', paint:{'line-color':'#00e5ff','line-width':1}});
  map.addLayer({id:'P1', type:'line', source:'P1', paint:{'line-color':'#ffff00','line-width':1.2,'line-dasharray':[2,1]}});
  map.addLayer({id:'P2', type:'line', source:'P2', paint:{'line-color':'#ffd0a0','line-width':1,'line-dasharray':[1,1]}, layout:{visibility:'none'}});
  map.addSource('other', {type:'geojson', data:D.other});
  map.addLayer({id:'other', type:'circle', source:'other', filter:['==',['geometry-type'],'Point'],
    paint:{'circle-radius':3,'circle-color':'#fff','circle-stroke-color':'#333','circle-stroke-width':1}});
  map.addSource('rev', {type:'geojson', data:D.review});
  map.addSource('sel', {type:'geojson', data:{type:'FeatureCollection', features:[]}});
  map.addLayer({id:'rev-fill', type:'fill', source:'rev', filter:['==',['geometry-type'],'Polygon'],
    paint:{'fill-color':colExpr,'fill-opacity':0.12}});
  map.addLayer({id:'rev-line', type:'line', source:'rev', filter:['!=',['geometry-type'],'Point'],
    paint:{'line-color':colExpr,'line-width':2}});
  map.addLayer({id:'rev-pt', type:'circle', source:'rev', filter:['==',['geometry-type'],'Point'],
    paint:{'circle-radius':6,'circle-color':colExpr,'circle-stroke-color':'#fff','circle-stroke-width':1.5}});
  map.addLayer({id:'rev-lab', type:'symbol', source:'rev', layout:{'text-field':['get','id'],'text-size':11,
    'text-offset':[0,1.1],'text-anchor':'top','text-font':['Open Sans Semibold']},
    paint:{'text-color':'#fff','text-halo-color':'#000','text-halo-width':1.2}});
  map.addLayer({id:'sel-line', type:'line', source:'sel', filter:['!=',['geometry-type'],'Point'],
    paint:{'line-color':'#fff','line-width':4,'line-opacity':0.9}});
  map.addLayer({id:'sel-pt', type:'circle', source:'sel', filter:['==',['geometry-type'],'Point'],
    paint:{'circle-radius':11,'circle-color':'rgba(0,0,0,0)','circle-stroke-color':'#fff','circle-stroke-width':3}});
  const h = location.hash.slice(1); const i = feats.findIndex(f => f.properties.id === h);
  if (i >= 0) pick(i);
});
const fsel = document.getElementById('filter');
for (const k of D.issue_order) { const o = document.createElement('option'); o.value = k;
  o.textContent = D.issue_label[k] + ' (' + feats.filter(f => f.properties.issues.includes(k)).length + ')'; fsel.append(o); }
function renderList() {
  const L = document.getElementById('list'); L.innerHTML = '';
  shown.forEach(f => { const p = f.properties, d = document.createElement('div');
    d.innerHTML = `<span class="dot" style="background:${COL[p.issue]}"></span><span class="id">${p.id}</span>${esc(p.name)}`;
    d.onclick = () => pick(feats.indexOf(f)); d.dataset.id = p.id; L.append(d); });
  document.getElementById('count').textContent = shown.length + ' items';
}
function esc(s){ return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function pick(i) {
  cur = i; const f = feats[i], p = f.properties; location.hash = p.id;
  document.querySelectorAll('#list div').forEach(d => d.classList.toggle('sel', d.dataset.id === p.id));
  const s = document.querySelector('#list div.sel'); if (s) s.scrollIntoView({block:'nearest'});
  map.getSource('sel')?.setData({type:'FeatureCollection', features:[f]});
  const [w,so,e,n] = p.bbox;
  if (f.geometry.type === 'Point') map.flyTo({center:[w,so], zoom:14});
  else map.fitBounds([[w,so],[e,n]], {padding:60, maxZoom:15});
  const src = p.sources.map(s => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.publisher || s.url)}</a>`).join('<br>');
  const pos = f.geometry.type === 'Point' ? f.geometry.coordinates.map(v => v.toFixed(5)).join(', ') : '';
  const rows = [['issues', p.review.map(r => `<span class="iss">${esc(r)}</span>`).join('<br>')],
    ['kind', esc(p.kind) + (p.subkind ? ' / ' + esc(p.subkind) : '')], ['group', esc(p.island_group)],
    ['confidence', esc(p.confidence)], ['priority', 'P' + esc(p.priority_guess) + (p.drives_imagery ? ', drives imagery' : '')],
    ['position', pos], ['placed by', esc(p.coord_method)], ['depth', `GEBCO ${p.gebco_depth_m ?? '-'} m; stated ${p.depth_min_m ?? '-'} to ${p.depth_max_m ?? '-'} m`],
    ['land distance', p.land_dist_m == null ? '-' : p.land_dist_m + ' m (negative = in water)'],
    ['notes', esc(p.notes)], ['sources', src], ['file index', 'poi_idx ' + p.poi_idx]];
  document.getElementById('detail').innerHTML = `<h3>${p.id} ${esc(p.name)}</h3><table>` +
    rows.map(r => `<tr><td>${r[0]}</td><td>${r[1]}</td></tr>`).join('') + '</table>';
}
function step(d) { const ids = shown.map(f => feats.indexOf(f)); if (!ids.length) return;
  const k = ids.indexOf(cur); pick(ids[(k < 0 ? 0 : (k + d + ids.length) % ids.length)]); }
document.getElementById('prev').onclick = () => step(-1);
document.getElementById('next').onclick = () => step(1);
document.addEventListener('keydown', e => { if (e.target.tagName === 'SELECT') return;
  if (e.key === 'n') step(1); if (e.key === 'p') step(-1); });
fsel.onchange = () => { shown = fsel.value ? feats.filter(f => f.properties.issues.includes(fsel.value)) : feats; renderList();
  const flt = fsel.value ? ['in', fsel.value, ['get','issues']] : null;
  for (const [l, b] of Object.entries(base_)) map.setFilter(l, flt ? (b ? ['all', b, flt] : flt) : b); };
const base_ = {'rev-fill':['==',['geometry-type'],'Polygon'], 'rev-line':['!=',['geometry-type'],'Point'], 'rev-pt':['==',['geometry-type'],'Point'], 'rev-lab':null};
document.querySelectorAll('input[name=bm]').forEach(r => r.onchange = () => {
  for (const k of Object.keys(BM)) map.setLayoutProperty('bm-'+k, 'visibility', r.value === k ? 'visible' : 'none'); });
document.querySelectorAll('input[data-l]').forEach(c => c.onchange = () =>
  map.setLayoutProperty(c.dataset.l, 'visibility', c.checked ? 'visible' : 'none'));
map.on('click', e => { const t = `${e.lngLat.lng.toFixed(5)}, ${e.lngLat.lat.toFixed(5)}`;
  document.getElementById('click').textContent = 'clicked: ' + t + ' (copied)'; navigator.clipboard?.writeText(t).catch(() => {}); });
renderList();
</script></body></html>
"""


def _raise_conf(p: dict) -> None:
    """Owner-confirmed position: confidence at least med (1 km buffer, not 2); never lowers high."""
    if CONF_RANK.get(p.get("confidence"), 0) < CONF_RANK["med"]:
        p["confidence"] = "med"


def apply_verdicts(features: list[dict], decisions: list[dict], bbox: list[float]) -> tuple[list[dict], dict]:
    """Return (new feature list, counts per verdict). Raises ValueError on any inconsistency; nothing is half-done.

    Every decision must carry a verdict in VERDICTS, a poi_idx whose name matches, and at most one decision per
    poi_idx. move needs a Point; redraw needs the same geometry family as the old feature (a route stays a line, a
    flat stays a polygon), valid and inside bbox (lon/lat). Each reviewed feature gets review_id, review_verdict and
    review_note; the original `review` list is kept."""
    out = [json.loads(json.dumps(f)) for f in features]
    seen, drop, errs = set(), set(), []
    counts = {v: 0 for v in VERDICTS}
    x0, y0, x1, y1 = bbox
    for d in decisions:
        rid, i, v, g = d.get("id"), d.get("poi_idx"), d.get("verdict"), d.get("new_geometry")
        if v not in VERDICTS:
            errs.append(f"{rid}: verdict {v!r}")
            continue
        if not isinstance(i, int) or not 0 <= i < len(out) or i in seen:
            errs.append(f"{rid}: poi_idx {i!r} missing or repeated")
            continue
        seen.add(i)
        f = out[i]
        p = f["properties"]
        if p.get("name") != d.get("name"):
            errs.append(f"{rid}: name {d.get('name')!r} != {p.get('name')!r} at poi_idx {i}")
            continue
        if v in ("move", "redraw"):
            try:
                geom = shapely.geometry.shape(g)
            except Exception as e:  # noqa: BLE001 - any parse error is a bad verdict
                errs.append(f"{rid}: new_geometry unreadable ({e})")
                continue
            want = "point" if v == "move" else GEOM_FAMILY.get(f["geometry"]["type"])
            if GEOM_FAMILY.get(geom.geom_type) != want or geom.is_empty or not geom.is_valid:
                errs.append(f"{rid}: {v} needs a valid {want}, got {geom.geom_type}")
                continue
            bx0, by0, bx1, by1 = geom.bounds
            if bx0 < x0 or by0 < y0 or bx1 > x1 or by1 > y1:
                errs.append(f"{rid}: new_geometry outside the region box")
                continue
            f["geometry"] = mapping(geom)
            for k in STALE_ON_MOVE:
                if k in p:
                    p[k] = None
            _raise_conf(p)
        elif g is not None:
            errs.append(f"{rid}: {v} must not carry new_geometry")
            continue
        if v == "verified":
            _raise_conf(p)
        elif v == "demote":
            p["drives_imagery"] = False
        elif v == "drop":
            drop.add(i)
        p.update(review_id=rid, review_verdict=v, review_note=d.get("note", ""))
        counts[v] += 1
    if errs:
        raise ValueError("verdicts not applied:\n  " + "\n  ".join(errs))
    return [f for i, f in enumerate(out) if i not in drop], counts


def apply(log=print) -> dict:
    """decisions.json -> research/poi-verified.geojson, from the pre-review copy (made on the first run)."""
    from .regions import get
    research = paths.DATA / "work" / "bahamas" / "research"
    cur, orig = research / "poi-verified.geojson", research / "poi-verified.pre-review.geojson"
    if not orig.exists():
        orig.write_bytes(cur.read_bytes())
        log(f"  kept the pre-review file as {orig.name}")
    fc = json.loads(orig.read_text(encoding="utf-8"))
    dec = json.loads((out_dir() / "decisions.json").read_text(encoding="utf-8"))
    n0 = len(fc["features"])
    feats, counts = apply_verdicts(fc["features"], dec, get("bahamas").box.bbox)
    fc["features"] = feats
    tmp = cur.with_suffix(".tmp")
    tmp.write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    tmp.replace(cur)
    return {"features_before": n0, "features_after": len(feats), "verdicts": counts}


if __name__ == "__main__":
    import sys
    print(json.dumps(apply() if sys.argv[1:] == ["apply"] else build(), indent=1))
