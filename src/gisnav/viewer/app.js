// gisnav web viewer: the offline "paper map" (docs/decisions/0011). Packs are stored on the device (OPFS, see
// store.js) and read without any network. A pack can also be viewed straight from the LAN server that serves this
// page (desktop checks, screenshots); that mode needs the server.
import * as maplibregl from './vendor/maplibre-gl/maplibre-gl.mjs';
import * as store from './store.js';
import * as packio from './packio.js';
import * as tracks from './tracks.js';
import * as padus from './padus.js';
import * as landuse from './landuse.js';
import * as landrules from './landrules.js';
import * as search from './search.js';
import * as highlight from './highlight.js';
import { lineKeys } from './linenames.js';
import * as plan from './plan.js';
import * as tides from './tides.js';
import * as review from './review.js';
import * as depthinfo from './depthinfo.js';
import * as popup from './popup.js';
import * as compass from './compass.js';
import * as velocity from './velocity.js';
import * as edge from './edge.js';

const params = new URLSearchParams(location.search);
const HAD_CAMERA = /(^#|&)map=/.test(location.hash);   // read before MapLibre writes the hash
const $ = (id) => document.getElementById(id);
// Retired groups (gisnav.style.RETIRED_GROUPS): dropped from every pack's style at load. Bottom type (0043); Data
// quality (CATZOC) (0049 question D default: the orange inferred figures replace it).
const UNDRAWN_GROUPS = new Set(['Bottom type', 'Data quality (CATZOC)']);
const INFERRED = 'gisnav:inferred';   // layer metadata: an inference, drawn only while the switch is on (0049)
const INFERRED_NOTE_KEY = 'gisnav:inferred-note';   // an inferred layer's own line in the switch's callout
// Overlays that are not published map content, under the same switch (owner, 2026-12-07, Salish 0.1.8: "inferred
// features are not toggle able"): gisnav.style.SWITCHED_LAYERS marks them in new packs; packs built before get the same
// marks here (tests/test_salish_switches.py keeps the two equal).
const SWITCHED_LAYERS = {"slope": "Slope shading (27 deg and steeper): computed from the elevation model", "marine-overscale": "Purple hatching: the chart is drawn larger than its scale", "coast-nochart-hatch": "Grey hatching: water with no chart in this pack"};
function markSwitched(l) {
  if (!Object.prototype.hasOwnProperty.call(SWITCHED_LAYERS, l.id)) return l;
  return { ...l, metadata: { ...(l.metadata || {}), [INFERRED]: true, [INFERRED_NOTE_KEY]: SWITCHED_LAYERS[l.id] } };
}

const protocol = new pmtiles.Protocol();
maplibregl.addProtocol('pmtiles', protocol.tile);

const state = {
  packs: [],           // [{id, name, pack_version, total_bytes, where: 'device'|'server', record?}]
  packId: null, packWhere: null, manifest: null, packUrl: null,
  palette: 'day',      // night mode removed from the viewer (owner, 2026-12-01)
  layers: [],          // [{id, order, group, display, idx, inferred}] in the pack's style order
  groups: [],          // group names, in the pack's order (top of the stack first)
  groupOn: {},         // set by the one view only: no per-group toggles (owner, 2026-12-03, decision 0049)
  presets: [],         // style metadata gisnav:presets [{id, name, groups}]; only boating and hiking are read
  landuse: null,       // the style's gisnav:landuse table (sources, offices, texts, calendars), or null (0065)
  landuseOn: true,     // "Open and closed roads" switch: on by default, remembered per pack
  landrules: null,     // the style's gisnav:landrules table (whose land, rules, wildlife closures), or null (0066)
  deepFills: {},       // {layer id: [colour, colour with Imagery on]} of a pack with a picture edge (edge.js)
  landrulesOn: true,   // "Private land, closed areas" switch: on by default, remembered per pack
  imagery: false,      // "Imagery" switch (owner, 2026-12-04): off by default, remembered per pack
  review: false,       // the channel review (?review=channels) sets its own groups until the next pack load
  inferred: false,     // "Inferred features" (0049): off by default, remembered per pack
  legendInferred: [],  // labels of the inferred layers' gisnav:legend: the callout under the switches
  notesInferred: [],   // the inferred overlays' own callout lines (gisnav:inferred-note)
  depthInferred: false,   // the pack has an inferred layer without its own note (satellite depths)
  serverHere: false,   // this page is served by a gisnav pack server (GET ./packs works)
  searchIndex: null,   // search.makeIndex() of the open pack's search/names.json, loaded on first use
};

function pref(k, v) {
  try {
    if (v === undefined) return localStorage.getItem('gisnav:' + k);
    localStorage.setItem('gisnav:' + k, typeof v === 'string' ? v : JSON.stringify(v));
  } catch (e) { return null; }
}
// The Detail option was removed (owner, 2026-12-03): drop the stored pref so it can never come back.
try { localStorage.removeItem('gisnav:level'); } catch (e) { /* storage unavailable */ }
function status(msg, ms) {
  $('status').textContent = msg || '';
  if (msg && ms) setTimeout(() => { if ($('status').textContent === msg) $('status').textContent = ''; }, ms);
}
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function mb(n) {
  if (n == null) return '?';
  return n >= 1e9 ? (n / 1e9).toFixed(2) + ' GB' : (n / 1e6).toFixed(1) + ' MB';
}
async function getJSON(url) {
  const r = await fetch(url, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

// ----------------------------------------------------------------------------------------------- map

const map = new maplibregl.Map({
  container: 'map',
  style: { version: 8, sources: {}, layers: [{ id: 'blank', type: 'background', paint: { 'background-color': '#f2efe6' } }] },
  center: [-80.25, 25.55], zoom: 8,
  hash: 'map',
  attributionControl: false,
  maxPitch: 0,
  dragRotate: false,
});
map.touchZoomRotate.disableRotation();
// No + / - buttons (owner, 2026-12-01): zoom with pinch, double-tap or the mouse wheel.
map.addControl(new maplibregl.ScaleControl({ unit: 'nautical', maxWidth: 120 }), 'bottom-left');
map.addControl(new maplibregl.ScaleControl({ unit: 'imperial', maxWidth: 120 }), 'bottom-left');
// Credits (owner, 2026-12-27): folded behind the "i" button at the start; one tap opens them, the next closes them.
// MapLibre opens a compact control by itself when it first turns it compact, so the class is set here, before a pack loads.
// Sources whose terms want the credit in view (or say too little to tell) also stand in one short line at the bottom
// edge for five seconds after a pack is drawn, or when a layer brings one, then fade (owner, 2026-12-27: "Fade open
// street maps and uk part too"): docs/research/2026-12-27-credits-folded.md. The full line stays behind the button.
const SHOWN_CREDITS = [
  [/OpenStreetMap/, '© OpenStreetMap (ODbL)'],
  [/UK MOD Crown copyright 2015/, '© UK MOD Crown copyright 2015'],
];
map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');
const creditsEl = document.querySelector('.maplibregl-ctrl-attrib');
creditsEl.classList.add('maplibregl-compact');
function foldCredits() {
  creditsEl.classList.remove('maplibregl-compact-show');
  creditsEl.removeAttribute('open');
}
const CREDITS_MS = 5000;
const creditsSeen = new Set();                   // short credits this pack has shown already
let creditsTimer = 0;
function drawShownCredits() {
  const all = creditsEl.classList.contains('maplibregl-attrib-empty') ? ''
    : creditsEl.querySelector('.maplibregl-ctrl-attrib-inner').textContent;
  const now = SHOWN_CREDITS.filter(([re]) => re.test(all)).map(([, text]) => text);
  const line = now.join(' · ');
  if ($('credits').textContent !== line) $('credits').textContent = line;
  if (now.every((text) => creditsSeen.has(text))) return;
  now.forEach((text) => creditsSeen.add(text));
  clearTimeout(creditsTimer);
  document.body.classList.add('has-credits');
  barHeight();                                   // the bottom row of controls stands above the line
  map.once('idle', () => {                       // the five seconds count from the drawn map, not from the download
    clearTimeout(creditsTimer);
    creditsTimer = setTimeout(() => { document.body.classList.remove('has-credits'); barHeight(); }, CREDITS_MS);
  });
  map.triggerRepaint();
}
new MutationObserver(drawShownCredits).observe(creditsEl, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
window.gisnav = { map, state, store, packio, tracks, highlight, search, plan, tides, review, loadStyle: () => loadStyle(),
  loadPack: (where, id, fit) => loadPack(where, id, fit),
                  setImagery: (on) => setImagery(on) };

// Glyphs, sprites and other small pack files of an on-device pack: gisnavpack://<pack id>/<path>.
maplibregl.addProtocol('gisnavpack', async (p) => {
  const m = /^gisnavpack:\/\/([^/]+)\/(.+)$/.exec(p.url);
  if (!m) throw new Error('bad pack URL ' + p.url);
  const pack = deviceIndex.get(m[1]);
  const path = decodeURIComponent(m[2]);
  const entry = pack && pack.files.get(path);
  if (!entry) {
    // A glyph range the pack does not ship: an empty PBF is "no glyphs", not an error.
    if (path.startsWith('assets/glyphs/')) return { data: new ArrayBuffer(0) };
    throw new Error(`${m[1]}: ${path} is not in the pack`);
  }
  const buf = await (await store.blobFile(entry.sha256)).arrayBuffer();
  if (p.type === 'json') return { data: JSON.parse(new TextDecoder().decode(buf)) };
  return { data: buf };
});
const deviceIndex = new Map();   // pack id -> {files: Map(path -> manifest entry)}

// ----------------------------------------------------------------------------------------------- pack list

// The page's own server is asked for packs only where one can exist (not on GitHub Pages), with a short timeout:
// a weak or captive network must never hold up the stored packs.
const SERVER_PROBE_MS = 1500;
let serverPacks = [];
async function probeServer() {
  if (params.get('server') === '0' || /\.github\.io$/.test(location.hostname)) return [];
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), SERVER_PROBE_MS);
  try {
    const r = await fetch(new URL('packs', location.href).href, { cache: 'no-cache', signal: ctl.signal });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const idx = await r.json();
    state.serverHere = true;
    return idx.packs || [];
  } catch (e) {
    state.serverHere = false;
    return [];
  } finally {
    clearTimeout(timer);
  }
}

async function refreshPacks() {
  const list = [];
  let local = [];
  if (store.opfsSupported()) {
    try { local = await store.listPacks(); } catch (e) { status('Storage unavailable: ' + e.message); }
  }
  for (const r of local) {
    list.push({ id: r.id, name: r.name, pack_version: r.pack_version, total_bytes: r.total_bytes, where: 'device', record: r });
  }
  for (const p of serverPacks) {
    if (!list.some((x) => x.id === p.id && x.where === 'device')) list.push({ ...p, where: 'server' });
  }
  state.packs = list;
  const sel = $('pack');
  sel.innerHTML = '';
  for (const p of list) {
    const o = document.createElement('option');
    o.value = `${p.where}:${p.id}`;
    o.textContent = `${p.name} (v${p.pack_version}, ${mb(p.total_bytes)}${p.where === 'server' ? ', from server' : ''})`;
    sel.appendChild(o);
  }
  return list;
}

// iOS keeps a Home Screen app's storage apart from Safari's: packs stored in a Safari tab are invisible to the icon.
const IOS_TAB = navigator.standalone === false;
const TAB_NOTE = 'You are in a Safari tab. Add gisnav to the Home Screen first (Share > Add to Home Screen) and ' +
  'store packs from the Home Screen app: it has its own storage, separate from Safari.';

async function start() {
  const want = params.get('pack') || pref('pack');
  await refreshPacks();
  // A stored pack opens at once, with no network; the server list (desktop checks) is merged in afterwards.
  let pick = state.packs.find((p) => p.id === want) || state.packs[0];
  const probe = probeServer().then((list) => { serverPacks = list; return refreshPacks(); });
  if (!pick || (want && pick.id !== want && params.get('pack'))) {
    await probe;
    pick = state.packs.find((p) => p.id === want) || state.packs.find((p) => p.where === 'device') || state.packs[0];
  }
  if (!pick) {
    showPackMessage(null, 'No packs on this device yet. Download one under Get packs online in Storage, or import its files.' +
      (IOS_TAB ? ' ' + TAB_NOTE : ''), true);
    return;
  }
  await loadPack(pick.where, pick.id, !HAD_CAMERA);
  probe.then(() => { $('pack').value = `${state.packWhere}:${state.packId}`; });
}

// ----------------------------------------------------------------------------------------------- packs + style

function hidePackMessage() { $('packmsg').hidden = true; $('packmsg').innerHTML = ''; }

// The demo video (owner, 2026-12-04: a link on the first screen, where a friend who was sent the app link lands). It is
// a page of the public site, outside the shell cache: nothing of it is stored on the phone.
const DEMO_URL = 'https://pr9r77kvmb-eng.github.io/gisnav/demo/';

function showPackMessage(pack, text, demo = false) {
  const el = $('packmsg');
  const canRedownload = pack && pack.source && pack.source.kind === 'url';
  el.innerHTML = `<p>${esc(text)}</p><div class="row">
    ${canRedownload ? '<button type="button" data-act="redownload">Download again</button>' : ''}
    <button type="button" data-act="import">Import files</button>
    <button type="button" data-act="storage">Storage</button></div>
    ${demo ? `<a class="demo" href="${DEMO_URL}" target="_blank" rel="noopener">Watch the 2-minute demo</a>` : ''}`;
  el.hidden = false;
  el.querySelector('[data-act="import"]').addEventListener('click', () => { openStorage(); $('st-import').click(); });
  el.querySelector('[data-act="storage"]').addEventListener('click', openStorage);
  const rd = el.querySelector('[data-act="redownload"]');
  if (rd) rd.addEventListener('click', () => { openStorage(); downloadPack(pack.source.base); });
  document.body.dataset.packError = pack ? pack.id : 'none';
}

// A stored archive that cannot be read even after a fresh File handle: say which pack, offer fixes (once per load).
let readErrorShown = false;
function onArchiveReadError(packId, err) {
  if (readErrorShown || state.packId !== packId || state.packWhere !== 'device') return;
  readErrorShown = true;
  store.getPack(packId).then((rec) => showPackMessage(rec,
    `Pack "${(rec && rec.name) || packId}" cannot be read from storage (${err && (err.name || err.message)}). ` +
    'Verify it in Storage, download it again or import its files.'));
}

// What identifies one version of a pack: the stored manifest's sha256, or (from a pack server) its version, build time
// and the hashes of its routing files. The route planner keys its depth raster and graph on it (critique finding 1).
function packVersionKey(m, rec) {
  if (rec && rec.manifest_sha256) return rec.manifest_sha256;
  const routingFiles = (m.files || []).filter((f) => f.path.startsWith('routing/')).map((f) => f.sha256);
  return [m.pack_version, m.created, ...routingFiles].join('|');
}

// A newer pack selection supersedes an older one still loading (critique finding 17): each await checks loadSeq, so
// two loadPack runs never interleave their state.
let loadSeq = 0;
async function loadPack(where, id, fit) {
  const seq = ++loadSeq, stale = () => seq !== loadSeq;
  status('Loading ' + id + ' ...');
  hidePackMessage();
  foldCredits();
  readErrorShown = false;
  delete document.body.dataset.packError;
  state.packId = id;
  state.packWhere = where;
  state.searchIndex = null;
  highlight.clear();
  pref('pack', id);
  if (where === 'device') {
    const rec = await store.getPack(id);
    if (stale()) return;
    if (!rec) { plan.onPack(id, null); showPackMessage(null, `Pack "${id}" is not on this device.`); status(''); return; }
    const missing = await store.missingFiles(rec, true);
    if (stale()) return;
    if (missing.length) {
      plan.onPack(id, null);
      status('');
      showPackMessage(rec, `Pack "${rec.name}" is incomplete or unreadable: ${missing.length} file(s) missing ` +
        `(${missing.slice(0, 3).map((f) => f.path).join(', ')}${missing.length > 3 ? ', ...' : ''}).`);
      return;
    }
    state.manifest = rec.manifest;
    plan.onPack(id, packVersionKey(rec.manifest, rec));
    deviceIndex.set(id, { files: store.packFileIndex(rec) });
    // Register every archive with the pmtiles protocol, backed by its OPFS file.
    for (const f of rec.manifest.files.filter((x) => x.path.endsWith('.pmtiles'))) {
      const key = `opfs/${id}/${f.path}`;
      protocol.add(new pmtiles.PMTiles(new packio.BlobSource(key, f.sha256, (e) => onArchiveReadError(id, e))));
    }
    state.packUrl = null;
  } else {
    state.packUrl = new URL(`packs/${encodeURIComponent(id)}`, location.href).href;
    const m = await getJSON(`${state.packUrl}/manifest.json`);
    if (stale()) return;
    state.manifest = m;
    plan.onPack(id, packVersionKey(state.manifest, null));
  }
  state.groupOn = {};
  state.groups = [];
  state.imagery = pref('imagery:' + id) === 'true';
  state.review = false;
  state.inferred = pref('inferred:' + id) === 'true';
  state.landuseOn = pref('landuse:' + id) !== 'false';
  state.landrulesOn = pref('landrules:' + id) !== 'false';
  await loadStyle();
  if (stale()) return;
  creditsSeen.clear();                           // a pack change shows the short line again
  drawShownCredits();
  if (fit) {
    const [w, s, e, n] = state.manifest.region.bbox;
    const side = !$('panel').hidden && window.innerWidth > 600 ? $('panel').offsetWidth + 20 : 20;
    map.fitBounds([[w, s], [e, n]], { padding: { top: 20, bottom: 20, right: 20, left: side }, animate: false });
  }
}

async function styleText(entry) {
  if (state.packWhere === 'device') {
    const f = state.manifest.files.find((x) => x.path === entry.file);
    if (!f) throw new Error(`style ${entry.file} is not in the pack`);
    const txt = await (await store.blobFile(f.sha256)).text();
    // Archives: pmtiles://opfs/<id>/tiles/x.pmtiles; everything else: gisnavpack://<id>/<path>.
    return txt.replaceAll('pmtiles://{PACK}', `pmtiles://opfs/${state.packId}`)
      .replaceAll('{PACK}', `gisnavpack://${state.packId}`);
  }
  const r = await fetch(`${state.packUrl}/${entry.file}`, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`style ${entry.file}: HTTP ${r.status}`);
  return (await r.text()).replaceAll('{PACK}', state.packUrl);   // {fontstack} and {range} stay for MapLibre
}

async function loadStyle() {
  const m = state.manifest, packId = state.packId;
  const entry = m.styles.find((s) => s.palette === state.palette) || m.styles[0];
  const style = JSON.parse(await styleText(entry));
  const edgeUrl = await edge.load(packId, protocol);              // the soft outer edge of the pictures, or null
  if (state.packId !== packId || state.manifest !== m) return;    // a newer pack selection loads its own style
  if (state.packWhere === 'device') {
    // Every archive the style names must be in the pack: pmtiles would otherwise fall back to a network fetch.
    const prefix = `pmtiles://opfs/${state.packId}/`;
    const have = new Set(state.manifest.files.map((f) => f.path));
    const lost = Object.values(style.sources).map((s) => s.url || '')
      .filter((u) => u.startsWith(prefix) && !have.has(u.slice(prefix.length)));
    if (lost.length) {
      const rec = await store.getPack(state.packId);
      showPackMessage(rec, `Pack "${state.packId}" style names files the pack does not have: ${lost.join(', ')}.`);
      return;
    }
  }
  delete style.center; delete style.zoom; delete style.bearing; delete style.pitch;
  // Groups never drawn, whatever the pack's style says (owner, 2026-12-03: Bottom type is too busy). Packs built
  // before 0043 still carry its layers; the data stays in the pack for routing, only the layers are dropped.
  style.layers = style.layers.filter((l) => !UNDRAWN_GROUPS.has((l.metadata || {})['gisnav:group']));
  // satellite depth areas in orange, never the chart's blue, in packs built before that rule (critique finding 6)
  style.layers = style.layers.map(depthinfo.inferredAreaPaint);
  // fewer inferred lines and figures at mid zoom, in packs built before that rule (owner, 2026-12-07)
  style.layers = depthinfo.declutterInferred(style.layers);
  // slope shading and the chart hatches under the "Inferred features" switch, in packs built before that rule
  style.layers = style.layers.map(markSwitched);
  // the pictures fade into the map instead of ending in a black rim, in every pack that has them (edge.js, #1292)
  state.deepFills = edge.addTo(style, edgeUrl) ? edge.deepFills(style) : {};
  state.landuse = (style.metadata || {})['gisnav:landuse'] || null;   // before readLayers: it sets the groups
  state.landrules = (style.metadata || {})['gisnav:landrules'] || null;
  state.satelliteCard = (style.metadata || {})['gisnav:satellite-card'] || null;    // depthinfo.estimate
  readLayers(style);
  arrange(style);
  landuseDay(style);
  $('pack').value = `${state.packWhere}:${state.packId}`;
  map.setStyle(style, { diff: false });
  map.once('idle', () => { document.body.dataset.ready = '1'; status(''); });
  // Channel review (decision 0048): no button since 2026-12-04 (owner); ?review=channels still opens it.
  if (params.get('review') === 'channels' && !review.active() && !reviewAutoOpened) {
    reviewAutoOpened = true;
    map.once('idle', () => openReview().catch((e) => status('Channel review: ' + e.message, 6000)));
  }
}
let reviewAutoOpened = false;

function readLayers(style) {
  state.layers = style.layers.map((l, idx) => {
    const md = l.metadata || {};
    return { id: l.id, idx, order: Number(md['gisnav:order'] ?? 500), group: md['gisnav:group'] || 'other',
             display: md['gisnav:display'] || 'standard', off: (l.layout || {}).visibility === 'none',
             inferred: md[INFERRED] === true, overImagery: md[depthinfo.OVER_IMAGERY] === true, type: l.type };
  });
  // Groups in the pack's order, top of the stack first. The user no longer reorders them (owner, 2026-12-03).
  const top = {};
  for (const l of state.layers) top[l.group] = Math.max(top[l.group] ?? -1, l.order);
  state.groups = Object.keys(top).sort((a, b) => top[b] - top[a]);
  state.presets = ((style.metadata || {})['gisnav:presets'] || []).filter((p) => p && p.id && Array.isArray(p.groups));
  // The inferred layers' gisnav:legend is the one callout under the switches (it carries the pack's own distance rule,
  // 250 m since 0.1.19). Every other symbol is on the Symbols page, the same for all packs (owner, 2026-12-04).
  state.legendInferred = [];
  state.notesInferred = [];   // gisnav:inferred-note lines, in style order
  state.depthInferred = false;   // an inferred layer without its own note: the inferred-depth sentence leads
  for (const l of style.layers) {
    const md = l.metadata || {};
    if (md[INFERRED] !== true) continue;
    // an overlay with its own callout line (gisnav:inferred-note: slope shading, chart hatches) skips its colour legend
    const own = typeof md[INFERRED_NOTE_KEY] === 'string' ? md[INFERRED_NOTE_KEY].replace(/[.\s]+$/, '') : '';
    if (own) {
      if (!state.notesInferred.includes(own)) state.notesInferred.push(own);
      continue;
    }
    state.depthInferred = true;
    const leg = md['gisnav:legend'];
    const items = Array.isArray(leg) ? leg.filter((x) => x && x.label) : typeof leg === 'string' && leg ? [{ label: leg }] : [];
    for (const it of items) if (!state.legendInferred.includes(it.label)) state.legendInferred.push(it.label);
  }
  if (state.review) {
    for (const g of state.groups) if (!(g in state.groupOn)) state.groupOn[g] = false;
  } else setGroups();
  renderSwitches();
}

// One view (owner, 2026-12-04: "mesh perfectly the boating and hiking view so I have only 1 view"; no pack default,
// no view menu): the groups of the pack's Boating and Hiking presets together. Two switches: Imagery and "Include
// inferred features" (0049). With Imagery on, the photo draws above every layer that would cover it (fills, relief
// rasters, hillshade) and below every line, figure, mark and label; where it has no tiles (land beyond a lakes-only
// mosaic) the relief and fills under it still show.
const ONE_VIEW = ['boating', 'hiking'];
// The same union from src/gisnav/config/presets.yaml (tests/test_presets.py keeps it equal), so packs built with older
// preset lists draw the full view too.
const ONE_VIEW_GROUPS = new Set(["base", "inland", "Depths", "Satellite depths", "Lake depths", "Topobathy relief", "Chart land", "Regulated areas", "Routes", "Channels", "Cables and pipelines", "Bridges", "Hazards", "Lights", "Aids to navigation", "inland-hazards", "inland-bridges", "inland-structures", "inland-access", "inland-gauges", "inland-zones", "labels", "Chart labels", "Overscale", "land cover", "ownership", "Relief", "Slope angle", "Contours", "boundaries", "roads", "trails", "land use", "land rules", "points of interest", "campsites"]);
const IMAGERY = 'Imagery';
const COVERS = new Set(['fill', 'raster', 'hillshade', 'color-relief', 'fill-extrusion', 'background']);
// A pack whose only imagery is the lake mosaic (imagery-lakes, decision 0017: NAIP over lakes of 0.5 km2 and more)
// says so on the switch, so turning it on over salt water or land is not a silent no-op (owner, 2026-12-07, Salish
// 0.1.8: "Salish sea has no imagery viewable").
const lakesOnly = () => {
  const ids = state.layers.filter((l) => l.group === IMAGERY).map((l) => l.id);
  return ids.length > 0 && ids.every((id) => /^imagery-lakes(-\d+)?$/.test(id));
};
function renderSwitches() {
  $('imagery-row').hidden = !state.groups.includes(IMAGERY);
  $('imagery').checked = state.imagery;
  const label = $('imagery-row').lastChild;   // the text after the checkbox
  if (label && label.nodeType === Node.TEXT_NODE) label.textContent = lakesOnly() ? ' Imagery (lakes only)' : ' Imagery';
  $('landuse-row').hidden = !state.landuse;
  $('landuse').checked = state.landuseOn;
  $('landrules-row').hidden = !state.landrules;
  $('landrules').checked = state.landrulesOn;
  renderLanduseNote();
  $('inferred-row').hidden = !state.layers.some((l) => l.inferred);
  $('inferred').checked = state.inferred;
  renderNote();
}
// One callout for the inferred features (owner, 2026-12-04: the switch note and the legend line compacted into one),
// shown while the switch is on: the inferred-depth sentence when the pack has inferred depths, then one line per
// overlay with its own note (slope shading, chart hatches).
const INFERRED_NOTE = 'Orange figures and lines: inferred depth';
function renderNote() {
  const note = $('inferred-note');
  note.hidden = !state.inferred || $('inferred-row').hidden;
  const parts = [];
  if (state.depthInferred) {
    const first = (state.legendInferred.join('. ') || INFERRED_NOTE).replace(/[.\s]+$/, '');
    parts.push(`${first}. Figures in the chart's own colour are published.`);
  }
  for (const n of state.notesInferred || []) parts.push(`${n}.`);
  note.textContent = parts.join(' ');
}
function setGroups() {
  const ps = state.presets.filter((p) => ONE_VIEW.includes(p.id));
  // a pack without presets (test fixtures): every group
  const on = ps.length ? new Set([...ONE_VIEW_GROUPS, ...ps.flatMap((p) => p.groups)]) : new Set(state.groups);
  for (const g of state.groups) state.groupOn[g] = g === IMAGERY ? state.imagery : g === landuse.GROUP ? !!state.landuse && state.landuseOn
    : g === landrules.GROUP ? !!state.landrules && state.landrulesOn : on.has(g);
}
function refresh() {
  renderSwitches();
  applyToMap();
}
function setImagery(on) {
  state.imagery = !!on;
  pref('imagery:' + state.packId, String(state.imagery));
  if (state.review) state.groupOn[IMAGERY] = state.imagery;
  else setGroups();
  refresh();
}
// Open and closed roads (0065): the line layers hold every calendar; which one is open is worked out here from the day,
// again when the app comes back to the front, so a phone left on over midnight does not show yesterday.
let landuseDrawn = '';
function landuseDay(style = null) {
  if (!state.landuse && !state.landrules) return;
  const day = landuse.today(location.search), key = `${state.packId}|${landuse.iso(day)}`;
  if (!style && key === landuseDrawn) return;
  for (const l of (style || map.getStyle() || { layers: [] }).layers) {
    const mark = (l.metadata || {})[landuse.MARK], shut = (l.metadata || {})[landrules.MARK];
    if (!mark && !shut) continue;
    const f = mark ? landuse.filter(mark, state.landuse, day) : landrules.filter(shut, state.landrules, day);
    if (style) l.filter = f; else map.setFilter(l.id, f);
  }
  landuseDrawn = key;
  renderLanduseNote();
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) landuseDay(); });
setInterval(() => landuseDay(), 600_000);
function renderLanduseNote() {
  const note = $('landuse-note'), rules = $('landrules-note');
  const line = (cls, text) => `<span class="lu"><i class="${cls}"></i>${text}</span>`;
  rules.hidden = !state.landrules || !state.landrulesOn;
  if (!rules.hidden) {
    const n = landrules.today(state.landrules, landuse.today(location.search)), some = n.all.length + n.part.length;
    rules.innerHTML = line('private', 'not recorded as public land: treat as private') +
      (some ? line('shut', 'closed to everyone today') + line('partly', 'closed to some uses today') : 'No closed area with an outline today.') +
      ' On forest land only fire closures are drawn; for winter closures tap the land: dates and a phone number.';
  }
  note.hidden = !state.landuse || !state.landuseOn;
  if (note.hidden) return;
  note.innerHTML = `Today, ${landuse.dateText(landuse.iso(landuse.today(location.search)))}, for motor vehicles (zoom in to see it): ` +
    line('yes', 'open to cars') + line('small', 'open to ATVs or motorcycles') + line('no', 'closed') + line('unk', 'not known: ask');
}
function setLandrules(on) {
  state.landrulesOn = !!on;
  pref('landrules:' + state.packId, String(state.landrulesOn));
  setGroups();
  refresh();
}
function setLanduse(on) {
  state.landuseOn = !!on;
  pref('landuse:' + state.packId, String(state.landuseOn));
  setGroups();
  refresh();
}
function setInferred(on) {
  state.inferred = !!on;
  pref('inferred:' + state.packId, String(state.inferred));
  refresh();
}

function layerVisible(l) {
  // every layer draws at full detail (owner, 2026-12-03); inferred layers only while the switch is on (0049)
  // a fill marked gisnav:over-imagery (the satellite shoal tint) only over the imagery
  return state.groupOn[l.group] !== false && (!l.inferred || state.inferred) && (!l.overImagery || !!state.groupOn[IMAGERY]);
}

function sortedLayers() {
  // Band (gisnav:order) first, then the pack's order. With Imagery on: covering layers, then the photo, then the rest.
  const tier = (l) => !state.groupOn[IMAGERY] ? 0 : l.group === IMAGERY ? 1 : COVERS.has(l.type) && !l.overImagery ? 0 : 2;
  return [...state.layers].sort((a, b) => tier(a) - tier(b) || a.order - b.order || a.idx - b.idx);
}
let drawnOrder = '';
function restack() {
  // Put the map's pack layers in sortedLayers() order (only when it changed: the Imagery switch).
  const ids = sortedLayers().map((l) => l.id).filter((id) => map.getLayer(id));
  const key = ids.join('|');
  if (key === drawnOrder) return;
  for (const id of ids) map.moveLayer(id);
  drawnOrder = key;
}

// deep water in the colour the pictures fade to while Imagery is on, else the pack's own
const deepFill = (id) => state.deepFills[id][state.groupOn[IMAGERY] ? 1 : 0];

function arrange(style) {
  const byId = Object.fromEntries(style.layers.map((l) => [l.id, l]));
  style.layers = sortedLayers().map((l) => {
    const sl = byId[l.id];
    sl.layout = { ...(sl.layout || {}), visibility: layerVisible(l) ? 'visible' : 'none' };
    if (state.deepFills[l.id]) sl.paint = { ...sl.paint, 'fill-color': deepFill(l.id) };
    return sl;
  });
  drawnOrder = style.layers.map((l) => l.id).join('|');
}

function applyToMap() {
  if (!map.getStyle()) return;
  for (const l of state.layers) {
    if (map.getLayer(l.id)) map.setLayoutProperty(l.id, 'visibility', layerVisible(l) ? 'visible' : 'none');
  }
  for (const id of Object.keys(state.deepFills)) if (map.getLayer(id)) map.setPaintProperty(id, 'fill-color', deepFill(id));
  restack();
  highlight.raise();
  tracks.raise();
  plan.raise();
}

// Storage read failures are reported by BlobSource (onArchiveReadError). Other map errors are only logged.
map.on('error', (e) => {
  const msg = e && e.error ? (e.error.message || String(e.error)) : '';
  if (msg) console.warn('map:', msg);
});

// iOS can drop the WebGL context of a suspended app; MapLibre normally restores it. If it does not, say so.
map.getCanvas().addEventListener('webglcontextlost', () => {
  const t = setTimeout(() => {
    $('packmsg').innerHTML = '<p>The map display was reset by the system.</p><div class="row">' +
      '<button type="button" onclick="location.reload()">Reload the map</button></div>';
    $('packmsg').hidden = false;
  }, 3000);
  map.getCanvas().addEventListener('webglcontextrestored', () => clearTimeout(t), { once: true });
});

// ----------------------------------------------------------------------------------------------- tap-to-inspect

// Tap card (owner, 2026-12-05): a compact card (popup.js) at the bottom, a pin on the tapped point. While it is open,
// a tap anywhere outside it only closes it; the next tap opens the card of what is under it. A drag or pinch is not a
// tap: it moves the map and leaves the card open (the pin moves with its point), so the skipper can look around the
// tapped spot without losing the card. The 48 px cross and Escape close it too.
let inspectAt = null, inspectGen = 0, inspectPin = null;
function closeInspect() {
  if (!inspectAt) return false;
  inspectAt = null;
  $('inspect').hidden = true;
  $('inspect-body').innerHTML = '';
  if (inspectPin) { inspectPin.remove(); inspectPin = null; }
  return true;
}
// Height of the bottom row of map controls (scale bars, compass rose, attribution) from the window's bottom edge: the
// tap card sits above it on a phone (style.css --bar-h; review #147 Q2). Rects, so the enlarged rose counts too.
function barHeight() {
  const tops = [...document.querySelectorAll('.maplibregl-ctrl-bottom-left > *, .maplibregl-ctrl-bottom-right > *, #compass')]
    .map((el) => el.getBoundingClientRect()).filter((b) => b.height > 0).map((b) => b.top);
  const h = tops.length ? Math.max(0, Math.ceil(window.innerHeight - Math.min(...tops)) + 4) : 0;
  document.documentElement.style.setProperty('--bar-h', `${h}px`);
}
function openInspect(lngLat, body) {
  inspectAt = lngLat;
  barHeight();
  $('inspect-body').innerHTML = body;
  $('inspect').hidden = false;
  $('inspect-body').firstElementChild.scrollTop = 0;
  const pin = document.createElement('div');
  pin.className = 'inspect-pin';
  inspectPin = new maplibregl.Marker({ element: pin }).setLngLat(lngLat).addTo(map);
  // keep the tapped point in view above the card (the opening tap may move the map; the closing tap never does)
  const card = $('inspect').getBoundingClientRect(), box = map.getContainer().getBoundingClientRect();
  const pt = map.project(lngLat), y = box.top + pt.y, x = box.left + pt.x;
  const covered = y > card.top - 24 && x > card.left - 12 && x < card.right + 12;
  if (covered) map.panBy([0, y - Math.max(box.top + 60, card.top / 2)], { duration: 250 });
}
$('inspect-close').addEventListener('click', closeInspect);
document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') closeInspect(); });
// a press on the page outside the card and outside the map canvas (a button, the compass) closes it too; the map
// canvas is left to the click handler below, so a drag or pinch there does not close it
document.addEventListener('pointerdown', (ev) => {
  if (!inspectAt || $('inspect').contains(ev.target) || ev.target === map.getCanvas()) return;
  closeInspect();
}, true);

// The cards of the land and of today's closures under the tap (landrules.js, 0066), and their items for the pop-up's list.
// Land: the one area under the point itself; beside a drawing gap the nearest in the tap box.
function landCards(feats, p, day, list, folded) {
  const out = { first: [], last: [] }, t = state.landrules;
  if (!t) return out;
  const add = (to, f, c, words) => {
    if (!c) return;
    const properties = { ...f.properties, name: c.title }, d = popup.describe(f.sourceLayer, properties, f.layer.id);
    if (!d || list.some((it) => it.card === d.text)) return;
    list.push({ sourceLayer: f.sourceLayer, layerId: f.layer.id, properties, card: d.text });
    folded[d.text] = words;
    to.push({ text: d.text, html: landuse.html(c, t, day, esc) });
  };
  const here = map.queryRenderedFeatures(p);
  for (const f of here) if (f.sourceLayer === 'closures') add(out.first, f, landrules.closureCard(f.properties, t, day), 'Closed area: who and until when');
  const units = feats.filter((f) => f.sourceLayer === 'land_units');
  const f = here.find((x) => x.sourceLayer === 'land_units') || units[0];
  if (f) add(out.last, f, landrules.unitCard(f.properties, t, day, units.some((x) => x.properties.class !== f.properties.class)), 'Whose land, may I enter and camp');
  return out;
}

// The satellite estimate drawn under the tap, only while the "Include inferred features" switch shows it (0052): the figure
// nearest to the finger, else the depth band of the point. Under the photo the band is not drawn, so it is read from the tiles.
function satelliteAt(e, band) {
  if (!state.satelliteCard || !state.inferred || !map.getSource('depth-sdb')) return null;
  const p = e.point, r = 8;
  const far = (f) => { const q = map.project(f.geometry.coordinates); return Math.hypot(q.x - p.x, q.y - p.y); };
  const spot = map.queryRenderedFeatures([[p.x - r, p.y - r], [p.x + r, p.y + r]])
    .filter((f) => f.sourceLayer === 'sdb_spot').sort((a, b) => far(a) - far(b))[0];
  const bands = map.getLayer('sdb-area');
  const area = !bands || map.getZoom() < (bands.minzoom || 0) ? null
    : depthinfo.depareAt(map.querySourceFeatures('depth-sdb', { sourceLayer: 'sdb_area' }), e.lngLat.lng, e.lngLat.lat);
  return depthinfo.estimate(state.satelliteCard, spot ? spot.properties.depth_ft : null, area, band);
}

map.on('click', (e) => {
  if (closeInspect()) return;                        // the closing tap does nothing else (no point, no pick)
  if (review.active()) { review.tap(e); return; }   // channel review: taps pick, draw or move (review.js)
  if (plan.active()) {   // route planning: a tap adds a point instead of inspecting features
    plan.add(e.lngLat.lng, e.lngLat.lat).catch((err) => status('Route: ' + err.message, 6000));
    return;
  }
  const p = e.point, r = 8;
  const feats = map.queryRenderedFeatures([[p.x - r, p.y - r], [p.x + r, p.y + r]]);
  const seen = new Set();
  const list = [], extra = {}, whole = {}, near = [], folded = {};
  landuseDay();
  const day = landuse.today(location.search);
  const shutHere = map.queryRenderedFeatures(p).filter((f) => f.sourceLayer === 'closures').map((f) => f.properties);
  for (const f of feats) {
    if (!f.layer || f.layer.type === 'background') continue;
    const key = `${f.source}|${f.sourceLayer}|${f.id}|${JSON.stringify(f.properties)}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const it = { sourceLayer: f.sourceLayer || f.source, layerId: f.layer.id, properties: f.properties };
    if (it.sourceLayer === 'land_units' || it.sourceLayer === 'closures') continue;      // landCards()
    if (state.satelliteCard && /^sdb_/.test(it.sourceLayer)) continue;                   // satelliteAt() says it in words
    const sum = padus.summary(f.sourceLayer, f.properties, !!state.landrules && state.landrulesOn);    // ownership in words (owner item O3)
    if (sum && sum.length) {
      const d = popup.describe(it.sourceLayer, it.properties, it.layerId);
      if (d) extra[d.text] = sum;
    }
    if (it.sourceLayer === 'transportation' || it.sourceLayer === 'trails') {     // "Show all of it" (0062)
      const d = popup.describe(it.sourceLayer, it.properties, it.layerId);
      if (d) whole[d.text] = lineKeys(it.sourceLayer, it.properties);
      const c = d && landrules.inside(landuse.card(it.sourceLayer, it.properties, state.landuse, day), it.sourceLayer, shutHere, state.landrules || {}, day);    // who may use it today (0065), closed areas (0066)
      if (c) near.push({ text: d.text, html: landuse.html(c, state.landuse, day, esc), at: landuse.distance(f.geometry, (q) => map.project(q), p) });
    }
    list.push(it);
    if (list.length >= 60) break;
  }
  const cards = {};
  const shut = landCards(feats, p, day, list, folded);       // a closed area leads, the land itself comes last
  for (const c of shut.first) cards[c.text] = c.html;
  // the line nearest to the tap first
  for (const c of near.sort((a, b) => a.at - b.at)) if (!cards[c.text]) cards[c.text] = c.html;
  for (const c of shut.last) cards[c.text] = c.html;
  // depth here, with its source and confidence (decision 0049), from the pack's routing raster. The chart's depth
  // area is the one under the tapped point itself, not the first in the tap box: near a band edge that picked the
  // neighbouring band and dropped the "or more (chart band ...)" words (owner screenshot 2026-12-05: "0 ft")
  let dp = (map.queryRenderedFeatures(p).find((f) => f.sourceLayer === 'depare') || {}).properties;
  if (!dp && map.getSource('marine')) {
    dp = depthinfo.depareAt(map.querySourceFeatures('marine', { sourceLayer: 'depare' }), e.lngLat.lng, e.lngLat.lat);
  }
  // the chart's finest depth band is in the tiles from BAND_ZOOM: zoomed out, a coarser band would give other words
  // for the same cell (critique finding 14), so none is used and the readout says to zoom in
  const bandUnread = !!map.getSource('marine') && map.getZoom() < depthinfo.BAND_ZOOM;
  const band = bandUnread ? null : depthinfo.bandOf(dp);
  const guess = depthinfo.html(satelliteAt(e, band), esc);
  const gen = ++inspectGen;
  const show = (chart) => {
    if (gen !== inspectGen || inspectAt) return;   // a later tap came first, or a card is already open
    const head = chart + guess;                    // the published depth first
    const body = popup.html(head, list, esc, extra, whole, cards, folded);
    if (body) openInspect(e.lngLat, body);
  };
  if (!plan.hasWater()) { show(''); return; }
  plan.depthAt(e.lngLat.lng, e.lngLat.lat)
    .then((c) => show(c ? depthinfo.html(depthinfo.describe(c.v, c.code, band, { bandUnread, chartHere: !!depthinfo.bandOf(dp) }), esc) : ''))
    .catch(() => show(''));
});
$('inspect-body').addEventListener('click', async (ev) => {
  const b = ev.target.closest('button[data-line]'), at = inspectAt;
  if (!b || !at) return;
  b.disabled = true;
  const idx = await searchIndex().catch(() => null);
  const e = idx && search.lineAt(idx, b.dataset.line, at.lng, at.lat);
  if (inspectAt !== at) return;                        // the card was closed meanwhile
  closeInspect();
  if (e) showLine(e, idx);
  else status(idx && idx.linesLate ? 'The road list of this pack is not on this device yet: open Find once with a connection.'
    : 'This one is not in the pack\'s list.', 6000);
});
map.on('mousemove', (e) => {
  const p = e.point;
  const n = map.queryRenderedFeatures([[p.x - 4, p.y - 4], [p.x + 4, p.y + 4]]).filter((f) => f.layer.type !== 'background').length;
  map.getCanvas().style.cursor = n ? 'pointer' : '';
});

// ----------------------------------------------------------------------------------------------- position (phone GPS)

const own = (() => {
  const el = document.createElement('div');
  el.className = 'own';
  el.innerHTML = '<div class="arrow"></div><div class="dot"></div>';
  const acc = document.createElement('div');
  acc.className = 'acc';
  return {
    el, acc,
    marker: new maplibregl.Marker({ element: el, rotationAlignment: 'map' }),
    accMarker: new maplibregl.Marker({ element: acc }),
    shown: false, fix: null,
  };
})();
const pos = { on: false, watch: null, listeners: new Set() };
window.gisnav.pos = pos;
// Fix age (critique 2026-12-05 finding 2): a fix older than FIX_STALE_MS, or any fix after a GPS error or a return to
// the foreground (iOS stops web-app positions while the phone is locked), draws the dot hollow grey and shows
// "Last fix m:ss ago" on the map, until the next fix arrives.
// The age counts from the fix's own time (p.timestamp), not from its arrival (review #147 finding 2): on resume a phone
// can hand over its last known position, which must not draw live. Clock skew: p.timestamp and Date.now() come from
// the same device clock in a browser, but a GPS-time stamp can run ahead; a stamp more than FIX_SKEW_MS in the future is
// not trusted and the arrival time is used, a stamp up to that far ahead counts as now. An old stamp is always trusted:
// an error in that direction only draws the dot stale, the safe side.
const FIX_STALE_MS = 10000, FIX_SKEW_MS = 5000;
function fixTime(stamp, now) {
  if (!Number.isFinite(stamp) || stamp > now + FIX_SKEW_MS) return now;
  return Math.min(stamp, now);
}
const fixAge = document.createElement('div');
fixAge.id = 'fixage';
fixAge.hidden = true;
fixAge.setAttribute('aria-live', 'polite');
document.body.appendChild(fixAge);
own.rx = 0; own.lost = false;            // rx: when the shown fix was taken (ms, fixTime); lost: error or foreground since then
const fixAgeText = (ms) => {
  const t = Math.max(0, Math.floor(ms / 1000));
  return `Last fix ${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')} ago`;
};
function posText(f, stale) {
  const bits = [`${f.lat.toFixed(5)}, ${f.lon.toFixed(5)}`];
  if (f.acc) bits.push(`±${Math.round(f.acc)} m`);
  if (stale) return bits.join(' · ');             // an old fix's speed and course are not live (review #147 finding 2)
  if (f.sog != null && Number.isFinite(f.sog)) bits.push(velocity.speedText(f.sog, plan.hasWater()));
  if (Number.isFinite(f.cog)) bits.push(`COG ${String(Math.round(f.cog) % 360).padStart(3, '0')}°T`);   // finding 19
  return bits.join(' · ');
}
function drawFixAge(now = Date.now()) {
  const f = own.fix;
  const stale = !!f && (own.lost || now - own.rx > FIX_STALE_MS);
  own.el.classList.toggle('stale', stale);
  own.acc.classList.toggle('stale', stale);
  fixAge.hidden = !stale;
  const age = stale ? (own.lost ? 'GPS lost · ' : '') + fixAgeText(now - own.rx) : '';
  fixAge.textContent = age;
  $('posinfo').textContent = f ? posText(f, stale) + (stale ? ' · ' + age : '') : '';
  return stale;
}
setInterval(() => { if (own.fix) drawFixAge(); }, 1000);
window.gisnav.drawFixAge = drawFixAge;
window.gisnav.fixTime = fixTime;
// speed and course over ground (velocity.js); drawn by drawVelocity as plain text at the top right, on the Menu
// button's row; the GPS button turns it on and off (owner, 2026-12-04: no separate switch)
const vel = { t: velocity.tracker(), el: document.createElement('div') };
vel.el.id = 'velocity';
vel.el.hidden = true;
vel.el.setAttribute('aria-live', 'off');
document.body.appendChild(vel.el);

function metresPerPixel(lat) {
  return 40075016.686 * Math.cos(lat * Math.PI / 180) / (512 * 2 ** map.getZoom());
}
function drawAcc() {
  const f = own.fix;
  if (!f || !f.acc) { own.acc.style.display = 'none'; return; }
  const d = Math.max(0, 2 * f.acc / metresPerPixel(f.lat));
  own.acc.style.display = d > 22 ? 'block' : 'none';
  own.acc.style.width = own.acc.style.height = `${d}px`;
}
map.on('zoom', drawAcc);

function showFix(f) {
  own.fix = f;
  if (!f) {
    own.marker.remove(); own.accMarker.remove(); own.shown = false;
    own.lost = false; drawFixAge();
    return;
  }
  const now = Date.now();
  own.rx = fixTime(f.t, now);
  if (now - own.rx <= FIX_STALE_MS) own.lost = false;   // an already old fix does not clear 'GPS lost'
  own.el.classList.toggle('has-heading', Number.isFinite(f.cog));
  own.el.querySelector('.arrow').style.transform = `rotate(${f.cog || 0}deg)`;
  own.marker.setLngLat([f.lon, f.lat]);
  own.accMarker.setLngLat([f.lon, f.lat]);
  if (!own.shown) { own.accMarker.addTo(map); own.marker.addTo(map); own.shown = true; }
  drawAcc();
  drawFixAge();
}

export function startGps() {
  if (pos.watch != null) return;
  if (!('geolocation' in navigator)) { status('No geolocation in this browser.', 5000); return; }
  if (!window.isSecureContext) { status('GPS needs HTTPS.', 8000); return; }
  pos.on = true;
  $('gps').setAttribute('aria-pressed', 'true');
  pref('gps', 'on');
  pos.watch = navigator.geolocation.watchPosition((p) => {
    const c = p.coords;
    const f = { lat: c.latitude, lon: c.longitude, acc: c.accuracy, t: Number(p.timestamp) || Date.now(),
      sog: c.speed != null && !Number.isNaN(c.speed) ? c.speed * 1.943844 : null,
      spd: c.speed != null && !Number.isNaN(c.speed) ? c.speed : null, cog: c.heading ?? null };
    showFix(f);
    for (const fn of pos.listeners) fn(f);
  }, (err) => {
    status('GPS: ' + err.message, 6000);
    own.lost = true; drawFixAge();                     // the dot goes grey at once (finding 2)
  }, { enableHighAccuracy: true, maximumAge: 2000, timeout: 30000 });
}
export function stopGps() {
  if (tracks.tracking()) tracks.setTracking(false);   // no fixes, no logging
  if (pos.watch != null) navigator.geolocation.clearWatch(pos.watch);
  pos.watch = null; pos.on = false;
  vel.t.reset(); drawVelocity();
  $('gps').setAttribute('aria-pressed', 'false');
  pref('gps', 'off');
  showFix(null);
}
window.gisnav.startGps = startGps;
// iOS can end a web app's position watch while it is in the background without telling it: start a fresh watch
// when the app comes back to the front.
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState !== 'visible' || !pos.on || pos.watch == null) return;
  own.lost = true; drawFixAge();                       // the old dot is not live until a new fix arrives
  navigator.geolocation.clearWatch(pos.watch);
  pos.watch = null;
  startGps();
});

// ----------------------------------------------------------------------------------------------- search (O2)

// Text of a pack file, from the device store or the pack server; null when the pack does not have it.
async function packText(path) {
  if (state.packWhere === 'device') {
    const f = state.manifest.files.find((x) => x.path === path);
    if (!f) return null;
    return (await store.blobFile(f.sha256)).text();
  }
  const r = await fetch(`${state.packUrl}/${path}`, { cache: 'no-cache' });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.text();
}

// A pack's PMTiles archive for direct tile reads (water routing, 0027): from the device store or the pack server
// (HTTP range requests); null when the pack does not list it.
function packArchive(path) {
  const f = state.manifest && state.manifest.files.find((x) => x.path === path);
  if (!f) return null;
  if (state.packWhere === 'device') return new pmtiles.PMTiles(new packio.BlobSource(`opfs/${state.packId}/${path}`, f.sha256));
  // Range reads of the pack server skip the browser's HTTP cache (cache: 'no-store'). Chromium revalidates a range it
  // has cached (If-None-Match, 304) and can then hand back the 206 with an empty body; the tile's gzip then fails as
  // "Failed to fetch" (slider re-route in Chromium, pg-run #291 diagnosis 2026-12-06). pmtiles itself does this for
  // Chrome on Windows only (FetchSource.chromeWindowsNoCache, vendored 4.5.0; tests/test_viewer_reroute_fetch.py
  // guards the field name). WebKit sends no revalidation here, so it is unchanged.
  const src = new pmtiles.FetchSource(`${state.packUrl}/${path}`);
  src.chromeWindowsNoCache = true;
  return new pmtiles.PMTiles(src);
}

// The pack's tide table (0027 item 4, routing/tides.json), parsed once per pack version; null when it has none.
function packTides() {
  const m = state.manifest;
  if (!m || !m.routing || !m.routing.tides) return Promise.resolve(null);
  return tides.load(packText, `${state.packWhere}:${state.packId}@${m.pack_version}`, m.routing.tides.file);
}

// The roads, tracks and trails of a pack built before its own index listed them (decision 0062): a small file of the
// viewer's site named after the pack's land archive, kept in this device's storage from the first time it is seen, so
// Find and the highlight work offline. null: the pack has no land layer, or its list is not here and cannot be fetched.
const LINES_KEY = 'lines:';
function landArchive(m) { return m && (m.files || []).find((f) => f.path === 'tiles/land.pmtiles'); }
const linesBusy = new Map();                          // one fetch per file at a time
async function linesText(m, id, keep) {
  const f = landArchive(m);
  if (!f) return null;
  const name = `${id}-${f.sha256.slice(0, 12)}`, k = LINES_KEY + name;
  if (keep) {
    const t = await store.kvGet(k, null).catch(() => null);
    if (t) return t;
  }
  if (!linesBusy.has(k)) {
    linesBusy.set(k, (async () => {
      const r = await fetch(new URL(`lines/${name}.json`, import.meta.url).href, { cache: 'no-cache' });
      if (!r.ok) return null;
      const t = await r.text();
      if (keep) {
        for (const old of await store.getAll('kv')) if (old.k.startsWith(`${LINES_KEY}${id}-`)) await store.del('kv', old.k);
        await store.kvSet(k, t);
      }
      return t;
    })().catch(() => null).finally(() => linesBusy.delete(k)));
  }
  return linesBusy.get(k);
}
// On launch, after a download and when the connection comes back: every stored pack gets its list, so it is there
// before the phone goes offline.
async function keepLines() {
  if (!store.opfsSupported() || navigator.onLine === false) return;
  for (const p of await store.listPacks()) if (landArchive(p.manifest)) await linesText(p.manifest, p.id, true);
}

async function searchIndex() {
  if (state.searchIndex) return state.searchIndex;
  const m = state.manifest, id = state.packId, device = state.packWhere === 'device';
  const text = await packText('search/names.json');
  const names = text ? JSON.parse(text) : null;
  const lines = names && names.tiles ? null : await linesText(m, id, device);
  if (!names && !lines) return null;
  const idx = search.makeIndex(names, lines ? JSON.parse(lines) : null);
  idx.linesLate = !idx.lines && !!landArchive(m);     // the roads are missing: looked for again at the next search
  if (state.manifest === m && !idx.linesLate) state.searchIndex = idx;
  return idx;
}

window.gisnav.searchIndex = searchIndex;
window.gisnav.showResult = (e, idx) => showResult(e, idx);
let searchMarker = null;
let searchTimer = null;
async function runSearch() {
  const ul = $('sr-list');
  const q = $('sr-q').value;
  let idx;
  try { idx = await searchIndex(); } catch (e) { $('sr-note').textContent = 'Search index unreadable: ' + e.message; return; }
  if (!idx) {
    $('sr-note').textContent = 'This pack has no search index. Download a newer version of the pack.';
    ul.innerHTML = '';
    return;
  }
  $('sr-note').textContent = `${idx.entries.length.toLocaleString()} names in this pack. Names only: no street addresses.` +
    (idx.linesLate ? ' Its roads are not on this device yet: open Find once with a connection.' : '');
  const center = map.getCenter();
  const hits = search.query(idx, q, center);
  const count = {};
  for (const h of hits) count[h.e.name] = (count[h.e.name] || 0) + 1;
  ul.innerHTML = '';
  if (q.trim() && !hits.length) ul.innerHTML = '<li class="small">No match in this pack.</li>';
  for (const h of hits) {
    const li = document.createElement('li');
    li.innerHTML = `<button type="button"><b>${esc(h.e.name)}</b><span class="small">${esc(search.describe(h, center, h.e.kindId !== 'highway' || count[h.e.name] > 1))}</span></button>`;
    li.querySelector('button').addEventListener('click', () => showResult(h.e, idx));
    ul.appendChild(li);
  }
}
// A road, track or trail: all of it is drawn (highlight.js). Anything else: the map goes there and a pin marks it.
function showLine(e, idx) {
  const { line, box } = search.lineOf(idx, e);
  if (!line.whole) line.tiles = highlight.tilesIn(box);
  return highlight.show(e.name, e.kindLabel, line, box);
}
function showResult(e, idx) {
  $('search').hidden = true;
  if (searchMarker) searchMarker.remove();
  searchMarker = null;
  highlight.clear();
  if (search.LINES.has(e.kindId) && (e.own || e.bbox) && landArchive(state.manifest)) { showLine(e, idx); return; }
  if (e.bbox && (e.bbox[2] - e.bbox[0] > 1e-4 || e.bbox[3] - e.bbox[1] > 1e-4)) {
    map.fitBounds([[e.bbox[0], e.bbox[1]], [e.bbox[2], e.bbox[3]]], { padding: 60, maxZoom: 15, animate: false });
  } else {
    map.jumpTo({ center: [e.lon, e.lat], zoom: Math.max(map.getZoom(), search.zoomFor(e.kindId)) });
  }
  searchMarker = new maplibregl.Marker({ color: '#c62828' }).setLngLat([e.lon, e.lat])
    .setPopup(new maplibregl.Popup({ offset: 30 }).setText(`${e.name} (${e.kindLabel})`)).addTo(map);
  searchMarker.togglePopup();
}
$('open-search').addEventListener('click', () => {
  $('search').hidden = false;
  $('sr-q').focus();
  runSearch();
});
$('close-search').addEventListener('click', () => { $('search').hidden = true; });
$('sr-q').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(runSearch, 120); });
$('sr-q').addEventListener('keydown', (ev) => {
  if (ev.key === 'Enter') { const b = $('sr-list').querySelector('button'); if (b) b.click(); }
});

// ----------------------------------------------------------------------------------------------- storage screen

function openStorage() {
  $('storage').hidden = false;
  renderStorage();
}
function closeStorage() { $('storage').hidden = true; }

// ----------------------------------------------------------------------------------------------- symbols page

// One glossary for every pack (owner, 2026-12-04), built by `python -m gisnav.glossary` from the style fragments and
// icons the packs are built from; glossary.json is in the app shell, so the page works offline.
let glossaryShown = false;
function glossarySample(e, icons) {
  const uri = (svg) => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  if (e.kind === 'icon') {
    return e.icons.map((n) => `<img src="${uri(icons[n] || '')}" alt="" width="26" height="26">`).join('');
  }
  if (e.kind === 'fill') {
    const pat = e.pattern ? `<b style="background-image:url('${uri(icons[e.pattern] || '')}')"></b>` : '';
    const col = e.color ? `<i style="background:${esc(e.color)};opacity:${e.opacity ?? 1}"></i>` : '';
    return `<span class="gl-sw">${col}${pat}</span>`;
  }
  if (e.kind === 'line') {
    const w = e.width, dash = e.dash ? ` stroke-dasharray="${e.dash.map((d) => Math.max(d * w, 0.5)).join(' ')}"` : '';
    const casing = e.casing ? `<line x1="3" y1="9" x2="41" y2="9" stroke="${esc(e.casing)}" stroke-width="${w + 3}"/>` : '';
    return `<svg class="gl-ln" viewBox="0 0 44 18" width="44" height="18" aria-hidden="true">${casing}` +
      `<line x1="3" y1="9" x2="41" y2="9" stroke="${esc(e.color)}" stroke-width="${w}"${dash} opacity="${e.opacity ?? 1}"/></svg>`;
  }
  if (e.kind === 'compass') return compass.roseSvg(-40);   // phone turned 40 degrees east of north
  if (e.kind === 'text') {
    const halo = e.halo ? `;text-shadow:0 0 2px ${esc(e.halo)},0 0 2px ${esc(e.halo)}` : '';
    return `<span class="gl-tx" style="color:${esc(e.color)}${halo}">${esc(e.sample)}</span>`;
  }
  return '';
}
async function openGlossary() {
  $('glossary').hidden = false;
  if (glossaryShown) return;
  try {
    const g = await (await fetch('glossary.json')).json();
    $('glossary-body').innerHTML = g.sections.map((s) => `<h3>${esc(s.title)}</h3><ul>` + s.entries.map((e) =>
      `<li><span class="gl-s">${glossarySample(e, g.icons)}</span><span>${esc(e.label)}</span></li>`).join('') + '</ul>').join('');
    glossaryShown = true;
  } catch (err) {
    $('glossary-body').textContent = 'The symbol list could not be loaded: ' + err.message;
  }
}

function log(msg) {
  const d = document.createElement('div');
  d.textContent = msg;
  $('st-log').prepend(d);
}

function showProgress(done, total, path) {
  $('st-progress').hidden = false;
  $('st-stop').hidden = true;
  $('st-cancel').hidden = !packio.isBusy();
  $('st-bar').max = total || 1;
  $('st-bar').value = done;
  $('st-progress-text').textContent = `${mb(done)} of ${mb(total)}${path ? ' · ' + path : ''}`;
}

// Why a download or import stopped, in words, shown under the progress bar and in the log (critique finding 16). A
// stopped run never replaces the installed version: it is recorded as the pack's unfinished update, or as an
// incomplete pack, so its files survive a Delete of another pack (packio.keepStopped, review #147 finding 4).
function stopText(err, what = 'Download') {
  const kind = packio.stopKind(err);
  const kept = 'The installed version, if any, is kept';
  if (kind === 'stall') return `${what} stopped: ${err.message}; check the connection. ${kept}; run it again to continue from where it stopped.`;
  if (kind === 'cancel') return `${what} cancelled. ${kept}; run it again to continue from where it stopped.`;
  if (kind === 'storage') return `${what} stopped: ${err.message}. ${kept}; free some space (delete a pack you do not need; the files downloaded so far are kept), then run it again.`;
  return `${what} failed: ${err.message}. ${kept}; run it again to resume.`;
}
let lastStop = null;                       // stopKind of the last stopped run ('cancel' ends Update all packs)
function showStop(err, what) {
  const t = stopText(err, what);
  lastStop = packio.stopKind(err);
  log(t);
  $('st-progress').hidden = false;
  $('st-cancel').hidden = true;
  $('st-stop').hidden = false;
  $('st-stop').textContent = t;
  return t;
}

async function renderQuota(request) {
  const q = await store.persistence(request);
  const pct = q.quota ? ` (${(100 * q.usage / q.quota).toFixed(1)} %)` : '';
  $('st-quota').innerHTML = `Persisted: <b data-persisted="${q.persisted}">${q.persisted ? 'yes' : 'no'}</b>` +
    `${q.persisted ? '' : ' <button type="button" id="st-persist">Ask again</button>'}` +
    ` · used ${mb(q.usage)} of ${mb(q.quota)}${pct}`;
  const b = $('st-persist');
  if (b) b.addEventListener('click', () => renderQuota(true));
  return q;
}

// Calls can overlap (a finished download re-renders while the user opens the screen): only the latest one fills the
// list, cleared after its last await, so the buttons are never listed twice.
let storageRender = 0;
async function renderStorage() {
  const gen = ++storageRender;
  const shell = (await caches.keys().catch(() => [])).filter((k) => k.startsWith('gisnav-shell-')).join(', ');
  $('st-version').textContent = `Viewer: ${shell || 'not stored offline yet'}. Packs and tracks are stored only on this device.`;
  $('st-tabnote').hidden = !IOS_TAB;
  $('st-tabnote').textContent = TAB_NOTE;
  renderAppUpdateMsg();
  await renderQuota(false);
  const ul = $('st-packs');
  let packs = [];
  try { packs = store.opfsSupported() ? await store.listPacks() : []; } catch (e) { log('Storage: ' + e.message); }
  if (gen !== storageRender) return;
  ul.innerHTML = '';
  if (!store.opfsSupported()) ul.innerHTML = '<li>This browser cannot store packs (no Origin Private File System).</li>';
  else if (!packs.length) ul.innerHTML = '<li class="small">None yet.</li>';
  for (const p of packs) {
    const li = document.createElement('li');
    li.dataset.pack = p.id;
    const inc = p.missing && p.missing.length ? ` · <b>incomplete: ${p.missing.length} file(s) missing</b>` : '';
    const pend = p.pending ? `<div class="small" data-pending="1"><b>Update to v${esc(p.pending.pack_version)} not finished:</b> ` +
      `${p.pending.missing.length} file(s) still missing. The map keeps using v${esc(p.pack_version)} until it is complete. ` +
      (p.pending.source && (p.pending.source.kind === 'url' || p.pending.source.kind === 'release')
        ? '<button type="button" data-act="resume">Resume download</button>' : 'Import the remaining files.') + '</div>' : '';
    const online = p.source && (p.source.kind === 'url' || p.source.kind === 'release');
    li.innerHTML = `<div><b>${esc(p.name)}</b> <span class="small">v${esc(p.pack_version)} · ${mb(p.total_bytes)}` +
      ` · from ${sourceLabel(p.source)}${inc}</span></div>${pend}
      <div class="row">
        <button type="button" data-act="open">Open</button>
        <button type="button" data-act="verify">Verify</button>
        <button type="button" data-act="deep">Deep check</button>
        <button type="button" data-act="update"${online ? '' : ' disabled title="Imported from Files: import the new files to update"'}>Check for updates</button>
        <button type="button" data-act="delete">Delete</button>
      </div><div class="small result"></div>`;
    const out = li.querySelector('.result');
    li.querySelector('[data-act="open"]').addEventListener('click', async () => {
      closeStorage(); await refreshPacks(); await loadPack('device', p.id, true);
    });
    li.querySelector('[data-act="verify"]').addEventListener('click', async () => {
      out.textContent = 'Checking ...';
      const problems = await packio.verifyPack(p);
      out.textContent = problems.length ? 'Problems: ' + problems.slice(0, 5).join('; ') : 'OK: every file present, a tile read from each archive.';
      li.dataset.verify = problems.length ? 'bad' : 'ok';
    });
    li.querySelector('[data-act="deep"]').addEventListener('click', async () => {
      if (packio.isBusy()) { out.textContent = 'Wait for the running download or import to finish.'; return; }
      out.textContent = 'Re-reading every stored file and checking its sha256 ...';
      const problems = await packio.verifyPack(p, true, showProgress);
      out.textContent = problems.length ? 'Damaged: ' + problems.slice(0, 5).join('; ') +
        '. Download again or import to repair.' : 'OK: every stored file matches its sha256.';
      li.dataset.verify = problems.length ? 'bad' : 'ok';
    });
    const resume = li.querySelector('[data-act="resume"]');
    if (resume) {
      resume.addEventListener('click', () => (p.pending.source.kind === 'release'
        ? downloadRelease(p.id) : downloadPack(p.pending.source.base)));
    }
    li.querySelector('[data-act="update"]').addEventListener('click', async () => {
      out.textContent = 'Checking ...';
      if (p.source && p.source.kind === 'release') {
        const idx = await packio.listRelease();
        const e = idx && idx.packs.find((x) => x.id === p.id);
        if (!e) { out.textContent = 'Not in the online list (no connection, or the pack was withdrawn).'; return; }
        if (e.manifest_sha256 === p.manifest_sha256 && !(p.missing || []).length && !p.pending) {
          out.textContent = `Up to date (v${p.pack_version}).`; return;
        }
        out.innerHTML = `v${esc(e.version)} available online. <button type="button">Download changes</button>`;
        out.querySelector('button').addEventListener('click', () => downloadRelease(p.id));
        return;
      }
      try {
        const u = await packio.checkUpdate(p);
        if (u.same) { out.textContent = `Up to date (v${p.pack_version}).`; return; }
        out.innerHTML = `v${esc(u.version)} available: ${u.files} changed file(s), ${mb(u.bytes)}. <button type="button">Download changes</button>`;
        out.querySelector('button').addEventListener('click', () => downloadPack(p.source.base));
      } catch (e) { out.textContent = 'Cannot reach the pack server: ' + e.message; }
    });
    li.querySelector('[data-act="delete"]').addEventListener('click', () => {
      out.innerHTML = `Delete ${esc(p.name)} from this device? <button type="button" data-yes>Delete</button> <button type="button" data-no>Keep</button>`;
      out.querySelector('[data-no]').addEventListener('click', () => { out.textContent = ''; });
      out.querySelector('[data-yes]').addEventListener('click', async () => {
        if (packio.isBusy()) { out.textContent = 'Wait for the running download or import to finish.'; return; }
        const freed = await store.deletePack(p.id);
        log(`Deleted ${p.name} (${mb(freed)} freed).`);
        await refreshPacks();
        renderStorage();
        if (state.packId === p.id && state.packWhere === 'device') start();
      });
    });
    ul.appendChild(li);
  }
  renderOnline().catch((e) => log('Online list: ' + e.message));
}

function sourceLabel(src) {
  if (src && src.kind === 'url') return esc(src.base);
  if (src && src.kind === 'release') return `online (${esc(src.tag)})`;
  return 'Files';
}

// "Get packs online" (decisions 0014, 0031): packs.json from the viewer's own site lists the packs of the current
// GitHub release. With a download proxy each pack installs in one tap; without one, the volume links open in Safari
// (save to Files, then Import from Files below).
async function renderOnline() {
  const box = $('st-online-box'), ul = $('st-online'), note = $('st-online-note');
  const idx = await packio.listRelease();
  box.hidden = !idx || !idx.packs.length;          // the committed placeholder lists no packs until a release
  if (box.hidden) return;
  const local = new Map((store.opfsSupported() ? await store.listPacks() : []).map((p) => [p.id, p]));
  note.textContent = idx.proxy
    ? `Release ${idx.tag}. Download installs straight into this device's storage; updates fetch changed files only. ` +
      'Keep gisnav open on screen while it runs.'
    : `Release ${idx.tag}. Tap each volume, save it to Files, then use Import from Files below with all the volumes ` +
      'of the pack.';
  ul.innerHTML = '';
  for (const e of idx.packs) {
    const li = document.createElement('li');
    li.dataset.online = e.id;
    const have = local.get(e.id);
    const state_ = !have ? '' : have.manifest_sha256 === e.manifest_sha256 && !(have.missing || []).length && !have.pending
      ? ' · on this device, up to date' : ` · on this device (v${esc(have.pack_version)}), update available`;
    const links = idx.proxy ? '' : '<div class="small">' + e.volumes.map((v) =>
      `<a href="${esc(v.url)}" download>${esc(v.name)}</a> (${mb(v.size_bytes)})`).join('<br>') + '</div>';
    li.innerHTML = `<b>${esc(e.name)}</b> <span class="small">v${esc(e.version)} · ${mb(e.total_bytes)}${state_}</span>` +
      (idx.proxy ? ` <button type="button">${have ? 'Download changes' : 'Download'}</button>` : '') + links;
    const b = li.querySelector('button');
    if (b) b.addEventListener('click', () => downloadRelease(e.id, idx));
    ul.appendChild(li);
  }
}

async function downloadRelease(id, idx = null) {
  try {
    idx = idx || await packio.listRelease();
    const e = idx && idx.packs.find((x) => x.id === id);
    if (!e) throw new Error('not in the online list (no connection?)');
    log(`Downloading ${e.name} v${e.version} from release ${idx.tag} ...`);
    const res = await packio.installFromRelease(idx, e, showProgress);
    await finishInstall(res, 'downloaded');
    return res;
  } catch (err) {
    showStop(err, 'Download');
    return null;
  }
}

// Download a pack from a pack server's /packs index (the first pack listed). The Storage box for this is gone (owner,
// 2026-12-04: "no longer relevant given hosting on GitHub"); the viewer tests still use it against their test server.
async function downloadFromServer(url) {
  const { base, packs } = await packio.listServer(url);
  if (!packs.length) throw new Error('the server has no packs');
  return downloadPack(`${base}/packs/${encodeURIComponent(packs[0].id)}`);
}
window.gisnav.downloadFromServer = downloadFromServer;

async function finishInstall(res, verb) {
  const p = res.pack;
  if (res.failures.length) log(`${res.failures.length} file(s) failed: ${res.failures.slice(0, 3).join('; ')}`);
  if (res.kept) {
    log(`${p.name}: update to v${p.pending.pack_version} ${verb} only in part (${p.pending.missing.length} file(s) ` +
      `still missing); the map keeps using v${p.pack_version}.`);
  } else {
    log(p.missing.length ? `${p.name}: ${verb}, but ${p.missing.length} file(s) are still missing.`
      : `${p.name} v${p.pack_version}: ${verb}, every file checked against the manifest.`);
  }
  const q = await renderQuota(true);
  log(`Persistent storage: ${q.persisted ? 'granted' : 'not granted (the browser may clear packs when space is low)'}.`);
  await refreshPacks();
  if (!res.kept && !p.missing.length && (state.packId === p.id || state.packWhere !== 'device' || !$('packmsg').hidden)) {
    await loadPack('device', p.id, state.packId !== p.id);
  }
  // Old blobs go only after the map has switched to the new version.
  if (!res.kept && !p.missing.length && !packio.isBusy()) {
    const freed = await store.gcBlobs();
    if (freed) log(`Freed ${mb(freed)} of files the new version no longer uses.`);
  }
  await renderStorage();
  keepLines().catch(() => {});
}

// ----------------------------------------------------------------------------------------------- app update (0042)
// The Home Screen app updates in place. Packs (OPFS), tracks and settings (IndexedDB, localStorage) are never touched
// by a new viewer version: only the shell cache is replaced, after the new one is complete (sw.js). A new version
// waits until "Update now" (or until no gisnav window is open), so a running page never mixes old and new files.
// iOS rarely navigates a Home Screen app (it resumes it), so the browser's own update check seldom runs: the app asks
// itself on launch, on return to the foreground, when the connection comes back, and from Storage.
let swReg = null;
let appCheck = null;          // the running check (one at a time)
let appLastCheck = 0;
let appUpdateLater = null;    // the waiting worker "Later" was tapped for (a newer one shows the banner again)
let packsUpdating = false;    // "Update all packs" running: no app reload in between two packs
const APP_CHECK_EVERY_MS = 60 * 1000;
const APP_CHECK_TIMEOUT_MS = 90 * 1000;   // iOS may suspend the app mid-check: never let one check block the next

// The promise's value, or 'timeout' after ms.
const orTimeout = (promise, ms) => Promise.race([promise, new Promise((r) => setTimeout(() => r('timeout'), ms))]);

// Ask a service worker for its BUILD; null when it does not answer (older workers do not).
function swBuild(sw, ms = 2000) {
  return new Promise((resolve) => {
    if (!sw) { resolve(null); return; }
    const ch = new MessageChannel();
    const t = setTimeout(() => resolve(null), ms);
    ch.port1.onmessage = (e) => { clearTimeout(t); resolve(e.data); };
    try { sw.postMessage('build', [ch.port2]); } catch (e) { clearTimeout(t); resolve(null); }
  });
}
window.gisnav.appBuild = () => swBuild(navigator.serviceWorker && navigator.serviceWorker.controller);

// Resolves when an installing worker has finished installing (then it is reg.waiting) or failed (redundant).
function installSettled(sw) {
  return new Promise((resolve) => {
    const busy = () => sw.state === 'parsed' || sw.state === 'installing';
    if (!busy()) { resolve(); return; }
    const f = () => { if (!busy()) { sw.removeEventListener('statechange', f); resolve(); } };
    sw.addEventListener('statechange', f);
  });
}

function appMsg(html) { $('st-app-msg').innerHTML = html; }

// A version waiting to take over from the one running this page. The first install also passes through "installed"
// (and skips waiting at once): with no controlling worker yet it is not an update.
function waitingUpdate() {
  const w = swReg && swReg.waiting;
  return w && w.state === 'installed' && navigator.serviceWorker.controller ? w : null;
}

// The banner, over whatever screen is open, and the same offer in Storage.
function showAppUpdate() {
  const el = $('app-update');
  if (!waitingUpdate()) { el.hidden = true; return; }
  renderAppUpdateMsg();
  if (appUpdateLater === swReg.waiting) return;
  el.innerHTML = '<span>A new version of gisnav is ready. Packs, tracks and settings stay on this device.</span>' +
    '<button type="button" data-act="update-now">Update now</button><button type="button" data-act="later">Later</button>';
  el.querySelector('[data-act="update-now"]').addEventListener('click', applyAppUpdate);
  el.querySelector('[data-act="later"]').addEventListener('click', () => { appUpdateLater = swReg.waiting; el.hidden = true; });
  el.hidden = false;
}

function renderAppUpdateMsg() {
  if (!waitingUpdate()) return;
  appMsg('A new version of the viewer is ready. <button type="button" data-act="update-now">Update now</button>');
  $('st-app-msg').querySelector('button').addEventListener('click', applyAppUpdate);
}

// "Update now": the waiting version takes over, then the page reloads into it (offline-safe: it is fully cached).
function applyAppUpdate() {
  const waiting = waitingUpdate();
  if (!waiting) return;
  if (packio.isBusy() || packsUpdating) {
    status('Wait for the running download or import to finish, then update.', 6000);
    appMsg('Wait for the running download or import to finish, then update.');
    return;
  }
  let gone = false;
  const reload = () => { if (!gone) { gone = true; location.reload(); } };
  navigator.serviceWorker.addEventListener('controllerchange', reload, { once: true });
  waiting.addEventListener('statechange', () => { if (waiting.state === 'activated') reload(); });
  $('app-update').innerHTML = '<span>Updating ...</span>';
  appMsg('Updating ...');
  waiting.postMessage('skipWaiting');
  // No takeover (the waiting version was replaced or stopped meanwhile): offer again what is there now.
  setTimeout(() => {
    if (gone) return;
    showAppUpdate();
    if (!waitingUpdate()) appMsg('The update did not start. Tap Check for app update to try again.');
  }, 10000);
}

// Another gisnav window applied an update: this page still runs the old code, so offer a reload (never a surprise
// reload: a download or a planned route may be on screen).
let hadController = 'serviceWorker' in navigator && !!navigator.serviceWorker.controller;
function onControllerChange() {
  if (hadController && !$('app-update').textContent.startsWith('Updating')) {
    const el = $('app-update');
    el.innerHTML = '<span>gisnav was updated in another window. Reload to use the new version.</span>' +
      '<button type="button" data-act="reload">Reload</button>';
    el.querySelector('button').addEventListener('click', () => location.reload());
    el.hidden = false;
  } else {
    showAppUpdate();
  }
  hadController = !!navigator.serviceWorker.controller;
}

// manual: from the Storage button (always checks, says what happened). Otherwise quiet and at most once a minute.
function checkAppUpdate(manual) {
  if (appCheck) return manual ? appCheck.then(() => checkAppUpdate(true)) : appCheck;
  const run = runAppCheck(manual).catch((e) => { if (manual) appMsg('App update check failed: ' + esc(e.message)); });
  appCheck = orTimeout(run, APP_CHECK_TIMEOUT_MS).then((r) => {
    if (r === 'timeout' && manual) appMsg("No answer from the viewer's site. Nothing changed; try again later.");
  }).finally(() => { appCheck = null; });
  return appCheck;
}

async function runAppCheck(manual) {
  const say = manual ? appMsg : () => {};
  const current = async () => (await swBuild(navigator.serviceWorker.controller)) || 'this version';
  if (!swReg) {
    say('This browser does not keep the viewer offline here (no service worker), so there is nothing to update: ' +
        'a reload already loads the latest version.');
    return;
  }
  if (waitingUpdate()) { showAppUpdate(); return; }
  if (!manual && Date.now() - appLastCheck < APP_CHECK_EVERY_MS) return;
  if (navigator.onLine === false) { say('Offline: cannot check for an app update. Nothing changed.'); return; }
  appLastCheck = Date.now();
  say('Checking for an app update ...');
  try {
    await swReg.update();
  } catch (e) {
    say(`Cannot reach the viewer's site (${esc(e.message)}). Nothing changed.`);
    return;
  }
  const nw = swReg.installing;
  if (nw) {
    say('Downloading the new version ...');
    await installSettled(nw);
  }
  if (waitingUpdate()) { showAppUpdate(); return; }
  if (nw && nw.state === 'redundant') {
    say('The new version could not be downloaded completely. This version stays; try again later.');
  } else {
    say(`You have the latest version of the viewer (${esc(await current())}).`);
  }
}

// Shell files of an update as they land (sw.js install).
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.addEventListener('message', (e) => {
    const m = e.data;
    if (!m || m.type !== 'gisnav-sw-progress' || !appCheck) return;
    if ($('st-app-msg').textContent.startsWith('Downloading the new version') ||
        $('st-app-msg').textContent.startsWith('Checking')) {
      appMsg(`Downloading the new version: ${m.done} of ${m.total} files ...`);
    }
  });
}

// "Update all packs": every stored pack against its source (the release's packs.json, fetched no-store, or the pack
// server's manifest). Changed files only; a pack keeps its complete old version until the new one has every file
// (packio.recordInstall), and old files are freed only after the map has switched (finishInstall).
async function updateAllPacks() {
  if (packsUpdating) return;
  packsUpdating = true;
  try { await updateEachPack(); } finally { packsUpdating = false; }
}

async function updateEachPack() {
  const say = (html) => { $('st-packs-msg').innerHTML = html; };
  if (packio.isBusy()) { say('Wait for the running download or import to finish.'); return; }
  if (navigator.onLine === false) { say('Offline: cannot check the packs. Nothing changed.'); return; }
  let packs = [];
  try { packs = store.opfsSupported() ? await store.listPacks() : []; } catch (e) { say('Storage: ' + esc(e.message)); return; }
  if (!packs.length) { say('No packs on this device.'); return; }
  say('Checking the packs ...');
  let idx;                                 // packs.json, read once
  const lines = [];
  for (const p of packs) {
    const src = (p.pending && p.pending.source) || p.source || { kind: 'files' };
    const name = esc(p.name);
    try {
      if (src.kind === 'release') {
        if (idx === undefined) idx = await packio.listRelease();
        const e = idx && idx.packs.find((x) => x.id === p.id);
        if (!e) { lines.push(`${name}: not in the online list (no connection, or the pack was withdrawn); kept.`); continue; }
        if (e.manifest_sha256 === p.manifest_sha256 && !(p.missing || []).length && !p.pending) {
          lines.push(`${name}: up to date (v${esc(p.pack_version)}).`); continue;
        }
        if (!idx.proxy) { lines.push(`${name}: v${esc(e.version)} online; this release has no download proxy, use Get packs online.`); continue; }
        say(`Updating ${name} to v${esc(e.version)} ...`);
        lastStop = null;
        const res = await downloadRelease(p.id, idx);
        lines.push(packResultLine(p, res));
        if (!res && lastStop === 'cancel') { lines.push('Update all packs cancelled; the other packs were not checked.'); break; }
      } else if (src.kind === 'url') {
        const u = await packio.checkUpdate({ ...p, source: src });
        if (u.same) { lines.push(`${name}: up to date (v${esc(p.pack_version)}).`); continue; }
        say(`Updating ${name} to v${esc(u.version)}: ${u.files} changed file(s), ${mb(u.bytes)} ...`);
        lastStop = null;
        const res = await downloadPack(src.base);
        lines.push(packResultLine(p, res));
        if (!res && lastStop === 'cancel') { lines.push('Update all packs cancelled; the other packs were not checked.'); break; }
      } else {
        lines.push(`${name}: imported from Files; import the new files to update it.`);
      }
    } catch (e) {
      lines.push(`${name}: cannot reach its source (${esc(e.message)}); kept as it is.`);
    }
  }
  say(lines.join('<br>'));
}

function packResultLine(p, res) {
  const name = esc(p.name);
  if (!res) return `${name}: update failed, the current version is kept (see the log; run it again to resume).`;
  const r = res.pack;
  if (res.kept) return `${name}: update to v${esc(r.pending.pack_version)} not complete; the map keeps v${esc(r.pack_version)}.`;
  if (r.missing && r.missing.length) return `${name}: v${esc(r.pack_version)}, ${r.missing.length} file(s) still missing.`;
  return `${name}: updated to v${esc(r.pack_version)}.`;
}

async function downloadPack(packBase) {
  try {
    log('Downloading ' + packBase + ' ...');
    const res = await packio.installFromServer(packBase, showProgress);
    await finishInstall(res, 'downloaded');
    return res;
  } catch (e) {
    showStop(e, 'Download');
    return null;
  }
}

$('st-import').addEventListener('change', async (e) => {
  const files = e.target.files;
  if (!files || !files.length) return;
  try {
    log(`Importing ${files.length} file(s) ...`);
    const res = await packio.importFiles(files, showProgress);
    await finishInstall(res, 'imported');
  } catch (err) {
    showStop(err, 'Import');
  } finally {
    e.target.value = '';
  }
});
$('st-cancel').addEventListener('click', () => { if (packio.cancel()) $('st-cancel').hidden = true; });
$('st-app-check').addEventListener('click', () => checkAppUpdate(true));
$('st-packs-update').addEventListener('click', () => updateAllPacks().catch((e) => { $('st-packs-msg').textContent = e.message; }));
$('open-storage').addEventListener('click', openStorage);
$('close-storage').addEventListener('click', closeStorage);
$('open-glossary').addEventListener('click', openGlossary);
$('close-glossary').addEventListener('click', () => { $('glossary').hidden = true; });

// ----------------------------------------------------------------------------------------------- UI wiring

const narrow = () => window.matchMedia('(max-width: 600px)').matches;   // phone: Menu and Route are both bottom sheets
function openMenu(open) {
  $('panel').hidden = !open;
  $('panel-toggle').setAttribute('aria-expanded', String(open));
  if (open && narrow() && !$('routes').hidden) openRoutes(false);
}
$('panel-toggle').addEventListener('click', () => openMenu($('panel').hidden));
if (window.matchMedia('(min-width: 601px)').matches) { $('panel').hidden = false; $('panel-toggle').setAttribute('aria-expanded', 'true'); }
$('pack').addEventListener('change', (e) => {
  const [where, ...rest] = e.target.value.split(':');
  loadPack(where, rest.join(':'), true).catch((err) => status(err.message));
});
$('imagery').addEventListener('change', (e) => setImagery(e.target.checked));
$('inferred').addEventListener('change', (e) => setInferred(e.target.checked));
$('landuse').addEventListener('change', (e) => setLanduse(e.target.checked));
$('landrules').addEventListener('change', (e) => setLandrules(e.target.checked));

// Route panel: one panel, two tabs. Map taps add route points only while the Plan tab is open.
function routesTab(tab) {
  $('tab-plan').setAttribute('aria-selected', String(tab === 'plan'));
  $('tab-tracks').setAttribute('aria-selected', String(tab === 'tracks'));
  $('tracks').hidden = tab !== 'tracks';
  if (tab === 'tracks') tracks.show().catch((e) => status('Tracks: ' + e.message, 6000));
  plan.setOn(tab === 'plan').catch((e) => status('Route: ' + e.message, 6000));
}
function openRoutes(open) {
  if (open && narrow() && !$('panel').hidden) openMenu(false);
  $('routes').hidden = !open;
  $('route').setAttribute('aria-pressed', String(open));
  if (open) routesTab('plan');
  else { $('tracks').hidden = true; plan.setOn(false).catch(() => {}); }
}
$('route').addEventListener('click', () => { if (review.active()) review.close(); openRoutes($('routes').hidden); });

// Channel review (decision 0048): imagery and depths underneath, the review sheet at the bottom.
function showGroups(list) {
  for (const g of state.groups) state.groupOn[g] = list.includes(g);
  state.review = true;                // never saved: the next pack load restores the one view
  refresh();
}
async function openReview() {
  openRoutes(false);
  if (narrow()) openMenu(false);
  await review.open({ map, status, download: tracks.download, showGroups });
}
$('close-routes').addEventListener('click', () => openRoutes(false));
$('tab-plan').addEventListener('click', () => routesTab('plan'));
$('tab-tracks').addEventListener('click', () => routesTab('tracks'));

// No page zoom: only the map zooms. iOS ignores user-scalable=no for pinches, so stop its gesture events too
// (MapLibre zooms from touch events, which this leaves alone).
for (const ev of ['gesturestart', 'gesturechange', 'gestureend']) document.addEventListener(ev, (e) => e.preventDefault());
$('gps').addEventListener('click', () => (pos.on ? stopGps() : startGps()));
// Compass rose (owner, 2026-12-04): phone heading on a north-up rose; the variation at the GPS fix, else the map centre.
const rose = compass.attach($('compass'), () => own.fix || { lat: map.getCenter().lat, lon: map.getCenter().lng });
$('compass').addEventListener('click', () => {
  if (rose.takeHeld()) return;                 // the end of a long press that turned it off
  rose.tap().then((msg) => { if (msg) status(msg, 6000); });
});
// Bottom right, above the attribution button (owner, 2026-12-04, screenshot: "this is where I imagine the rose to be"):
// a map control, so MapLibre stacks it over the attribution (a bottom control added later goes above).
map.addControl({ onAdd: () => { const w = document.createElement('div'); w.className = 'maplibregl-ctrl compass-ctrl';
  w.appendChild($('compass')); return w; }, onRemove: () => {} }, 'bottom-right');
window.gisnav.compass = compass;
// the card follows the control row while it is open: the rose gains heading lines or is enlarged, the window turns
const barObs = new ResizeObserver(barHeight);
document.querySelectorAll('.maplibregl-ctrl-bottom-left, .maplibregl-ctrl-bottom-right').forEach((el) => barObs.observe(el));
$('compass').addEventListener('transitionend', barHeight);
window.addEventListener('resize', barHeight);

// Speed and course over ground (owner, 2026-12-04: "Add COG and the velocity feature"; "plain text in top right of
// screen in line with menu button"; the GPS button is its switch): shown while the GPS has a recent fix, averaged (velocity.js); the course in degrees true in every pack, as the phone's GPS gives it (owner, 2026-12-04: "True everywhere"; the rose stays magnetic, the phone compass's own value).
// Speed in mph in a land pack, knots in a pack with sea routing (owner, 2026-12-04; velocity.speedText).
function drawVelocity() {
  const v = pos.on ? vel.t.get() : null;
  vel.el.hidden = !v;
  if (!v) { vel.el.textContent = ''; return; }
  const cog = v.cog == null ? '---' : String(Math.round(v.cog) % 360).padStart(3, '0') + '°T';
  vel.el.textContent = `${velocity.speedText(v.sog_kn, plan.hasWater())} · COG ${cog}`;
  vel.el.title = `Speed and course over ground, ${v.src === 'gps' ? 'GPS speed' : 'from positions'}, averaged`;
}
pos.listeners.add((f) => { vel.t.add(f); drawVelocity(); });
setInterval(drawVelocity, 5000);                 // hide a stale readout (no fix for 15 s)
window.gisnav.velocity = velocity;
window.gisnav.vel = vel;
$('centre').addEventListener('click', () => {
  if (own.fix) map.easeTo({ center: [own.fix.lon, own.fix.lat], zoom: Math.max(map.getZoom(), 13) });
  else status(pos.on ? 'No position yet.' : 'Turn GPS on first.', 3000);
});

highlight.init({ map, status, archive: () => packArchive('tiles/land.pmtiles'), labelBand: tracks.labelBand });
start().catch((e) => { status(e.message); showPackMessage(null, 'Could not open a pack: ' + e.message); })
  .then(() => keepLines()).catch(() => {});
window.addEventListener('online', () => keepLines().catch(() => {}));
if ((params.get('pos') || pref('gps')) === 'on' || params.get('pos') === 'phone') startGps();

// Ask for persistent storage on every launch until it is granted, so the browser does not evict packs under storage
// pressure (persistence() asks only when not persisted yet).
if (store.opfsSupported()) store.persistence(true).catch(() => {});

if ('serviceWorker' in navigator && window.isSecureContext && params.get('sw') !== '0') {
  // updateViaCache 'none': the update check never takes sw.js from the HTTP cache.
  navigator.serviceWorker.register('./sw.js', { scope: './', updateViaCache: 'none' }).then((reg) => {
    swReg = reg;
    reg.addEventListener('updatefound', () => {
      const nw = reg.installing;
      if (nw) nw.addEventListener('statechange', () => { if (nw.state === 'installed') showAppUpdate(); });
    });
    navigator.serviceWorker.addEventListener('controllerchange', onControllerChange);
    showAppUpdate();                                     // a version that was already waiting
    checkAppUpdate(false).catch(() => {});               // launch
  }).catch((e) => console.warn('service worker:', e.message));
  const quiet = () => { if (swReg) checkAppUpdate(false).catch(() => {}); };
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') quiet(); });
  window.addEventListener('online', quiet);
}
tracks.init({ map, pos, startGps, stopGps, status, $, tides: packTides, water: plan.hasWater, closeRoutes: () => openRoutes(false) }).catch((e) => status('Tracks: ' + e.message, 6000));
plan.init({ map, $, status, packText, packArchive, tides: packTides, manifest: () => state.manifest, saveRoute: tracks.saveRoute,
            download: tracks.download })
  .catch((e) => status('Route: ' + e.message, 6000));
window.gisnav.started = true;
