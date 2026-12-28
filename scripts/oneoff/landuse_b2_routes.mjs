// Routes of two packs against each other (#1176): the same random walks through the viewer's own route code.
// Run: [BOX=west,south,east,north] node scripts/oneoff/landuse_b2_routes.mjs OLD_trails.json NEW_trails.json [PAIRS]
import { readFileSync } from 'node:fs';
import * as RT from '../../src/gisnav/viewer/routing.js';
const [oldF, newF, n = 300] = process.argv.slice(2);
const G = [oldF, newF].map((f) => RT.makeGraph(JSON.parse(readFileSync(f))));
let seed = 1176;
const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
const box = (process.env.BOX || '-111.25,42.75,-109.25,45.15').split(',').map(Number), got = { same: 0, near: 0, longer: 0, shorter: 0, lost: 0, found: 0, none: 0 }, odd = [];
let k = 0;
while (k < +n) {
  const lon = box[0] + rnd() * (box[2] - box[0]), lat = box[1] + rnd() * (box[3] - box[1]);
  const p = [lon, lat], q = [lon + (rnd() - 0.5) * 0.25, lat + (rnd() - 0.5) * 0.2];
  if (!RT.snap(G[0], ...p, 1500) || !RT.snap(G[0], ...q, 1500)) continue;
  k++;
  const r = G.map((g) => { const a = RT.snap(g, ...p, 1500), b = RT.snap(g, ...q, 1500); const x = a && b && RT.route(g, a, b); return x ? x.dist_m : null; });
  const kind = r[0] === null ? (r[1] === null ? 'none' : 'found') : r[1] === null ? 'lost' : Math.abs(r[1] - r[0]) <= 5 ? 'same'
    : Math.abs(r[1] - r[0]) <= 0.01 * r[0] ? 'near' : r[1] > r[0] ? 'longer' : 'shorter';
  got[kind]++;
  if (!['same', 'near', 'none'].includes(kind)) odd.push([kind, p.map((v) => +v.toFixed(4)), q.map((v) => +v.toFixed(4)), r.map((v) => v && Math.round(v))]);
}
console.log(`${k} walks. same: within 5 m; near: within 1 %.`, got);
for (const o of odd) console.log(JSON.stringify(o));
