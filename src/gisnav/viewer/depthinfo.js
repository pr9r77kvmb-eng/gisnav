// Depth at a tapped point, with how it is known (decision 0049). Reads the routing raster's fine cell (plane 0 depth,
// plane 1 source / survey code; waterrouting.js) and the chart's depth area under the tap (DEPARE drval1_ft /
// drval2_ft), and says it in words: depth, source, confidence (high / medium / low).
//   plane 1: 1-6 CATZOC of the charted value (A1, A2 high; B medium; C, D, U low); 7 satellite-derived depth inside a
//   wide chart band or where no chart covers (0049; since 0050 the estimate less 1 ft); 8 the owner's own depth
//   (high, local knowledge). Rasters merged before 0049 carry 4 or 5 on satellite depths and no chart band.
// Owner direction (2026-12-03): the readout names the source; an inferred value (a satellite-derived depth, codes 7,
// or 4 / 5 where no chart band lies under the tap) reads in orange (INFERRED_COLOR, the inferred-feature orange of the
// style), a published or owner-measured value in the usual ink. The Data quality colours are retired.

export const CONF_SDB = 7, CONF_OWNER = 8, CONF_SDB_LOOSE = 9, CONF_GEBCO = 10;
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

// v, code: the cell; band: bandOf(DEPARE properties at the point), or null.
// Returns null where the raster has nothing, else {depth, source, confidence, color}.
export function describe(v, code, band) {
  if (v == null || v === 255) return null;
  if (v === 0) return { depth: 'none: land, drying, or blocked by a hazard', source: 'chart', confidence: 'high',
                        inferred: false };
  const ft = v >= 251 ? null : vToFt(v);
  const d = ft == null ? 'more than 82 ft (25 m)' : `${ft} ft`;
  const bandTxt = band && band.d1 != null && band.d2 != null ? `chart band ${band.d1}-${band.d2} ft` : null;
  if (code === CONF_OWNER) {
    return { depth: d, source: `owner's observation${bandTxt ? `, held inside the ${bandTxt}` : ''}`,
             confidence: 'high', inferred: false };
  }
  if (code === CONF_SDB) {
    // 0050: the cell holds the satellite estimate less 1 ft (the router's margin); inside a chart band it may be
    // held at the band's limit, so only the routed value is shown there
    const dd = bandTxt || ft == null ? d : `about ${ft + 1} ft by the satellite estimate (the router counts ${ft} ft)`;
    return { depth: dd, source: `inferred: satellite-derived (Sentinel-2; typical error 0.3-0.5 m, 1 point in 10 off by 1.5 m or more), no charted sounding or contour within 250 m${bandTxt ? `, held inside the ${bandTxt}` : ', no chart here'}`,
             confidence: 'medium', inferred: true };
  }
  if (code === CONF_GEBCO) {
    return { depth: d, source: 'inferred: GEBCO 2026 global grid (open water between the banks, about 450 m cells); not surveyed for navigation',
             confidence: 'low', inferred: true };
  }
  if (code === CONF_SDB_LOOSE) {
    // 0051: the satellite estimate where the model's routing check could not vouch for the pixel; the router counts
    // it 2 ft shallower and flags every stretch over it
    const dd = bandTxt || ft == null ? d : `about ${ft + 2} ft by the satellite estimate (the router counts ${ft} ft)`;
    return { depth: dd, source: `inferred: satellite-derived (Sentinel-2) outside the model's checked range, so the router keeps 2 ft in hand and flags the route here${bandTxt ? `; held inside the ${bandTxt}` : ', no chart here'}`,
             confidence: 'low', inferred: true };
  }
  if (!band && (code === 4 || code === 5)) {
    return { depth: d, source: 'inferred: satellite-derived (no chart here; Sentinel-2; typical error 0.3-0.5 m, 1 point in 10 off by 1.5 m or more)',
             confidence: code === 4 ? 'medium' : 'low', inferred: true };
  }
  const zoc = ZOC[code] ? `survey zone ${ZOC[code]}` : 'survey quality not stated';
  if (isWide(band) && ft === band.d1) {
    return { depth: `${band.d1} to ${band.d2} ft (the router uses ${band.d1} ft)`,
             source: `chart depth band only, ${zoc}: the depth inside is not known`, confidence: 'low', inferred: false };
  }
  const conf = code === 1 || code === 2 ? 'high' : code === 3 ? 'medium' : 'low';
  return { depth: band && ft === band.d1 ? `${d} or more (${bandTxt})` : d, source: `chart, ${zoc}`, confidence: conf,
           inferred: false };
}

// Popup HTML rows for describe()'s result (esc: the app's HTML escaper).
export function html(info, esc) {
  if (!info) return '';
  const ink = info.inferred ? ` class="inferred" style="color:${INFERRED_COLOR};font-weight:600"` : '';
  return `<h3>Depth here</h3><table class="summary" data-summary="depth"${info.inferred ? ' data-inferred="1"' : ''}>` +
    `<tr><td>Depth</td><td${ink}>${esc(info.depth)}</td></tr>` +
    `<tr><td>Source</td><td${ink}>${esc(info.source)}</td></tr><tr><td>Confidence</td><td>${esc(info.confidence)}</td></tr></table>`;
}
