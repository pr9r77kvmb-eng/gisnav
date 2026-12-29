// Depth at a tapped point, with how it is known (decision 0049). Reads the routing raster's fine cell (plane 0 depth,
// plane 1 source / survey code; waterrouting.js) and the chart's depth area under the tap (DEPARE drval1_ft /
// drval2_ft), and says it in words: depth, source, confidence (high / medium / low).
//   plane 1: 1-6 CATZOC of the charted value (A1, A2 high; B medium; C, D, U low); 7 satellite-derived depth inside a
//   wide chart band or where no chart covers (0049; since 0050 the estimate less 1 ft); 8 the owner's own depth
//   (high, local knowledge); 11 a bridged gap along a known line (0051 amendment 2026-12-28: low, inferred; packs
//   built before it carry 8 there). Rasters merged before 0049 carry 4 or 5 on satellite depths and no chart band.
// Owner direction (2026-12-03): the readout names the source; an inferred value (a satellite-derived depth, codes 7,
// or 4 / 5 where no chart band lies under the tap) reads in orange (INFERRED_COLOR, the inferred-feature orange of the
// style), a published or owner-measured value in the usual ink. The Data quality colours are retired.

export const CONF_SDB = 7, CONF_OWNER = 8, CONF_SDB_LOOSE = 9, CONF_GEBCO = 10, CONF_BRIDGE = 11;
export const KNOWN_MAX = CONF_BRIDGE;              // a higher code comes from a newer pack: never read as chart (finding 7)
export const BAND_ZOOM = 12;                       // marine tiles carry the finest depth band from here (config/marine.yaml)
export const WIDE_BAND_M = 3, WIDE_TOP_M = 3;       // as gisnav.depthconf: DRVAL2 - DRVAL1 >= 3 m and 0 <= DRVAL1 < 3 m
export const INFERRED_COLOR = '#9a3d00';            // gisnav.sdb.style.INK day
const ZOC = { 1: 'A1', 2: 'A2', 3: 'B', 4: 'C', 5: 'D', 6: 'U' };

// routing cell value -> charted whole feet (values are ceil(ft x 3.048) dm)
export const vToFt = (v) => Math.floor(v / 3.048 + 1e-6);

// stored metres -> charted whole feet (waterroute.charted_ft: NOAA truncates feet-compiled values to 0.1 m)
export function chartedFt(m) {
  if (m == null || !Number.isFinite(+m)) return null;
  m = +m;
  const f = Math.ceil(m / 0.3048 - 1e-9);
  return f * 0.3048 < m + 0.1 - 1e-9 ? f : Math.floor(m / 0.3048 + 1e-9);
}

// The chart's depth area at a point from its DEPARE properties (drval1_m, drval2_m), or null.
export function bandOf(props) {
  if (!props || props.drval1_m == null || props.drval2_m == null) return null;
  return { m1: +props.drval1_m, m2: +props.drval2_m, d1: chartedFt(props.drval1_m), d2: chartedFt(props.drval2_m) };
}

function inRing(r, x, y) {
  let c = false;
  for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
    const [xi, yi] = r[i], [xj, yj] = r[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}
const inPoly = (rings, x, y) => inRing(rings[0], x, y) && !rings.slice(1).some((h) => inRing(h, x, y));

// Properties of the first depth area (GeoJSON features, lon/lat) holding the point, or null: for a tap where no
// depth-area layer is drawn (the Imagery preset), from map.querySourceFeatures('marine', {sourceLayer: 'depare'}).
export function depareAt(features, lon, lat) {
  for (const f of features || []) {
    const g = f.geometry;
    if (!g) continue;
    const polys = g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : [];
    if (polys.some((p) => inPoly(p, lon, lat))) return f.properties;
  }
  return null;
}

export function isWide(band) {
  if (!band || band.m1 == null || band.m2 == null) return false;
  return band.m1 >= 0 && band.m1 < WIDE_TOP_M && band.m2 - band.m1 >= WIDE_BAND_M - 1e-9;
}

// A gap without any depth between a bank and deep water, opened along a line the owner vouched for (gisnav.deepwater
// bridge): the line is known, the depth is not.
const BRIDGED = 'bridged, inferred: no depth is known here; this one is copied from the shallower end of the gap, along a known line. Not measured';

// Source of a not-water cell (v 0) by its code (critique finding 20): the zero is not always the chart's.
function blockedSource(code) {
  if (code === CONF_SDB || code === CONF_SDB_LOOSE) {
    return { source: 'inferred: satellite imagery shows land or drying here (Sentinel-2), no chart figure', confidence: 'medium', inferred: true };
  }
  if (code === CONF_OWNER) return { source: "owner's observation", confidence: 'high', inferred: false };
  if (code === CONF_GEBCO) return { source: 'inferred: GEBCO 2026 global grid', confidence: 'low', inferred: true };
  if (code === CONF_BRIDGE) return { source: BRIDGED, confidence: 'low', inferred: true };
  if (code > KNOWN_MAX) return unknownSource(code);
  return { source: code >= 1 && code <= 6 ? `chart, survey zone ${ZOC[code]}` : 'chart', confidence: 'high', inferred: false };
}
const unknownSource = (code) => ({ source: `source unknown to this app version (code ${code}): update the app`,
                                   confidence: 'low', inferred: true });

// v, code: the cell; band: bandOf(DEPARE properties at the point), or null; opt.bandUnread: the map is zoomed out past
// BAND_ZOOM, so the chart's finest depth band was not read (the readout says so rather than change its wording with
// zoom, critique finding 14); opt.chartHere: a chart depth area of some band lies under the tap (then a pre-0049 code 4
// or 5 is the chart's, not a satellite depth).
// Returns null where the raster has nothing, else {depth, source, confidence, inferred}.
export function describe(v, code, band, opt = {}) {
  if (v == null || v === 255) return null;
  if (v === 0) return { depth: 'none: land, drying, or blocked by a hazard', ...blockedSource(code) };
  const ft = v >= 251 ? null : vToFt(v);
  const d = ft == null ? 'more than 82 ft (25 m)' : `${ft} ft`;
  const bandTxt = band && band.d1 != null && band.d2 != null ? `chart band ${band.d1}-${band.d2} ft` : null;
  // zoomed out past BAND_ZOOM over a chart depth area: the band was not read, so a satellite cell (7, 9) that may be
  // held at the band's limit shows the routed value only and says to zoom in (review #147 finding 1); "no chart here"
  // only where no depth area of any band lies under the tap
  const unreadChart = !bandTxt && !!opt.bandUnread && !!opt.chartHere;
  const zoomIn = `; zoom in to ${BAND_ZOOM} or closer for the chart's depth band`;
  if (code === CONF_OWNER) {
    return { depth: d, source: `owner's observation${bandTxt ? `, held inside the ${bandTxt}` : ''}`,
             confidence: 'high', inferred: false };
  }
  if (code === CONF_SDB) {
    // 0050: the cell holds the satellite estimate less 1 ft (the router's margin); inside a chart band it may be
    // held at the band's limit, so only the routed value is shown there
    const dd = bandTxt || ft == null || unreadChart ? d : `about ${ft + 1} ft by the satellite estimate (routed depth ${ft} ft)`;
    // inside a chart band from 0 ft the estimate may lie next to a published reading (0051 item 3): no 250 m clause
    return { depth: dd, source: `inferred: satellite-derived (Sentinel-2; typical error 0.3-0.5 m, 1 point in 10 off by 1.5 m or more)${bandTxt ? `, held inside the ${bandTxt}` : unreadChart ? zoomIn : ', no chart here'}`,
             confidence: 'medium', inferred: true };
  }
  if (code === CONF_GEBCO) {
    return { depth: d, source: 'inferred: GEBCO 2026 global grid (open water between the banks, about 450 m cells); not surveyed for navigation',
             confidence: 'low', inferred: true };
  }
  if (code === CONF_BRIDGE) return { depth: d, source: BRIDGED, confidence: 'low', inferred: true };
  if (code === CONF_SDB_LOOSE) {
    // 0051: the satellite estimate where the model's routing check could not vouch for the pixel; the router counts
    // it 2 ft shallower and flags a stretch over it where that routed depth is under the slider + 1.5 ft (owner
    // item 42, 2026-12-07)
    const dd = bandTxt || ft == null || unreadChart ? d : `about ${ft + 2} ft by the satellite estimate (routed depth ${ft} ft)`;
    return { depth: dd, source: `inferred: satellite-derived (Sentinel-2) outside the model's checked range, so the router keeps 2 ft in hand and flags a route here with under 1.5 ft over the slider${bandTxt ? `; held inside the ${bandTxt}` : unreadChart ? zoomIn : ', no chart here'}`,
             confidence: 'low', inferred: true };
  }
  if (!band && !opt.chartHere && (code === 4 || code === 5)) {
    return { depth: d, source: 'inferred: satellite-derived (no chart here; Sentinel-2; typical error 0.3-0.5 m, 1 point in 10 off by 1.5 m or more)',
             confidence: code === 4 ? 'medium' : 'low', inferred: true };
  }
  if (code > KNOWN_MAX || code < 0) return { depth: d, ...unknownSource(code) };
  const zoc = ZOC[code] ? `survey zone ${ZOC[code]}` : 'survey quality not stated';
  const unread = !band && opt.bandUnread ? zoomIn : '';
  if (isWide(band) && ft === band.d1) {
    return { depth: `${band.d1} to ${band.d2} ft (the router uses ${band.d1} ft)`,
             source: `chart depth band only, ${zoc}: the depth inside is not known`, confidence: 'low', inferred: false };
  }
  const conf = code === 1 || code === 2 ? 'high' : code === 3 ? 'medium' : 'low';
  return { depth: band && ft === band.d1 ? `${d} or more (${bandTxt})` : d, source: `chart, ${zoc}${unread}`, confidence: conf,
           inferred: false };
}

// Satellite depth areas (sdb-area, sdb-hd-area) in the orange family, never the chart's own blue (critique finding 6,
// decision 0049): the same band edges as the chart (config/depth_bands.yaml), shallower = darker. gisnav.sdb.style
// writes the same expression into new packs; the viewer applies it to packs built before (inferredAreaPaint).
export const INFERRED_AREA_FILL = ['case', ['<', ['coalesce', ['get', 'drval1_ft'], 0], 0], '#d9c3a5',
  ['step', ['coalesce', ['get', 'drval1_ft'], 0], '#f2b27a', 3, '#f6c79e', 6, '#f9dbbf', 12, '#fcebdc', 30, '#fef7f0']];
export const isInferredArea = (l) => !!l && l.type === 'fill' && /^sdb-(hd-)?area$/.test(l.id);
// A style layer with its fill set to INFERRED_AREA_FILL when it is a satellite depth area, else unchanged.
export function inferredAreaPaint(l) {
  if (!isInferredArea(l)) return l;
  return { ...l, paint: { ...(l.paint || {}), 'fill-color': INFERRED_AREA_FILL } };
}

// Fewer inferred lines and figures at mid zoom (owner, 2026-12-07: "at intermediate/higher zoom levels the inferred
// coral and other features are way too busy"). Measured on the Bahamas 0.1.24 pack: the 10 m layer's z12 tile at
// Douglas Channel draws 1,300 contour lines, 86 % of them closed rings under 16 px across and three in four at 18-30 ft,
// each a double line (dark orange on a white halo), plus a figure every 2 px of padding
// (scripts/oneoff/declutter_measure_2026_12_07.py). So, by zoom:
// - contours: 6 and 12 ft below z13, 3 ft from z13, 9 ft from z14, every level the tiles carry (every foot to 12 ft,
//   18-30 ft) from z15; the 18-30 ft ones and the in-between feet lighter; a thinner line;
// - the white halo only under the 3 and 6 ft lines (the ones a boat must see), and fainter;
// - spot figures and contour labels further apart;
// - the satellite 0-3 ft band as a light orange fill over the imagery (SDB_SHOAL), so a coral head or shoal reads as
//   a tinted patch rather than a tangle of rings.
// Packs carry the same layers from gisnav.sdb.style (tests/test_viewer_nav.py keeps them equal); the viewer rewrites
// older packs' layers with declutterInferred.
const D_FT = ['get', 'depth_ft'];
export const SDB_LEVEL_MINZOOM = [[6, 0], [12, 0], [3, 13], [9, 14]];   // [contour ft, from zoom]; others from:
export const SDB_ALL_ZOOM = 15;
export const SDB_HALO_FT = [3, 6];
export const SDB_MAIN_FT = [3, 6, 9, 12];
export const SDB_CONTOUR_FILTER = ['>=', ['zoom'], ['match', D_FT, ...SDB_LEVEL_MINZOOM.flat(), SDB_ALL_ZOOM]];
export const SDB_HALO_FILTER = ['all', SDB_CONTOUR_FILTER, ['in', D_FT, ['literal', SDB_HALO_FT]]];
export const SDB_LINE_OPACITY = ['case', ['in', D_FT, ['literal', SDB_MAIN_FT]], 0.85, 0.45];
export const SDB_LINE_WIDTH = ['interpolate', ['linear'], ['zoom'], 11, 0.5, 14, 1.0, 17, 1.6];
export const SDB_HALO_WIDTH = ['interpolate', ['linear'], ['zoom'], 11, 1.6, 14, 2.4, 17, 3.4];
export const SDB_HALO_OPACITY = 0.5;
export const SDB_LABEL_SPACING = 350;
export const SDB_SPOT_PADDING = ['step', ['zoom'], 28, 13, 18, 14, 10, SDB_ALL_ZOOM, 4];
export const SDB_SHOAL_FILTER = ['all', ['>=', ['coalesce', ['get', 'drval1_ft'], -1], 0],
  ['<', ['coalesce', ['get', 'drval1_ft'], -1], 3]];
export const SDB_SHOAL_OPACITY = ['interpolate', ['linear'], ['zoom'], 10, 0.22, 15, 0.15, 17, 0.1];
export const OVER_IMAGERY = 'gisnav:over-imagery';   // a fill drawn above the imagery, only while Imagery is on
const SDB_ID = /^sdb-(hd-)?(area|shoal|contour-halo|contour|contour-label|spot)$/;

// The style's layers with the satellite-depth layers (sdb-*, sdb-hd-*) set as above; others unchanged. A pack that
// already carries the shoal fills keeps them; one that does not gets one after each area layer (in its colours: the
// fill takes the contour ink of the same source).
export function declutterInferred(layers) {
  const ink = {};
  for (const l of layers) if (SDB_ID.test(l.id) && l.type === 'line' && /contour$/.test(l.id)) ink[l.source] = (l.paint || {})['line-color'];
  const have = new Set(layers.map((l) => l.id));
  const out = [];
  for (const l of layers) {
    const m = SDB_ID.exec(l.id);
    if (!m) { out.push(l); continue; }
    const kind = m[2], paint = { ...(l.paint || {}) }, layout = { ...(l.layout || {}) };
    const o = { ...l, paint, layout };
    if (kind === 'contour' || kind === 'contour-halo' || kind === 'contour-label') o.filter = kind === 'contour-halo' ? SDB_HALO_FILTER : SDB_CONTOUR_FILTER;
    if (kind === 'contour') Object.assign(paint, { 'line-opacity': SDB_LINE_OPACITY, 'line-width': SDB_LINE_WIDTH });
    if (kind === 'contour-halo') Object.assign(paint, { 'line-opacity': SDB_HALO_OPACITY, 'line-width': SDB_HALO_WIDTH });
    if (kind === 'contour-label') layout['symbol-spacing'] = SDB_LABEL_SPACING;
    if (kind === 'spot') layout['text-padding'] = (l.metadata || {})['gisnav:spot-padding'] || SDB_SPOT_PADDING;
    out.push(o);
    const shoal = `sdb-${m[1] || ''}shoal`;
    if (kind === 'area' && !have.has(shoal) && ink[l.source]) {
      const md = { ...(l.metadata || {}), [OVER_IMAGERY]: true };
      out.push({ id: shoal, type: 'fill', source: l.source, 'source-layer': l['source-layer'], metadata: md,
                 filter: SDB_SHOAL_FILTER, paint: { 'fill-color': ink[l.source], 'fill-opacity': SDB_SHOAL_OPACITY,
                 'fill-antialias': false }, layout: { ...(l.layout || {}) } });
    }
  }
  return out;
}

// The satellite estimate as drawn at a tapped point, for packs whose routing raster does not hold it (South Florida, 0052: on
// the map only). words: the style's gisnav:satellite-card {error, warning}; a pack without it (the Bahamas, older packs) gets
// nothing here, describe() reads its estimate from the raster. spotFt: the figure tapped, or null; area: the drawn depth
// band's properties (drval1_ft, drval2_ft) under the point, or null; band: bandOf() of the chart's depth area, or null.
export function estimate(words, spotFt, area, band) {
  if (!words || (spotFt == null && !area)) return null;
  const lo = area ? +area.drval1_ft : null, hi = area ? +area.drval2_ft : null;
  const depth = spotFt != null ? `about ${spotFt} ft` : lo < 0 ? 'none: land or drying' : hi >= 900 ? `${lo} ft or more` : `${lo} to ${hi} ft`;
  const held = band && band.d1 != null && band.d2 != null ? `, held inside the chart band ${band.d1}-${band.d2} ft` : '';
  return { title: 'Satellite estimate', depth, source: `inferred: satellite-derived (Sentinel-2; ${words.error})${held}. ${words.warning}. Routes do not use it`,
           confidence: 'medium', inferred: true };
}

// Pop-up HTML for describe()'s result (esc: the app's HTML escaper): "Depth here" and the depth on one line, the source
// and confidence on a smaller second line (owner, 2026-12-05: a compact pop-up).
export function html(info, esc) {
  if (!info) return '';
  const ink = info.inferred ? ` class="inferred" style="color:${INFERRED_COLOR};font-weight:600"` : '';
  return `<div class="depth" data-summary="depth"${info.inferred ? ' data-inferred="1"' : ''}>` +
    `<div class="line"><b>${esc(info.title || 'Depth here')}</b> <span${ink}>${esc(info.depth)}</span></div>` +
    `<div class="sub"><span${ink}>${esc(info.source)}</span> · ${esc(info.confidence)} confidence</div></div>`;
}
