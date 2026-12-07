// node route.mjs <dft> lon,lat lon,lat [optJSON]  -> JSON summary; DUMP=file: coords, pieces and the fine cells each
// drawn piece crosses (WR.walk), for the slider checks (check.py). opt.connectors: path; opt.pilot: false = plane 0 only
import fs from 'node:fs';
import { openArchive, getter } from './lib.mjs';
const WR = await import('./waterrouting.mjs');
const [dftS, aS, bS, optS] = process.argv.slice(2);
const arch = await openArchive();
const dft = +dftS, a = aS.split(',').map(Number), b = bS.split(',').map(Number), opt = optS ? JSON.parse(optS) : {};
const depth = new WR.Depth(getter(arch));
if (opt.connectors) depth.connectors(getter(await openArchive(opt.connectors)));
if ('pilot' in opt) depth.pilot = opt.pilot;
const o = { ...opt }; delete o.connectors; delete o.pilot;
if (global.gc) global.gc();
let peak = process.memoryUsage().rss; const rss0 = peak;
const iv = setInterval(() => { const r = process.memoryUsage().rss; if (r > peak) peak = r; }, 20);
const t0 = performance.now();
const r = await WR.routeLeg(depth, a, b, dft, o);
const ms = performance.now() - t0; clearInterval(iv);
const out = { dft, found: !!r.coords, reason: r.reason ?? null, ms: Math.round(ms), km: r.coords ? +WR.lineKm(r.coords).toFixed(2) : 0,
  red_km: +(r.shallow_km ?? 0).toFixed(3), fallback: !!r.stats.fallback, conn: r.stats.conn ?? null,
  held_mb: r.stats.mem_peak ? +(r.stats.mem_peak / 1e6).toFixed(1) : null, rss_mb: Math.round((peak - rss0) / 1e6),
  cold_retry: !!r.stats.cold_retry, mem_limit: !!r.mem,
  sig: r.coords ? (await import('node:crypto')).createHash('sha1').update(JSON.stringify([r.coords, r.pieces])).digest('hex').slice(0, 12) : String(r.reason) };
if (process.env.DUMP) {
  const cell = ([lo, la]) => WR.globalCell(lo, la, WR.ZF);
  const pieces = (r.pieces || []).map((p) => {
    const cs = [], seen = new Set();
    for (let i = 1; i < p.coords.length; i++) WR.walk((x, y) => { const k = x * 4194304 + y; if (!seen.has(k)) { seen.add(k); cs.push([x, y]); } return true; }, cell(p.coords[i - 1]), cell(p.coords[i]));
    return { shallow: !!p.shallow, coords: p.coords, cells: cs };
  });
  fs.writeFileSync(process.env.DUMP, JSON.stringify({ ...out, coords: r.coords, pieces }));
}
console.log(JSON.stringify(out));
process.exit(0);
