// The tap pop-up, compact (owner, 2026-12-05): one line per feature in words, ordered by what matters at the helm
// (hazards, aids to navigation, navigation rules and structures, depth figures, then land), identical lines merged
// with a count, the sources in one footer line, and every raw attribute kept behind a "Details" tap.
// S-57 code meanings: IHO S-57 Ed 3.1 attribute catalogue, as shipped with GDAL (s57expectedinput.csv); some are
// shortened (meaning kept). A code not in a table shows as "<attribute> <code>".


const S57 = {
  catobs: { 1: 'snag or stump', 2: 'wellhead', 3: 'diffuser', 4: 'crib', 5: 'fish haven', 6: 'foul area',
            7: 'foul ground', 8: 'ice boom', 9: 'ground tackle' },
  watlev: { 1: 'partly submerged at high water', 2: 'always dry', 3: 'always under water', 4: 'covers and uncovers',
            5: 'awash', 6: 'floods', 7: 'floating' },
  catwrk: { 1: 'not dangerous', 2: 'dangerous', 3: 'scattered remains', 4: 'mast showing', 5: 'hull showing' },
  colour: { 1: 'white', 2: 'black', 3: 'red', 4: 'green', 5: 'blue', 6: 'yellow', 7: 'grey', 8: 'brown', 9: 'amber',
            10: 'violet', 11: 'orange', 12: 'magenta', 13: 'pink' },
  catlam: { 1: 'port-hand', 2: 'starboard-hand', 3: 'preferred channel to starboard', 4: 'preferred channel to port' },
  catcam: { 1: 'north cardinal', 2: 'east cardinal', 3: 'south cardinal', 4: 'west cardinal' },
  catspm: { 1: 'firing danger area', 2: 'target', 5: 'barge', 6: 'cable', 7: 'spoil ground', 8: 'outfall',
            10: 'recording', 12: 'recreation zone', 13: 'private', 14: 'mooring', 16: 'leading', 17: 'measured distance',
            18: 'notice', 20: 'anchoring prohibited', 21: 'berthing prohibited', 24: 'reduced wake', 25: 'speed limit',
            26: 'stop', 27: 'general warning', 29: 'restricted vertical clearance', 32: 'strong current',
            34: 'overhead power cable', 37: 'ferry crossing', 39: 'pipeline', 40: 'anchorage', 43: 'diving',
            45: 'foul ground', 46: 'yachting', 50: 'entry prohibited', 51: 'work in progress', 52: 'unknown purpose' },
  boyshp: { 1: 'nun', 2: 'can', 3: 'spherical', 4: 'pillar', 5: 'spar', 6: 'barrel', 7: 'super-buoy', 8: 'ice buoy' },
  bcnshp: { 1: 'pole', 2: 'withy', 3: 'tower', 4: 'lattice', 5: 'pile', 6: 'cairn', 7: 'buoyant' },
  restrn: { 1: 'anchoring prohibited', 2: 'anchoring restricted', 3: 'fishing prohibited', 4: 'fishing restricted',
            5: 'trawling prohibited', 6: 'trawling restricted', 7: 'entry prohibited', 8: 'entry restricted',
            9: 'dredging prohibited', 10: 'dredging restricted', 11: 'diving prohibited', 12: 'diving restricted',
            13: 'no wake', 14: 'area to be avoided', 15: 'construction prohibited' },
  catrea: { 1: 'offshore safety zone', 4: 'nature reserve', 5: 'bird sanctuary', 6: 'game preserve',
            7: 'seal sanctuary', 8: 'degaussing range', 9: 'military area', 10: 'historic wreck area',
            12: 'navigational aid safety zone', 14: 'minefield', 18: 'swimming area', 19: 'waiting area',
            20: 'research area', 21: 'dredging area', 22: 'fish sanctuary', 23: 'ecological reserve', 24: 'no wake area',
            25: 'swinging area' },
  catcbl: { 1: 'power line', 3: 'transmission line', 4: 'telephone', 5: 'telegraph', 6: 'mooring cable or chain' },
  catpip: { 2: 'outfall pipe', 3: 'intake pipe', 4: 'sewer', 5: 'bubbler system', 6: 'supply pipe' },
  catbrg: { 1: 'fixed', 2: 'opening', 3: 'swing', 4: 'lifting', 5: 'bascule', 6: 'pontoon', 7: 'draw', 8: 'transporter',
            9: 'footbridge', 10: 'viaduct', 11: 'aqueduct', 12: 'suspension' },
  catach: { 1: 'unrestricted', 2: 'deep water', 3: 'tanker', 4: 'explosives', 5: 'quarantine', 6: 'seaplane',
            7: 'small craft', 8: 'small craft mooring area', 9: 'up to 24 hours' },
  catslc: { 1: 'breakwater', 2: 'groyne', 3: 'mole', 4: 'pier', 5: 'promenade pier', 6: 'wharf', 7: 'training wall',
            8: 'riprap', 9: 'revetment', 10: 'seawall', 11: 'landing steps', 12: 'ramp', 13: 'slipway', 14: 'fender',
            15: 'solid face wharf', 16: 'open face wharf' },
  catple: { 1: 'stake', 3: 'post', 4: 'tripod' },
  catmor: { 1: 'dolphin', 2: 'deviation dolphin', 3: 'bollard', 4: 'tie-up wall', 5: 'post or pile',
            6: 'chain, wire or cable', 7: 'mooring buoy' },
  trafic: { 1: 'inbound', 2: 'outbound', 3: 'one-way', 4: 'two-way' },
};

// Words for an S-57 coded value ("1" or a list "3,4"); null for an empty value.
export function decode(attr, v) {
  if (v == null || v === '') return null;
  const t = S57[attr] || {};
  return String(v).split(',').map((c) => c.trim()).filter(Boolean)
    .map((c) => t[c] || `${attr} ${c}`).join(attr === 'colour' ? '-' : ', ');
}

export const RANK = { hazard: 1, aid: 2, nav: 3, depth: 4, other: 5 };

// Features whose attributes say nothing new to a skipper: no line, raw attributes under the footer only.
// depare: the "Depth here" line says it (when there is no depth raster it gets a line); m_covr: the overscale hatch.
const QUIET = new Set(['m_covr', 'm_qual']);

const SRC = { 'noaa-enc': 'NOAA ENC', 'usgs-3dep': 'USGS 3DEP', osm: 'OpenStreetMap', 'osm-seamarks': 'OpenStreetMap',
  'geofabrik-osm': 'OpenStreetMap', 'osm-aids': 'OpenStreetMap', 'nga-pub110': 'NGA List of Lights',
  'mgcp-dorian': 'MGCP, UK MOD', 'gebco-2026': 'GEBCO', 'ho-26b': 'US chart 26b (1882)', 'thomas-gbb-sdb': 'Thomas et al.',
  'fwc-boating': 'FWC', 'usace-ncf': 'USACE', 'pad-us': 'PAD-US', padus: 'PAD-US', owner: "owner's",
  'usgs-padus': 'PAD-US', 'usfs-edw': 'Forest Service', 'usfs-fire-closures': 'Forest Service', 'nps-arcgis': 'Park Service', 'blm-recreation': 'BLM', 'bia-lar': 'Bureau of Indian Affairs',
  'wgfd-land': 'Wyoming Game and Fish', 'fwc-cwa': 'FWC', 'noaa-fknms': 'Florida Keys sanctuary (NOAA)', 'blm-wy-maps': 'BLM',
  'usgs-nhd': 'USGS NHD', 'recreation-gov-ridb': 'Recreation.gov' };

const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
const words = (s) => (s == null ? '' : String(s).replace(/_/g, ' '));
const has = (v) => v != null && v !== '';
const ftm = (ft, m) => (has(ft) ? `${+ft} ft${has(m) ? ` (${+(+m).toFixed(2)} m)` : ''}` : null);
const join = (...a) => a.filter(Boolean).join(', ');
// "Noun: name, what it is" (the noun first, so a list of named features still says what each one is)
const titled = (noun, p, rest) => {
  const r = join(has(p.objnam) ? p.objnam : has(p.name) ? p.name : null, ...rest);
  return r ? `${noun}: ${r}` : noun;
};
const NOUN = { transportation: 'Road', poi: 'Place', places: 'Place', trails: 'Trail', campsites: 'Campsite',
  boundaries: 'Boundary', protected: 'Protected area', protected_label: 'Protected area', cover: 'Vegetation',
  landcover: 'Land cover', hazards: 'Hazard', bridges: 'Bridge', structures: 'Structure', gauges: 'Gauge' };
const CHANNEL = { dredged: 'Dredged channel', track: 'Channel track', ncf: 'Channel (USACE)', fairway: 'Fairway' };

function hazard(noun, p, what) {
  const over = has(p.valsou_ft) ? `${+p.valsou_ft} ft over it` : null;
  return titled(noun, p, [what, decode('watlev', p.watlev), over]);
}

function mark(sl, p) {
  const noun = sl.startsWith('bcn') ? 'Beacon' : 'Buoy';
  const kind = { boyisd: 'isolated danger', bcnisd: 'isolated danger', boysaw: 'safe water' }[sl];
  const look = [decode('colour', p.colour), decode('boyshp', p.boyshp) || decode('bcnshp', p.bcnshp)]
    .filter(Boolean).join(' ');
  const t = has(p.objnam) ? p.objnam : `${noun}${has(p.label) ? ' ' + p.label : ''}`;
  const r = join(look || null, decode('catlam', p.catlam), decode('catcam', p.catcam),
                 p.catspm ? `${decode('catspm', p.catspm)} mark` : null, kind);
  return r ? `${t}: ${r}` : t;
}

// {rank, text} for one feature, or null for a QUIET one. sl: source layer; p: properties.
export function describe(sl, p, layerId = '') {
  p = p || {};
  if (QUIET.has(sl)) return null;
  const R = RANK;
  switch (sl) {
    case 'obstrn': return { rank: R.hazard, text: hazard('Obstruction', p, decode('catobs', p.catobs)) };
    case 'wrecks': return { rank: R.hazard, text: hazard('Wreck', p, decode('catwrk', p.catwrk)) };
    case 'uwtroc': return { rank: R.hazard, text: hazard('Rock', p, null) };
    case 'osm_hazards': return { rank: R.hazard, text: hazard(cap(words(p.kind)) || 'Hazard', p, decode('catwrk', p.catwrk)) };
    case 'map_rocks': return { rank: R.hazard, text: titled('Unverified rock', { name: p.name }, ['from a military map, not surveyed',
      has(p.year) ? `image or sheet of ${p.year}` : null]) };
    case 'coral_heads': return { rank: R.hazard, text: `${+p.big ? 'Big coral head' : 'Coral head'}, seen in a satellite picture, ${
      has(p.radius_m) ? `about ${Math.round(p.radius_m * 2 / 0.3048 / 10) * 10} ft wide, ` : ''}depth not known. Not every head is found` };
    case 'depth_warnings': return { rank: R.depth, text: `Depths here in doubt: ${p.why || 'another source contradicts them'}` };
    case 'deep_contours': return { rank: R.depth, text: `Depth contour ${ftm(p.depth_ft, p.depth_m) || ''}${+p.predicted ? ', predicted, not sounded' : ''}`.trim() };
    case 'unsare': return { rank: R.hazard, text: 'Unsurveyed area' };
    case 'pilpnt': return { rank: R.hazard, text: titled('Pile', p, [decode('catple', p.catple)]) };
    case 'cblohd': return { rank: R.hazard, text: titled('Overhead cable', p, [decode('catcbl', p.catcbl),
      has(p.clearance_ft) ? `clearance ${+p.clearance_ft} ft` : null]) };
    case 'ctnare': return { rank: R.hazard, text: titled('Caution area', p, [p.inform]) };
    case 'lights': return { rank: R.aid, text: `Light ${p.label || ''}`.trim() + (has(p.objnam) ? `: ${p.objnam}` : '') };
    case 'lights_list': {                                 // lights and marks the charts lack (0057)
      const noun = cap(p.aid) || 'Light', at = has(p.pos) && p.pos !== 'OpenStreetMap' ? `position ${p.pos.replace('OpenStreetMap, ', '')}` : null;
      const r = join(p.aid === 'light' ? p.name : null, p.structure, at);
      return { rank: R.aid, text: `${noun} ${p.label || ''}`.trim() + (r ? `: ${r}` : '') };
    }
    case 'lights_sectors': return { rank: R.aid, text: 'Light sector' };
    case 'bridge': return { rank: R.nav, text: titled('Bridge', p, [p.catbrg ? `${decode('catbrg', p.catbrg)}` : null,
      has(p.clearance_ft) ? `clearance ${+p.clearance_ft} ft` : null]) };
    case 'resare': return { rank: R.nav, text: titled('Restricted area', p, [decode('catrea', p.catrea),
      decode('restrn', p.restrn), p.inform]) };
    case 'achare': return { rank: R.nav, text: titled('Anchorage', p, [decode('catach', p.catach)]) };
    case 'fairwy': return { rank: R.nav, text: titled('Fairway', p, [decode('trafic', p.trafic)]) };
    case 'navlne': return { rank: R.nav, text: titled('Navigation line', p, [has(p.orient) ? `${+p.orient}° true` : null]) };
    case 'rectrc': return { rank: R.nav, text: titled('Recommended track', p, [has(p.orient) ? `${+p.orient}° true` : null]) };
    case 'dwrtcl': return { rank: R.nav, text: titled('Deep-water route', p, []) };
    case 'drgare': return { rank: R.nav, text: titled('Dredged area', p, [ftm(p.drval1_ft, p.drval1_m)]) };
    case 'cblsub': return { rank: R.nav, text: titled('Submarine cable', p, [decode('catcbl', p.catcbl)]) };
    case 'pipsol': return { rank: R.nav, text: titled('Pipeline', p, [decode('catpip', p.catpip)]) };
    case 'morfac': return { rank: R.nav, text: titled('Mooring', p, [decode('catmor', p.catmor)]) };
    case 'slcons': return { rank: R.nav, text: titled('Shoreline structure', p, [decode('catslc', p.catslc),
      decode('watlev', p.watlev)]) };
    case 'channels': return { rank: R.nav, text: titled(CHANNEL[p.kind] || 'Channel', p,
      [has(p.depth_ft) ? `${+p.depth_ft} ft` : null, p.caution]) };      // caution: "outer end bridged, inferred" (0051)
    case 'zones': return { rank: R.nav, text: `${cap(words(p.class)) || 'Boating'} zone: ${p.rule || words(p.subclass) || p.name || ''}`.replace(/: $/, '') };
    case 'soundg': return { rank: R.depth, text: `Sounding ${ftm(p.depth_ft, p.depth_m) || ''}`.trim() };
    case 'depcnt': return { rank: R.depth, text: `Depth contour ${ftm(p.depth_ft, p.depth_m) || ''}`.trim() };
    case 'depare': {
      const a = has(p.drval1_ft) && has(p.drval2_ft) ? `${+p.drval1_ft} to ${+p.drval2_ft} ft` : null;
      return { rank: R.depth, text: titled('Chart depth area', p, [a]) };
    }
    case 'contours': return { rank: R.other, text: `Contour ${ftm(p.ele_ft, p.ele_m) || ''}`.trim() };
    case 'lndare': return { rank: R.other, text: titled('Land (chart)', p, []) };
    case 'coalne': return { rank: R.other, text: 'Shoreline (chart)' };
    case 'land_units': return { rank: R.other, text: `Land: ${p.name || (p.class === 'private' ? 'not recorded as public' : 'who manages it')}` };
    case 'closures': return { rank: R.nav, text: `Closed area: ${p.name || ''}` };
    case 'seaare': return { rank: R.other, text: titled('Sea area', p, []) };
    default: break;
  }
  if (/^(boy|bcn)/.test(sl)) return { rank: R.aid, text: mark(sl, p) };
  // the rest (land, inland water, packs of other kinds): the layer in words, the kind, the name
  const noun = NOUN[sl] || cap(words(sl)) || cap(words(layerId)) || 'Feature';
  const kind = words(p.subclass || p.class);
  const rank = sl === 'hazards' ? R.hazard : sl === 'bridges' || sl === 'structures' || sl === 'access' ? R.nav : R.other;
  return { rank, text: has(p.name) ? `${noun}: ${p.name}${kind ? ` (${kind})` : ''}` : kind ? `${noun}: ${kind}` : noun };
}

// Source names for the footer: "NOAA ENC US5MIAEC 2026-07-20 · USGS 3DEP 2026-11-13" (cells and the newest date per
// source).
export function sources(propsList) {
  const by = new Map();
  for (const p of propsList) {
    const src = p && (has(p.src) ? p.src : p.source);       // channels name theirs "source"
    if (!has(src)) continue;
    const k = SRC[src] || src;
    const e = by.get(k) || { cells: new Set(), date: '' };
    if (has(p.cell)) e.cells.add(p.cell);
    if (has(p.src_date) && String(p.src_date) > e.date) e.date = String(p.src_date);
    by.set(k, e);
  }
  return [...by].map(([k, e]) => [k, [...e.cells].sort().join(', '), e.date].filter(Boolean).join(' ')).join(' · ');
}

// feats: [{sourceLayer, layerId, properties, extra?}] -> {items: [{rank, text, count, props: [...]}], quiet: [...]}
// in display order (rank, then first seen); identical lines merged.
export function compact(feats, opt = {}) {
  const items = new Map(), quiet = [];
  for (const f of feats) {
    const d = opt.depthShown && f.sourceLayer === 'depare' ? null : describe(f.sourceLayer, f.properties, f.layerId);
    if (!d) { quiet.push(f); continue; }
    const it = items.get(d.text) || { ...d, count: 0, props: [], order: items.size };
    it.count += 1;
    it.props.push(f.properties || {});
    items.set(d.text, it);
  }
  return { items: [...items.values()].sort((a, b) => a.rank - b.rank || a.order - b.order), quiet };
}

// A line key (linenames.js) in words: "us 89" -> US 89, "= cascade canyon trail" -> Cascade Canyon Trail.
const FAMILY = { st: 'state route', tr: 'trail', nav: 'Navajo Route' };
function lineText(k) {
  const [fam, ...rest] = k.split(' ');
  if (fam === '=') return rest.map(cap).join(' ');
  return [FAMILY[fam] || fam.toUpperCase(), rest[0].toUpperCase(), ...rest.slice(1)].join(' ');
}

// raw attributes behind "Details": without empty values, and without the land-use codes (landuse.js says them in words)
const BLANK = new Set(['', '<NA>', 'nan', 'NaN', 'None', 'NaT', 'null']);
const table = (p, esc) => '<table>' + Object.entries(p || {}).filter(([k, v]) => v != null && !BLANK.has(String(v)) && !/^u_/.test(k))
  .map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(v)}</td></tr>`).join('') + '</table>';

// Pop-up body: head (the depth line, HTML), feats as for compact(); extra: {text: [[label, value]]} summaries shown
// as one line under the item of that text (PAD-US ownership, owner item O3). whole: {text: [line key]}, a button per
// road, track or trail number and name of that item to draw all of it (decision 0062). cards: {text: HTML}, the land-use
// card of a road or trail (landuse.js) in place of its line: the first one open and on top, the others behind a tap. folded:
// {text: words of that tap}, for the cards that are not about a road (land and closures, landrules.js).
export function html(head, feats, esc, extra = {}, whole = {}, cards = {}, folded = {}) {
  const { items, quiet } = compact(feats, { depthShown: !!head });
  if (!head && !items.length) return '';
  const carded = Object.keys(cards), at = (it) => { const i = carded.indexOf(it.text); return i < 0 ? carded.length : i; };
  if (carded.length) items.sort((a, b) => at(a) - at(b));     // stable: the others keep their order
  const li = items.map((it) => {
    const n = it.count > 1 ? ` <span class="n">×${it.count}</span>` : '';
    const sum = extra[it.text] ? `<div class="sub" data-summary="padus">${esc([...new Set(extra[it.text].map((r) => r[1]))].join(' · '))}</div>` : '';
    const keys = whole[it.text] || [];
    const show = keys.length ? `<div class="whole"><span>Show all of</span>${keys.map((k) =>
      `<button type="button" data-line="${esc(k)}">${esc(lineText(k))}</button>`).join('')}</div>` : '';
    const i = it.text.indexOf(': ');
    const bare = cards[it.text] && folded[it.text];              // its raw attributes are only keys: no Details
    const line = i > 0 ? `<b>${esc(it.text.slice(0, i + 1))}</b> ${esc(it.text.slice(i + 2))}` : `<b>${esc(it.text)}</b>`;
    const body = cards[it.text] ? at(it) === 0 ? cards[it.text] :
      `<div class="line">${line}${n}</div><details class="use"><summary>${esc(folded[it.text] || 'Who may use it today')}</summary>${cards[it.text]}</details>` : `<div class="line">${line}${n}</div>`;
    return `<li data-rank="${it.rank}">${body}${sum}${show}` +
      (bare ? '' : `<details><summary>Details</summary>${it.props.map((p) => table(p, esc)).join('')}</details>`) + '</li>';
  }).join('');
  const src = sources(feats.map((f) => f.properties));
  const q = quiet.length ? `<details class="more"><summary>${quiet.length} more map feature${quiet.length > 1 ? 's' : ''}</summary>` +
    quiet.map((f) => `<div class="small">${esc(f.sourceLayer || f.layerId)}</div>${table(f.properties, esc)}`).join('') + '</details>' : '';
  return `<div class="inspect">${head || ''}${items.length ? `<ul class="feats">${li}</ul>` : ''}` +
    (src ? `<div class="srcs">${esc(src)}</div>` : '') + q + '</div>';
}
