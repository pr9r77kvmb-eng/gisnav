// Channels traced from imagery (pilot): decision 0055, PILOT LIVE 2026-12-07 for the owner's test ("I want to test it
// live tomorrow morning"). Packs whose manifest lists routing.channelnet carry routing/channelnet.json: channel
// centre-lines traced from the shape of the satellite depth surface (gisnav.channelnet), each checked on the pack's own
// routing cells and given a class:
//   A  the cells join along it at the level shown, and another source backs it (laser depths, an owner line, AIS
//      traffic, charted depths, a known channel): green;
//   B  the cells join, satellite estimate only: blue;
//   C  the picture shows a channel but the pack's cells close it: orange dashes. Never routed; it is a candidate in
//      the channel review (0048) for the owner to confirm or reject.
// One switch, "Channels traced from imagery (pilot)", default on, remembered per pack, turns the whole pilot off: the
// overlay and the traced pieces in the router's connector search (connectors plane 1, plan.setChannelnet). Nothing
// opens a cell: the router's fine search still tests every cell against the slider.
import { labelBand } from './tracks.js';

export const SRC = 'gisnav-channelnet';
export const LAYERS = ['gisnav-channelnet-ab', 'gisnav-channelnet-c'];
export const COLOR = { A: '#2e7d32', B: '#1e88e5', C: '#ff6d00' };
const FT = { 10: 3, 13: 4, 16: 5, 19: 6, 25: 8, 31: 10, 46: 15 };   // slider levels: need(ft) dm -> ft
const BACKED = { owner: 'owner line', channel: 'known channel', ais: 'AIS traffic 2023', laser: 'ICESat-2 laser depths',
                 chart: 'charted depths' };
const EMPTY = { type: 'FeatureCollection', features: [] };

let ctx = null;
const S = { packId: null, key: null, on: false, data: null, loading: null };

export const available = () => { const m = ctx && ctx.manifest(); return !!(m && m.routing && m.routing.channelnet); };
export const isOn = () => S.on;
export const _state = S;

function pref(v) {
  const k = `gisnav:channelnet:${S.packId}`;
  try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, String(v)); } catch (e) { /* off */ }
  return null;
}

// level (dm) in words: a slider level in feet, else the depth rounded down to whole feet
export function ftOf(dm) { return FT[dm] ?? Math.floor((+dm || 0) / 3.048 + 1e-9); }

// One line for the tap card (popup.describe 'gisnav-channelnet'): class, least depth, source.
export function describe(p) {
  const c = p.c, km = +p.km ? `, ${(+p.km).toFixed(1)} km` : '';
  const line = +p.l > 0 && +p.l < 255 ? `; least depth on the line as drawn ${ftOf(+p.l)} ft` : '';
  if (c === 'C') {
    return `Channel traced from imagery (pilot), class C: the picture reads about ${ftOf(+p.f)} ft, but the pack's ` +
      `depths close it; not routed, a candidate in Channel review${km}`;
  }
  const b = String(p.b || '').split(',').filter(Boolean).map((k) => BACKED[k] || k);
  const src = c === 'A' && b.length ? `backed by ${b.join(', ')}` : 'satellite estimate only';
  return `Channel traced from imagery (pilot), class ${c}: the pack's depths join along it at ${ftOf(+p.s)} ft or ` +
    `more${line}; ${src}${km}`;
}

function ensureLayers() {
  const map = ctx.map;
  if (!map.getStyle()) return false;
  try {
    if (!map.getSource(SRC)) map.addSource(SRC, { type: 'geojson', data: S.data || EMPTY });
  } catch (e) { return false; }
  const before = labelBand(map);
  const meta = { 'gisnav:group': 'channelnet' };
  const width = ['interpolate', ['linear'], ['zoom'], 8, 1.2, 12, 2.2, 16, 4];
  const add = (l) => { if (!map.getLayer(l.id)) map.addLayer({ ...l, source: SRC, metadata: meta }, before ? before.id : undefined); };
  add({ id: LAYERS[0], type: 'line', filter: ['!=', ['get', 'c'], 'C'], layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': ['match', ['get', 'c'], 'A', COLOR.A, COLOR.B], 'line-opacity': 0.9, 'line-width': width } });
  add({ id: LAYERS[1], type: 'line', filter: ['==', ['get', 'c'], 'C'], layout: { 'line-join': 'round' },
        paint: { 'line-color': COLOR.C, 'line-opacity': 0.95, 'line-width': width, 'line-dasharray': [2, 1.5] } });
  return true;
}

function apply() {
  const map = ctx.map;
  if (!ensureLayers()) return;
  const src = map.getSource(SRC);
  if (src) src.setData(S.on && S.data ? S.data : EMPTY);
  for (const id of LAYERS) if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', S.on ? 'visible' : 'none');
  if (ctx.raise) ctx.raise();                       // the route and tracks stay above the overlay
}

async function load() {
  if (S.data || !available()) return;
  const key = S.key;
  if (!S.loading) {
    S.loading = (async () => {
      const txt = await ctx.packText(ctx.manifest().routing.channelnet.file);
      return txt ? JSON.parse(txt) : null;
    })().finally(() => { S.loading = null; });
  }
  const d = await S.loading;
  if (key === S.key) S.data = d;
}

function ui() {
  const row = ctx.$('channelnet-row');
  if (!row) return;
  row.hidden = !available();
  ctx.$('channelnet').checked = S.on;
}

// After the pack's manifest is read (app.js loadPack): the switch's state for this pack, then the overlay.
export async function onPack(id, key) {
  S.packId = id; S.key = `${id}@${key}`; S.data = null; S.loading = null;
  S.on = available() && pref() !== 'false';
  ui();
  await ctx.setRouting(S.on, false);
  if (S.on) await load().catch((e) => ctx.status('Traced channels not loaded: ' + e.message, 6000));
  apply();
}

export async function setOn(on) {
  S.on = !!on && available();
  pref(String(S.on));
  ui();
  if (S.on) await load().catch((e) => ctx.status('Traced channels not loaded: ' + e.message, 6000));
  apply();
  await ctx.setRouting(S.on, true);
}

// c: {map, $, status, packText, manifest, raise, setRouting(on, reroute)}
export function init(c) {
  ctx = c;
  c.map.on('style.load', () => apply());
  const sw = c.$('channelnet');
  if (sw) sw.addEventListener('change', (e) => setOn(e.target.checked).catch((err) => c.status('Route: ' + err.message, 6000)));
}
