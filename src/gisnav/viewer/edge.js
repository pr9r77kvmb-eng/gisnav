// Soft outer edge for a pack's pictures (task #1292, docs/research/2026-12-29-imagery-edge.md). The Bahamas pictures
// reach 800 m past the 18 m line (decision 0045), where the water in them is nearly black: a black rim against the pale
// map, and a black disc round every lone shallow cell of the depth model. With Imagery on:
// - one small raster (gisnav.imagery.edge, 0.5 MB, part of this app, so no pack changes) lies right above the pictures
//   and below every line, figure and mark. It is clear where the picture shows seabed, reef, rock or whitewater, and the
//   colour of deep water where it shows only dark water;
// - the deep water of the map takes that same colour. Charted water keeps its own colours down to 60 ft, so the new
//   colour never lies next to the 12-30 ft one it resembles.
// Colours and pictures only: depths, figures, routes and the pack's files are not touched.
export const EDGE_COLOR = '#c9dbeb';                          // COLOR in gisnav/imagery/edge.py (tests/test_edge.py)
export const EDGE_FILES = { bahamas: 'edge/bahamas.pmtiles' };   // pack id -> file beside this script, in the app shell
export const EDGE_ID = 'gisnav-imagery-edge';
export const DEEP_FT = 60;                                    // the pictures' own depth cap (18 m)
const BASE = 'imagery-s2';                                    // the picture the raster was made from
const DEPTH_FILLS = ['marine-depare', 'marine-drgare'];

// The archive in memory: the service worker answers a shell file whole, never a byte range.
class MemorySource {
  constructor(key, buf) { this.key = key; this.buf = buf; }
  getKey() { return this.key; }
  async getBytes(offset, length) { return { data: this.buf.slice(offset, offset + length) }; }
}

const loaded = new Map();   // pack id -> pmtiles:// URL
// The URL of the pack's edge raster, registered with the pmtiles protocol, or null (no such file, or it cannot be
// read: the pictures then look as before).
export async function load(packId, protocol, base = import.meta.url) {
  if (!Object.prototype.hasOwnProperty.call(EDGE_FILES, packId)) return null;
  if (loaded.has(packId)) return loaded.get(packId);
  try {
    const r = await fetch(new URL(EDGE_FILES[packId], base));
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const key = `gisnav-edge/${packId}`;
    protocol.add(new pmtiles.PMTiles(new MemorySource(key, await r.arrayBuffer())));
    loaded.set(packId, `pmtiles://${key}`);
    return loaded.get(packId);
  } catch (e) {
    console.warn('picture edge:', e.message);
    return null;
  }
}

// Adds the raster to a pack's style, in the group and at the order of its pictures and after them, so it is switched and
// stacked with them. True when added.
export function addTo(style, url) {
  const pic = style.layers.find((l) => l.id === BASE && l.type === 'raster');
  if (!url || !pic || style.sources[EDGE_ID]) return false;
  style.sources[EDGE_ID] = { type: 'raster', url, tileSize: 256 };
  style.layers.push({ id: EDGE_ID, type: 'raster', source: EDGE_ID, metadata: { ...(pic.metadata || {}) },
                      paint: { 'raster-opacity': 1, 'raster-fade-duration': 0 }, layout: { ...(pic.layout || {}) } });
  return true;
}

// The fill colours that differ while Imagery is on: {layer id: [off, on]}, read from the style as the pack has it.
export function deepFills(style) {
  const out = {};
  for (const l of style.layers) {
    const c = l.type === 'fill' && (l.paint || {})['fill-color'];
    if (!c) continue;
    if (l.id === 'coast-water') out[l.id] = [c, ['match', ['get', 'class'], 'deep', EDGE_COLOR, c]];
    if (DEPTH_FILLS.includes(l.id)) out[l.id] = [c, ['case', ['>=', ['coalesce', ['get', 'drval1_ft'], 0], DEEP_FT], EDGE_COLOR, c]];
  }
  return out;
}
