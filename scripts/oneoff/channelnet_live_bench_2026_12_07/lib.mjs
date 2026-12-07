import fs from 'node:fs';
import vm from 'node:vm';
const here = new URL('.', import.meta.url).pathname;
const src = fs.readFileSync(here + 'pmtiles.cjs.txt', 'utf8');
const ctx = { console, TextDecoder, TextEncoder, DecompressionStream, Response, Blob, ReadableStream, Uint8Array,
              ArrayBuffer, DataView, Promise, Math, Object, Error, setTimeout, fetch: undefined, Headers, AbortController, URL };
vm.createContext(ctx);
vm.runInContext(src + '\n;globalThis.__pm = pmtiles;', ctx);
export const pmtiles = ctx.__pm;
export const RASTER = process.env.RASTER || '/data/gisnav/packs/bahamas/routing/depth.pmtiles';
class DiskSource {
  constructor(path) { this.path = path; this.fd = fs.openSync(path, 'r'); }
  getKey() { return this.path; }
  async getBytes(offset, length) { const b = Buffer.alloc(length); fs.readSync(this.fd, b, 0, length, offset); return { data: b.buffer.slice(b.byteOffset, b.byteOffset + length) }; }
}
export async function openArchive(path = RASTER) { const p = new pmtiles.PMTiles(new DiskSource(path)); await p.getHeader(); return p; }
export function getter(arch) { return async (z, x, y) => { const r = await arch.getZxy(z, x, y); return r ? new Uint8Array(r.data) : null; }; }
