// Route planning (owner item O5, option A): shortest paths over the pack's routing/trails.json
// (docs/pack-format.md section 1, built by gisnav.routing). Pure functions; the map UI is in plan.js.
//
// Cost = edge length x class factor, so a route keeps to trails and tracks and walks a road only when that is much
// shorter. A* with the straight-line distance x H_SCALE as heuristic. Edge lengths are UTM-plane metres
// (gisnav.routing) and the straight line is a haversine on a 6,371,008.8 m sphere, which is up to about 0.6 % longer
// than the UTM length of the same line (sphere against the ellipsoid meridian, 0.56 % at the equator, 0.4 % at
// lat 25; times the UTM scale factor, 0.9996 on the central meridian). H_SCALE = 0.99 keeps the heuristic below the
// cheapest possible cost (every class factor >= 1), so it never overestimates and A* stays exact; storing geodesic
// lengths instead would change the pack's trails.json and need every pack rebuilt.

export const COST = { trail: 1.0, track: 1.15, road: 1.5, connector: 1.0, major: 3.0 };
const R = 6371008.8;
export const H_SCALE = 0.99;
const CELL = 0.01;      // spatial grid for snapping, degrees

export function hav(lon1, lat1, lon2, lat2) {
  const r = Math.PI / 180;
  const a = Math.sin((lat2 - lat1) * r / 2) ** 2 +
    Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin((lon2 - lon1) * r / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(a)));
}

// Decode the file into typed arrays: node coordinates, per-edge vertex runs, CSR adjacency, snapping grid.
export function makeGraph(j) {
  const S = j.scale, E = j.edges, ne = E.u.length;
  const nn = j.nodes.length / 2;
  const nlon = new Float64Array(nn), nlat = new Float64Array(nn);
  for (let i = 0; i < nn; i++) { nlon[i] = j.nodes[2 * i] / S; nlat[i] = j.nodes[2 * i + 1] / S; }
  const off = new Uint32Array(ne + 1);
  for (let e = 0; e < ne; e++) off[e + 1] = off[e] + 1 + E.geom[e].length / 2;
  const nv = off[ne];
  const vx = new Float64Array(nv), vy = new Float64Array(nv), vz = new Float32Array(nv);
  const factor = new Float32Array(ne);
  const cf = j.classes.map((c) => COST[c] ?? 2);
  for (let e = 0; e < ne; e++) {
    const u = E.u[e], g = E.geom[e], el = E.ele[e];
    let x = j.nodes[2 * u], y = j.nodes[2 * u + 1], k = off[e];
    vx[k] = x / S; vy[k] = y / S; vz[k] = el[0] ?? NaN;
    for (let i = 0; i < g.length; i += 2) {
      x += g[i]; y += g[i + 1]; k += 1;
      vx[k] = x / S; vy[k] = y / S; vz[k] = el[i / 2 + 1] ?? NaN;
    }
    factor[e] = cf[E.cls[e]];
  }
  const deg = new Uint32Array(nn + 1);
  for (let e = 0; e < ne; e++) { deg[E.u[e] + 1]++; deg[E.v[e] + 1]++; }
  for (let i = 0; i < nn; i++) deg[i + 1] += deg[i];
  const adj = new Int32Array(2 * ne), fill = deg.slice(0, nn);
  for (let e = 0; e < ne; e++) { adj[fill[E.u[e]]++] = e; adj[fill[E.v[e]]++] = ~e; }   // ~e: walked v -> u
  const grid = new Map();
  for (let e = 0; e < ne; e++) {
    for (let k = off[e]; k < off[e + 1] - 1; k++) {
      const x0 = Math.floor(Math.min(vx[k], vx[k + 1]) / CELL), x1 = Math.floor(Math.max(vx[k], vx[k + 1]) / CELL);
      const y0 = Math.floor(Math.min(vy[k], vy[k + 1]) / CELL), y1 = Math.floor(Math.max(vy[k], vy[k + 1]) / CELL);
      for (let gx = x0; gx <= x1; gx++) for (let gy = y0; gy <= y1; gy++) {
        const key = gx * 100000 + gy;
        let a = grid.get(key);
        if (!a) grid.set(key, (a = []));
        a.push(k);
      }
    }
  }
  const segEdge = new Int32Array(nv);
  for (let e = 0; e < ne; e++) for (let k = off[e]; k < off[e + 1]; k++) segEdge[k] = e;
  return { nlon, nlat, off, vx, vy, vz, factor, deg, adj, grid, segEdge, E, names: j.names, classes: j.classes, nn, ne };
}

// Distance in metres along edge e from node u to vertex index k (k inside the edge's run), scaled to the stored
// length so partial and whole edges add up exactly.
function alongTo(g, e, k, t = 0) {
  let d = 0, tot = 0;
  for (let i = g.off[e]; i < g.off[e + 1] - 1; i++) {
    const s = hav(g.vx[i], g.vy[i], g.vx[i + 1], g.vy[i + 1]);
    if (i < k) d += s;
    if (i === k) d += t * s;
    tot += s;
  }
  return tot > 0 ? d * g.E.len[e] / tot : 0;
}

// Nearest point of the network to lon/lat within maxM metres, or null.
export function snap(g, lon, lat, maxM) {
  const cx = Math.floor(lon / CELL), cy = Math.floor(lat / CELL);
  const kx = Math.cos(lat * Math.PI / 180) * R * Math.PI / 180, ky = R * Math.PI / 180;
  const reach = Math.ceil(maxM / (CELL * kx)) + 1;
  let best = null, bd = maxM;
  const seen = new Set();
  for (let gx = cx - reach; gx <= cx + reach; gx++) for (let gy = cy - reach; gy <= cy + reach; gy++) {
    const a = g.grid.get(gx * 100000 + gy);
    if (!a) continue;
    for (const k of a) {
      if (seen.has(k)) continue;
      seen.add(k);
      const ax = (g.vx[k] - lon) * kx, ay = (g.vy[k] - lat) * ky;
      const bx = (g.vx[k + 1] - lon) * kx, by = (g.vy[k + 1] - lat) * ky;
      const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
      const t = L2 > 0 ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / L2)) : 0;
      const px = ax + t * dx, py = ay + t * dy, d = Math.hypot(px, py);
      if (d < bd) { bd = d; best = { k, t, d }; }
    }
  }
  if (!best) return null;
  const { k, t } = best, e = g.segEdge[k];
  const lo = g.vx[k] + t * (g.vx[k + 1] - g.vx[k]), la = g.vy[k] + t * (g.vy[k + 1] - g.vy[k]);
  const z0 = g.vz[k], z1 = g.vz[k + 1];
  return { edge: e, k, t, lon: lo, lat: la, ele: Number.isNaN(z0) ? z1 : Number.isNaN(z1) ? z0 : z0 + t * (z1 - z0),
           d: best.d, along: alongTo(g, e, k, t) };
}

class Heap {
  constructor() { this.k = []; this.v = []; }
  get size() { return this.k.length; }
  push(key, val) {
    const k = this.k, v = this.v;
    let i = k.length;
    k.push(key); v.push(val);
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (k[p] <= key) break;
      k[i] = k[p]; v[i] = v[p]; i = p;
    }
    k[i] = key; v[i] = val;
  }
  pop() {
    const k = this.k, v = this.v, top = v[0], lk = k.pop(), lv = v.pop();
    if (k.length) {
      let i = 0;
      for (;;) {
        let c = 2 * i + 1;
        if (c >= k.length) break;
        if (c + 1 < k.length && k[c + 1] < k[c]) c += 1;
        if (k[c] >= lk) break;
        k[i] = k[c]; v[i] = v[c]; i = c;
      }
      k[i] = lk; v[i] = lv;
    }
    return top;
  }
}

// Vertices of edge e from vertex index a to b (inclusive) in direction s (+1 or -1), as [lon, lat, ele]; none when b
// lies behind a. The direction is given, not read from a and b: an empty run (a snap point on the edge's first or
// last segment) once ran backwards and drew a spur along that segment and back.
function run(g, e, a, b, out, s) {
  for (let k = a; s > 0 ? k <= b : k >= b; k += s) out.push([g.vx[k], g.vy[k], g.vz[k]]);
}

// Shortest path between two snapped points. Returns {coords: [[lon, lat, ele]], dist_m, up_m, down_m, edges} or null
// when the points are on networks that do not connect.
export function route(g, a, b) {
  const E = g.E;
  const La = E.len[a.edge], Lb = E.len[b.edge];
  const fa = g.factor[a.edge], fb = g.factor[b.edge];
  const out = [];
  const pa = [a.lon, a.lat, a.ele], pb = [b.lon, b.lat, b.ele];
  // same edge: walk along it directly (may still be beaten through the network, checked below)
  let direct = Infinity;
  if (a.edge === b.edge) direct = Math.abs(a.along - b.along) * fa;
  const dist = new Float64Array(g.nn).fill(Infinity);
  const prev = new Int32Array(g.nn).fill(0);
  const done = new Uint8Array(g.nn);
  const h = (n) => H_SCALE * hav(g.nlon[n], g.nlat[n], b.lon, b.lat);
  const heap = new Heap();
  const start = [[E.u[a.edge], a.along * fa], [E.v[a.edge], (La - a.along) * fa]];
  // Which end of the snapped edge the route leaves (start) or enters (goal) by: its node, except on a loop edge
  // (u = v, a closed trail with one junction), where both ends are the same node and the cheaper end is taken.
  const aFromU = a.along * fa <= (La - a.along) * fa, bFromU = b.along * fb <= (Lb - b.along) * fb;
  const goal = new Map([[E.v[b.edge], (Lb - b.along) * fb], [E.u[b.edge], b.along * fb]]);
  if (E.u[b.edge] === E.v[b.edge]) goal.set(E.u[b.edge], Math.min(b.along, Lb - b.along) * fb);
  const viaU = (n, e, fromU) => (E.u[e] === E.v[e] ? fromU : n === E.u[e]);
  for (const [n, c] of start) {
    if (c < dist[n]) { dist[n] = c; prev[n] = 0; heap.push(c + h(n), n); }
  }
  let best = direct, bestNode = -1;
  while (heap.size) {
    const n = heap.pop();
    if (done[n]) continue;
    done[n] = 1;
    if (dist[n] + h(n) >= best) break;
    if (goal.has(n) && dist[n] + goal.get(n) < best) { best = dist[n] + goal.get(n); bestNode = n; }
    for (let i = g.deg[n]; i < g.deg[n + 1]; i++) {
      const x = g.adj[i], e = x >= 0 ? x : ~x, m = x >= 0 ? E.v[e] : E.u[e];
      const c = dist[n] + E.len[e] * g.factor[e];
      if (c < dist[m]) { dist[m] = c; prev[m] = x >= 0 ? e + 1 : -(e + 1); heap.push(c + h(m), m); }
    }
  }
  if (best === Infinity) return null;
  if (bestNode < 0) {   // along the shared edge
    out.push(pa);
    if (a.along <= b.along) run(g, a.edge, a.k + 1, b.k, out, 1);
    else run(g, a.edge, a.k, b.k + 1, out, -1);
    out.push(pb);
    return finish(out, Math.abs(a.along - b.along), [a.edge]);
  }
  // walk back from bestNode to a start node
  const chain = [];
  let n = bestNode;
  while (prev[n] !== 0) {
    const p = prev[n], e = Math.abs(p) - 1, fwd = p > 0;
    chain.push([e, fwd]);
    n = fwd ? E.u[e] : E.v[e];
  }
  chain.reverse();
  const startNode = n;
  // first partial edge: snap point -> startNode
  out.push(pa);
  const o = g.off;
  const sU = viaU(startNode, a.edge, aFromU);
  if (sU) run(g, a.edge, a.k, o[a.edge], out, -1); else run(g, a.edge, a.k + 1, o[a.edge + 1] - 1, out, 1);
  let m = sU ? a.along : La - a.along;
  for (const [e, fwd] of chain) {
    if (fwd) run(g, e, o[e] + 1, o[e + 1] - 1, out, 1); else run(g, e, o[e + 1] - 2, o[e], out, -1);
    m += E.len[e];
  }
  // last partial edge: bestNode -> snap point
  if (viaU(bestNode, b.edge, bFromU)) { run(g, b.edge, o[b.edge] + 1, b.k, out, 1); m += b.along; }
  else { run(g, b.edge, o[b.edge + 1] - 2, b.k + 1, out, -1); m += Lb - b.along; }
  out.push(pb);
  return finish(out, m, [a.edge, ...chain.map((c) => c[0]), b.edge]);
}

// Ascent and descent from the vertex elevations with a 2 m hysteresis (the pipeline uses the same rule).
export function updown(coords, hyst = 2) {
  let up = 0, down = 0, ref = null;
  for (const c of coords) {
    const z = c[2];
    if (z == null || Number.isNaN(z)) continue;
    if (ref == null) { ref = z; continue; }
    if (z - ref >= hyst) { up += z - ref; ref = z; } else if (ref - z >= hyst) { down += ref - z; ref = z; }
  }
  return { up, down };
}

function finish(coords, dist_m, edges) {
  const clean = [];
  for (const c of coords) {
    const p = clean[clean.length - 1];
    if (!p || p[0] !== c[0] || p[1] !== c[1]) clean.push(c);
  }
  const { up, down } = updown(clean);
  return { coords: clean, dist_m, up_m: up, down_m: down, edges };
}

// A leg the network cannot carry: a straight line (shown dashed, flagged off-trail).
export function straight(a, b) {
  return { coords: [[a.lon, a.lat, a.ele ?? NaN], [b.lon, b.lat, b.ele ?? NaN]], dist_m: hav(a.lon, a.lat, b.lon, b.lat),
           up_m: 0, down_m: 0, edges: [], offTrail: true };
}

// Names of the trails a leg follows, in order, without repeats (for the leg list).
export function legNames(g, leg) {
  const out = [];
  for (const e of leg.edges) {
    const i = g.E.name[e];
    const nm = i >= 0 ? g.names[i] : null;
    if (nm && out[out.length - 1] !== nm) out.push(nm);
  }
  return out;
}
