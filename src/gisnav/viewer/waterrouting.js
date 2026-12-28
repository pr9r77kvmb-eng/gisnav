// Water routing with a minimum charted depth (decision 0027; owner item O7). Pure functions over the pack's
// routing/depth.pmtiles (gisnav.waterroute): z14 fine cells (8.7 m at lat 25) and z11 coarse cells (deepest of 8 x 8).
// Tile = two 256 x 256 uint8 planes (depth, catzoc). Depth 0 blocked, 1-250 = ceil(charted ft x 3.048) dm,
// 251 deeper than 25 m, 255 no coverage. Open at slider d ft: v >= need(d) and v != 255.
// Search per leg: A* on the coarse level (optimistic corridor), then A* on the fine level inside the coarse path
// widened by 3 coarse cells; a corridor the fine level cannot cross is repaired (the coarse cells it proved
// unreachable are closed and the coarse search runs again), then widened in steps (9, 27); no full-window search.
// Distances (end point snap, clearance, channel band) are ground distances at the leg's latitude (latCells).
// Where the coarse level misleads (a wall or shoal thinner than a block, a flat of scattered deep cells), a capped
// flood fill on the fine level proves there is no route or finds that one exists (findPath, router review 2026-12-05).
// Cost (decision 0039): each cell costs its step length x (1 + depth term + clearance term): water within BAND dm of
// the slider minimum costs up to 1 + A, a cell next to a closed cell up to 1 + B (fading over R cells), so routes keep
// to channels, troughs and the middle of a passage. Smoothing keeps a shortcut only if it is clear of closed cells
// and costs no more than the path it replaces, so it never pulls the route back onto the shoal edge.
// No route at d (0027 amendment 1, owner 2026-12-01): the least-shallow route through any charted water (cells
// 1..need-1 cost K = 20 x their length on both levels, plus the 0039 clearance term), returned as pieces; pieces
// below d are shallow (drawn red).
// opt.legacy = true gives the 0027 search (length only, plain string-pulling, full-window fallback) for benches.
// Hard bottom (decision 0044; tiles of packs built with it carry a third plane, gisnav.bottom): a cell in Allen Coral
// Atlas Coral/Algae or Rock costs H more, its margin up to M cells fades from H, Rubble costs HR more; the term counts
// in full where the water is charted at most FULL dm deeper than the slider minimum and fades out at FADE dm deeper, so
// a deep cut over rock is not avoided. At a marked coral head (0064) both depths lie HEAD_EXTRA_FT deeper; the coarse
// level, which only picks the corridor, does not tell heads apart. The coarse level uses the Coral/Algae-or-Rock and Rubble shares of its 8 x 8
// cells. A pack without the plane routes exactly as before. What may be routed (the slider) does not change.
// Known channels (decision 0047; plane 4 of tiles near a channel, gisnav.channels): an open cell within CR fine cells
// of a channel cell but not in one costs (1 + C) x its 0039 / 0044 cost, fading to x 1 at 2 CR cells; the coarse
// level does the same by its blocks' distance to a block holding a channel cell. Every cost stays >= 1, so the
// heuristic is unchanged; channel cells are never opened or closed by it. A pack without the plane routes as before.
// Inside a channel cell (fine plane 0; coarse: a block holding one) the 0044 hard-bottom term is off (task
// owner-depth-over-satellite, decision 0050 amendment): every channel cell (charted, NCF, OSM, AIS track or owner line) is where boats go, and the
// coral atlas under it (east Andros: 5.8 km of the owner's 18 km line inside the reef) sent routes outside the reef.
// Coral and rock beside the channel still cost. opt.channels === false turns both off.
// Satellite depths (decision 0050, owner 2026-12-03: "The router should flag starting at 1.5ft from sat estimates and
// route up to 1ft tolerance"): a plane-1 code-7 cell holds the displayed estimate less 1.0 ft (gisnav.sdb.layers
// SAT_OPEN_MARGIN_FT), so it opens as any cell does; an open code-7 cell with v < (d + FLAG_FT) x 3.048 (estimate -
// 1.5 ft < d) is flagged: its fine cost carries + COST.f (a clearer path wins when one is close) and the leg returns
// the flagged stretches (thin, thin_km) for the thin-margin warning on the drawn route. What may be routed does not
// change.
// Satellite estimates outside the model's routable mask (decision 0051, owner 2026-12-04): plane-1 code 9 cells hold
// the estimate less 2.0 ft (gisnav.sdb.layers SAT_LOOSE_MARGIN_FT); an open code-9 cell is flagged where its routed
// depth is under the need + 1.5 ft, v < (d + LOOSE_FLAG_FT) x 3.048 (owner item 42, 2026-12-07: "Flag under need +
// 1.5 ft"; before, 0051 answer 2 flagged it at any depth).
// Memory (decision 0053): a leg may hold MEM_MAX bytes (tiles in the cache and search state, counted by Mem); a
// search keeps state for at most SEARCH_CELLS cells, in pages given out as it reaches them. A leg that would pass
// either ends with MEM_REASON (limit, mem), never with a path it did not finish. The search itself expands the cells
// of the search before 0053 in the same order (typed heap, ties by push order, Float32 costs), so every leg inside
// the ceiling comes out the same.
// Known-channel search (decision 0053, owner 2026-12-06): a leg whose open search ran out in both modes ("search
// limit reached") is searched once more on the coarse level inside the water round the pack's channel cells
// (findPath: coarseBand), so owner lines and charted channels that meet or come close chain into one route. The
// fine steps, the depth test and the red marking are those of every route.
// Connectors (decision 0054 PROPOSED, owner items 28 and 30, 2026-12-06): packs with routing/connectors.pmtiles
// (gisnav.connectors: trough paths traced from the pack's own depths, the least depth of each per coarse cell) give a
// leg whose open search at the slider ran out one more deep search, along the connectors at least as deep as the
// slider (connMask), before the least-shallow one. Nothing is opened by a connector; the fine search and its depth
// test decide. The phase is kept apart (what it loaded goes if it finds nothing), so a leg it does not find comes out
// as before. Least-shallow mode (pg-run #259): a diagonal step past a corner cell under the slider costs as a shallow
// step (astarSteps: cost.corner), so a deep pair of straight steps wins and nothing is drawn red over deep water.
// Channel network and reef side (decision 0055 amendment 2026-12-07, owner: "the router being built around
// motorboaters should stay inside the reef of Andros"): the imagery-traced pieces (connectors plane 1, pruned) are a
// routing plane with no switch; connectors plane 2 is a zone plane (gisnav.reef: ZONE_OUT outside the reef line,
// ZONE_FRONT the reef front inside it, ZONE_BANK a drying bank). A cell in a zone costs (1 + ZONE[...]) x its cost on
// both levels (the fine level reads its coarse cell's zone), so a route stays inside the reef where a way there is open
// at the slider and goes outside where none is; nothing opens or closes. opt.zones === false: off. Route marking:
// stretches on a traced piece open at the slider are not marked thin or loose (owner: "When our confidence level is
// high and inferred features are on the route should look cleaner"); red never changes.
// Unverified rocks (decision 0057; packs with routing/map-rocks.json, gisnav.maprocks): points of a military map where
// our depths show no rock. A caution, never a closure: a fine cell within ROCK.near m of one costs + ROCK.k, fading out at
// ROCK.fade m, so a line goes round where there is room and through where there is none; what may be routed does not
// change. rocks_near: how many the drawn line passes within ROCK.fade m. A pack without the file, or opt.rocks === false,
// routes exactly as before.
// Depth warnings (decision 0061; packs with routing/depth-warnings.json, gisnav.depthwarn): water where another source
// contradicts our satellite depths. An open cell there whose depth is inferred is treated as a thin-margin cell (+ cost.f,
// not twice; yellow dashes, on a traced piece too) and warn gives [{note, km}] per kind for the route panel. No depth
// changes and nothing opens or closes. A pack without the file, or opt.warnings === false, routes exactly as before.
// Preferred lines (decision 0069; packs with the manifest entry routing.prefer): where two owner lines join the same
// two places and the owner said which one to take. A route found by any search that passes within SNAP_M of both ends
// of the line takes the line between them (preferLines): one more fine search over the same open cells and costs in
// the line's own corridor. It is used only if it adds no red and at most PREFER.max of the length of the stretch it
// replaces. A leg between the two ends of the other line (`unless`) keeps the other line. opt.prefer === false: off.

export const ZF = 14, ZC = 11, T = 256, NODATA = 255, F = 1 << (ZF - ZC);
export const need = (dft) => Math.ceil(Math.round(dft * 3.048 * 1e6) / 1e6);
// 0050: satellite cells (plane-1 code CONF_SDB) hold estimate - SAT_OPEN_FT; flagged while estimate - SAT_FLAG_FT < d
export const CONF_SDB_LOOSE = 9;
export const CONF_SDB = 7, SAT_OPEN_FT = 1.0, SAT_FLAG_FT = 1.5, FLAG_FT = SAT_FLAG_FT - SAT_OPEN_FT;
// Route marking by plane-1 code: CATZOC C (4), D (5), U (6), GEBCO deep water (10, decision 0051) and bridged gaps (11,
// 0051 amendment 2026-12-28: a depth copied from the bank end, inferred, low confidence) draw the amber
// casing (0027 item 3); satellite estimates (7, 9) the orange inferred casing (0049 question B); 8 (owner) neither.
export const ZOC_LOW = 4, ZOC_AMBER_MAX = 6, CONF_GEBCO = 10, CONF_BRIDGE = 11;
export const zocLow = (z) => (z >= ZOC_LOW && z <= ZOC_AMBER_MAX) || z === CONF_GEBCO || z === CONF_BRIDGE;
// A code above 11 is one this viewer version does not know (a newer pack): treated as inferred, never as charted
// (critique 2026-12-05 finding 7).
export const KNOWN_MAX = CONF_BRIDGE;
export const inferredCode = (z) => z === CONF_SDB || z === CONF_SDB_LOOSE || z === CONF_BRIDGE || z > KNOWN_MAX;
export const flagMax = (dft) => (dft + FLAG_FT) * 3.048;     // an open code-7 cell with v < flagMax(d) is flagged
// owner item 42 (2026-12-07): an open code-9 cell with v (routed depth, estimate - 2 ft) < looseFlagMax(d) is flagged
export const LOOSE_FLAG_FT = 1.5;
export const looseFlagMax = (dft) => (dft + LOOSE_FLAG_FT) * 3.048;
const SQ2 = Math.SQRT2;

export function globalCell(lon, lat, z) {
  const n = T * 2 ** z;
  const s = Math.sin(lat * Math.PI / 180);
  return [Math.floor((lon + 180) / 360 * n), Math.floor((0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n)];
}

export function cellLonLat(gx, gy, z) {
  const n = T * 2 ** z;
  return [gx / n * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - 2 * gy / n))) * 180 / Math.PI];
}

// Tile cache over an async getter: getTile(z, x, y) -> Uint8Array(2 x 65536, or more planes) decompressed, or null.
export const HARD_NONE = 7;                        // fine bottom code of a cell with no hard bottom within 7 cells
export const CH_FAR = 255;                         // channel plane value of a tile without plane 4 (decision 0047)
// Bounded (critique 2026-12-05 finding 15: 437 tiles, 105 MB after eight legs): at most `cap` tiles are kept, least
// recently loaded first out. A leg pins the cache (pin / unpin around routeLeg), so no tile it has loaded is dropped
// while it runs, however many it needs; the cache is trimmed back to `cap` when the last running leg ends.
export const DEPTH_CAP = 150;
export class Depth {
  constructor(getTile, cap = DEPTH_CAP) { this.pl = []; this.rl = this.rm = this.rkp = this.rt = this.wl = this.wkp = this.wt = null; this.wk = -1; this.rk = -1; this.get = getTile; this.cget = null; this.pilot = true; this.ck = -1; this.ct = null; this.cap = cap; this.pins = 0; this.c = new Map(); this.lk = -1; this.lt = null; this.bk = -1; this.bt = null; this.hk = -1; this.ht = null; this.zk = -1; this.zt = null; this.bytes = 0; this.tmax = 5 * T * T; }
  key(z, x, y) { return `${z}/${x}/${y}`; }
  // Connector tiles (decision 0054, the pack's routing/connectors.pmtiles, gisnav.connectors): z11, one plane, the
  // least depth (dm) of the connector paths through each coarse cell, 0 = none. Held in the same cache under zoom 'c'
  // (counted, pinned and trimmed as the depth tiles). connectors(getter): the archive's getter, or null for none.
  // Imagery-traced pieces (decision 0055; a routing plane by the owner's word 2026-12-07): tiles they cross carry a
  // second plane, their strict level (dm: the slider level at which the pack's fine cells join along them), read as
  // more connectors (the fine search still tests every cell, so a route never runs under the slider unmarked) and by
  // the route marking (done(): onNet). There is no switch in the app since 2026-12-07; `pilot` = false (benches only)
  // reads plane 0 alone in the connector search. A third plane holds the zones (zn, gisnav.reef).
  connectors(getTile) { this.cget = getTile; for (const k of [...this.c.keys()]) if (k.startsWith('c/')) this.drop(k); this.ck = -1; this.ct = null; }
  // Unverified rocks: list [[lon, lat], ...], or a promise of it or of null (a leg waits for it: ready()).
  rocks(list) { this.rkp = Promise.resolve(list).then((l) => { this.rkp = null; this.setRocks(l); }, () => { this.rkp = null; }); return this.rkp; }
  setRocks(list) {
    this.rl = list && list.length ? list : null; this.rm = null; this.rk = -1; this.rt = null;
    if (!this.rl) return;
    this.rm = new Map();                              // fine tile -> Map(cell in it -> cost)
    const n = T * 2 ** ZF;
    for (const [lon, lat] of this.rl) {
      const s = Math.sin(lat * Math.PI / 180), m = cellM(lat), r = Math.ceil(ROCK.fade / m);
      const fx = (lon + 180) / 360 * n, fy = (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n, cx = Math.floor(fx), cy = Math.floor(fy);
      for (let y = cy - r; y <= cy + r; y++) for (let x = cx - r; x <= cx + r; x++) {
        const d = Math.hypot(x + 0.5 - fx, y + 0.5 - fy) * m;
        if (d >= ROCK.fade) continue;
        const c = ROCK.k * Math.min(1, (ROCK.fade - d) / (ROCK.fade - ROCK.near)), k = (x >> 8) * 16384 + (y >> 8), i = (y & 255) * T + (x & 255);
        let t = this.rm.get(k); if (!t) this.rm.set(k, t = new Map());
        if (!(t.get(i) >= c)) t.set(i, c);
      }
    }
  }
  // caution cost of fine cell (gx, gy), 0 away from every rock
  rock(gx, gy) {
    const k = (gx >> 8) * 16384 + (gy >> 8);
    if (k !== this.rk) { this.rk = k; this.rt = this.rm.get(k) ?? null; }
    return this.rt ? (this.rt.get((gy & 255) * T + (gx & 255)) ?? 0) : 0;
  }
  // Depth warnings: the parsed file {z, kinds: [{id, note, tiles: {"x/y": [start, length, ...]}}]}, or a promise of it or
  // of null (a leg waits for it). Tiles are unpacked when first read: bit k set in the cells of kind k.
  warnings(file) { this.wkp = Promise.resolve(file).then((d) => { this.wkp = null; this.setWarnings(d); }, () => { this.wkp = null; }); return this.wkp; }
  setWarnings(d) {
    this.wl = d && d.kinds && d.kinds.length && d.z <= ZF ? { s: ZF - d.z, kinds: d.kinds, m: new Map() } : null;
    this.wk = -1; this.wt = null;
  }
  // Preferred lines (0069): the manifest's list [{id, coords: [[lon, lat], ...], unless: [[lon, lat], [lon, lat]] | null}].
  prefer(list) { this.pl = (list || []).filter((l) => l && l.coords && l.coords.length > 1); }
  // kinds (bits) of the warning at fine cell (gx, gy), 0 without one
  warn(gx, gy) {
    const w = this.wl; if (!w) return 0;
    const x = gx >> w.s, y = gy >> w.s, k = (x >> 8) * 16384 + (y >> 8);
    if (k !== this.wk) {
      let t = w.m.get(k);
      if (t === undefined) {
        t = null;
        w.kinds.forEach(({ tiles }, b) => {
          const r = tiles[`${x >> 8}/${y >> 8}`]; if (!r) return;
          t ??= new Uint8Array(T * T);
          for (let i = 0; i < r.length; i += 2) for (let c = r[i], e = c + r[i + 1]; c < e; c++) t[c] |= 1 << b;
        });
        w.m.set(k, t);
      }
      this.wk = k; this.wt = t;
    }
    return this.wt ? this.wt[(y & 255) * T + (x & 255)] : 0;
  }
  // bytes: the tiles held (decision 0053: they count against a leg's memory ceiling); tmax: the largest tile seen
  // (a 5-plane tile until then), the estimate for a tile not loaded yet
  put(k, t) {
    const o = this.c.get(k); if (o) this.bytes -= o.length;
    this.c.delete(k); this.c.set(k, t);
    if (t) { this.bytes += t.length; if (t.length > this.tmax) this.tmax = t.length; }
  }
  async load(z, tiles) {
    await Promise.all(tiles.map(async ([x, y]) => {
      const k = this.key(z, x, y);
      if (this.c.has(k)) { this.put(k, this.c.get(k)); return; }   // most recent last
      const t = await (z === 'c' ? this.cget : this.get)(z === 'c' ? ZC : z, x, y);
      this.put(k, t);
    }));
    this.lk = -1; this.bk = -1; this.hk = -1; this.zk = -1; this.ck = -1;
    if (!this.pins) this.trim();
  }
  // tiles of `tiles` that are not held yet
  missing(z, tiles) { let n = 0; for (const [x, y] of tiles) if (!this.c.has(this.key(z, x, y))) n++; return n; }
  pin() { this.pins++; }
  unpin() { this.pins = Math.max(0, this.pins - 1); if (!this.pins) this.trim(); }
  drop(k) { const o = this.c.get(k); if (o) this.bytes -= o.length; this.c.delete(k); }
  // least recently loaded tiles out until at most `bytes` are held (between legs only: nothing pinned)
  trimBytes(bytes) {
    if (this.pins) return;
    for (const k of [...this.c.keys()]) { if (this.bytes <= bytes) break; this.drop(k); }
    this.lk = -1; this.bk = -1; this.hk = -1; this.zk = -1; this.ck = -1; this.lt = this.bt = this.ht = this.zt = this.ct = null;
  }
  trim() {
    if (this.c.size <= this.cap) return;
    for (const k of [...this.c.keys()]) { if (this.c.size <= this.cap) break; this.drop(k); }
    this.lk = -1; this.bk = -1; this.hk = -1; this.zk = -1; this.ck = -1; this.lt = this.bt = this.ht = this.zt = this.ct = null;
  }
  clear() { this.c.clear(); this.bytes = 0; this.lk = -1; this.bk = -1; this.hk = -1; this.zk = -1; this.ck = -1; this.lt = this.bt = this.ht = this.zt = this.ct = null; }
  // zone bits (gisnav.reef, connectors plane 2) at coarse cell (gx, gy): 0 where none or the tile is absent or not loaded
  zn(gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = tx * 16384 + ty;
    if (k !== this.ck) { this.ck = k; this.ct = this.c.get(`c/${tx}/${ty}`) ?? null; }
    const t = this.ct;
    return t && t.length >= 3 * T * T ? t[2 * T * T + (gy & 255) * T + (gx & 255)] : 0;
  }
  // traced-piece level (connectors plane 1) at coarse cell (gx, gy), 0 where none
  net(gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = tx * 16384 + ty;
    if (k !== this.ck) { this.ck = k; this.ct = this.c.get(`c/${tx}/${ty}`) ?? null; }
    const t = this.ct;
    return t && t.length >= 2 * T * T ? t[T * T + (gy & 255) * T + (gx & 255)] : 0;
  }
  // connector value at coarse cell (gx, gy): 0 where no connector runs or the tile is absent or not loaded
  cn(gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = tx * 16384 + ty;
    if (k !== this.ck) { this.ck = k; this.ct = this.c.get(`c/${tx}/${ty}`) ?? null; }
    const t = this.ct;
    if (!t) return 0;
    const i = (gy & 255) * T + (gx & 255), a = t[i];
    if (!this.pilot || t.length < 2 * T * T) return a;
    const b = t[T * T + i];
    return b > a ? b : a;
  }
  // value at global cell (gx, gy) of zoom z; NODATA when the tile is absent or not loaded. The last tile read is kept
  // (most reads fall in the tile of the previous one).
  v(z, gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = (tx * 16384 + ty) * 32 + z;
    if (k !== this.lk) { this.lk = k; this.lt = this.c.get(this.key(z, tx, ty)) ?? null; }
    const t = this.lt;
    return t ? t[(gy & 255) * T + (gx & 255)] : NODATA;
  }
  // Bottom plane (0044) at global cell (gx, gy): fine (z14) the cell code (bits 0-2 cells to the nearest Coral/Algae or
  // Rock cell, 0 in one, 7 none within 7; bit 3 Rubble; bit 4 Rock; bits 5-7: 1 + cells to the nearest marked coral head, 0 none), HARD_NONE where the tile has no plane; coarse
  // (z11) plane p = 2 (Coral/Algae-or-Rock cells of 64) or 3 (Rubble cells), 0 where absent.
  b(z, gx, gy, p = 2) {
    const tx = gx >> 8, ty = gy >> 8, k = (tx * 16384 + ty) * 32 + z;
    if (k !== this.bk) { this.bk = k; this.bt = this.c.get(this.key(z, tx, ty)) ?? null; }
    const t = this.bt, i = p * T * T + (gy & 255) * T + (gx & 255);
    return t && t.length > i ? t[i] : (z === ZF ? HARD_NONE : 0);
  }
  // Channel plane (0047) at global cell (gx, gy): fine, cells to the nearest channel cell (0 in one); coarse, coarse
  // cells to the nearest block holding one; CH_FAR where the tile has no plane.
  ch(z, gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = (tx * 16384 + ty) * 32 + z;
    if (k !== this.hk) { this.hk = k; this.ht = this.c.get(this.key(z, tx, ty)) ?? null; }
    const t = this.ht, i = 4 * T * T + (gy & 255) * T + (gx & 255);
    return t && t.length > i ? t[i] : CH_FAR;
  }
  // Plane-1 code of a loaded fine cell: 1-6 = CATZOC A1, A2, B, C, D, U; 7 satellite-derived (inferred) depth, inside
  // a wide chart band or where no chart covers (rasters merged before 0049 carry 4 or 5 there); 8 the owner's depth
  // (decision 0049); 0 none or not loaded
  zoc(gx, gy) {
    const tx = gx >> 8, ty = gy >> 8, k = tx * 16384 + ty;
    if (k !== this.zk) { this.zk = k; this.zt = this.c.get(this.key(ZF, tx, ty)) ?? null; }
    const t = this.zt;
    return t && t.length > T * T ? t[T * T + (gy & 255) * T + (gx & 255)] : 0;
  }
}

// Memory ceiling of one leg (decision 0053). MEM_MAX bytes hold everything a leg's search keeps at one time: the
// depth tiles held (Depth.bytes), the search state (SEARCH_BYTES a cell: g Float32, came Int32, cost Float32, state
// and closed Uint8), the heap, the corridor grid, the flood fill's labels and the clearance blocks. A step that
// would pass it stops the leg with a MemLimit error. routeLeg then searches the leg once more from an empty tile
// cache if tiles of earlier legs were held (never dropping tiles in mid-search: the flood fill, the clearance
// term and the edge tests read tiles the leg did not ask for), and else returns "leg too long for this device: add
// a point between" (limit and mem set), never a part route.
// SEARCH_CELLS: the most cells one search holds state for. A window or corridor with more cells is searched through
// a paged space (pagedWindowSpace, corridorSpace): state only for the 16 x 16 pages (corridor: 8 x 8 blocks) the
// search reaches, the same expansions in the same order, so the same path as a search over the whole space.
export const MEM_MAX = 200e6, SEARCH_CELLS = 6e6, SEARCH_BYTES = 14, PAGED_START = 1 << 20;
export const MEM_REASON = 'leg too long for this device: add a point between';
// PAGE_FROM (pg-run #259 efficiency review): a coarse window of more cells is searched through pages even under
// SEARCH_CELLS, so a long leg holds state for the cells its searches reach (Bimini - Andros Town: 74 MB of state for
// a 6 M-cell window); the search is the same (decision 0053: paged and flat expand the same cells in the same order).
export const PAGE_FROM = 1 << 20;
const memErr = () => Object.assign(new Error(MEM_REASON), { name: 'MemLimit' });
const abortErr = () => Object.assign(new Error('superseded'), { name: 'AbortError' });
export class Mem {
  constructor(depth, max = MEM_MAX, cells = SEARCH_CELLS) {
    this.depth = depth; this.max = max; this.cells = cells; this.peak = 0;
    this.n = 0; this.g = this.came = this.op = this.cc = null;      // the search arrays, kept from search to search
    this.closed = [0, 0]; this.heap = 0; this.cor = 0; this.pt = 0; this.flood = 0; this.clear = 0; this.band = 0;
  }
  bytes() {
    return (this.depth ? this.depth.bytes : 0) + this.n * (SEARCH_BYTES - 1) + this.closed[0] + this.closed[1]
      + this.heap + this.cor + this.pt + this.flood + this.clear + this.band;
  }
  // the search arrays go (a new search mode allocates what it needs; their contents never carry over)
  release() { this.g = this.came = this.op = this.cc = null; this.n = 0; this.closed = [0, 0]; this.heap = 0; }
  // more: bytes about to be taken
  check(more = 0) {
    const b = this.bytes() + more;
    if (b > this.max) { this.parts(more); throw memErr(); }
    if (b > this.peak) { this.peak = b; if (b > this.max / 2) this.parts(more); }
  }
  // what the bytes were at the peak (or at the step refused), MB, for the stats
  parts(more) {
    const M = (v) => Math.round(v / 1e5) / 10;
    this.at = { tiles: M(this.depth ? this.depth.bytes : 0), state: M(this.n * (SEARCH_BYTES - 1) + this.closed[0] + this.closed[1]),
      heap: M(this.heap), corridor: M(this.cor + this.pt), flood: M(this.flood), clearance: M(this.clear), band: M(this.band), more: M(more) };
  }
  // state arrays for a search over n cells (zeroed state; g, came and cost are valid only where the state says so)
  arrays(n) {
    if (n > this.n) {
      this.g = this.came = this.op = this.cc = null; this.n = 0;     // the old ones go before the new ones come
      this.check(n * (SEARCH_BYTES - 1) + n);
      this.g = new Float32Array(n); this.came = new Int32Array(n); this.op = new Uint8Array(n); this.cc = new Float32Array(n);
      this.n = n;
    } else this.op.fill(0, 0, n);
    this.closed = [this.closed[1], n]; this.heap = 0;
    this.check();
    return this;
  }
  // a paged search needs state for n cells (more than it has): longer arrays, contents kept, one array at a time
  grow(n) {
    const o = this.n;
    this.check((n - o) * SEARCH_BYTES + 4 * o);
    for (const k of ['g', 'came', 'op', 'cc']) { const a = new this[k].constructor(n); a.set(this[k].subarray(0, o)); this[k] = a; }
    this.n = n; this.closed[1] = n;
    this.check();
  }
}
// Load tiles under the leg's ceiling: tiles not held yet are counted at Depth.tmax before they load; a batch that
// may not fit by that estimate loads in parts of 16 tiles, each checked first, so the ceiling is never passed.
async function loadMem(depth, z, tiles, opt) {
  const mem = opt.mem;
  if (!mem) { await depth.load(z, tiles); return; }
  const fits = (ts) => mem.bytes() + depth.missing(z, ts) * depth.tmax <= mem.max;
  if (fits(tiles)) await depth.load(z, tiles);
  else {
    for (let i = 0; i < tiles.length; i += 16) {
      const part = tiles.slice(i, i + 16);
      mem.check(depth.missing(z, part) * depth.tmax);
      await depth.load(z, part);
      if (opt.cancelled && opt.cancelled()) throw abortErr();
    }
  }
  mem.check();
  if (opt.cancelled && opt.cancelled()) throw abortErr();
}

class Heap {   // binary min-heap of (key, id); equal keys leave in an order set by the pushes alone
  constructor(mem = null) { this.k = new Float64Array(4096); this.i = new Int32Array(4096); this.n = 0; this.mem = mem; }
  get size() { return this.n; }
  push(key, id) {
    let n = this.n++;
    if (n === this.k.length) {
      if (this.mem) { this.mem.heap = 12 * 2 * n; this.mem.check(12 * n); }
      const k2 = new Float64Array(2 * n), i2 = new Int32Array(2 * n); k2.set(this.k); i2.set(this.i); this.k = k2; this.i = i2;
    }
    const k = this.k, ii = this.i;
    while (n > 0) { const p = (n - 1) >> 1; if (k[p] <= key) break; k[n] = k[p]; ii[n] = ii[p]; n = p; }
    k[n] = key; ii[n] = id;
  }
  pop() {
    const k = this.k, ii = this.i, top = ii[0], m = --this.n, lk = k[m], li = ii[m];
    if (m) {
      let n = 0;
      for (;;) {
        let c = 2 * n + 1; if (c >= m) break;
        if (c + 1 < m && k[c + 1] < k[c]) c++;
        if (k[c] >= lk) break;
        k[n] = k[c]; ii[n] = ii[c]; n = c;
      }
      k[n] = lk; ii[n] = li;
    }
    return top;
  }
}

// Cell spaces for A*: N cells of state; idx(x, y) -> 0..N-1 or -1 (outside), xy(i) -> [x, y]; nb(i, J) writes the
// ids of the 8 neighbours of cell i (-1 outside; order: dy -1, 0, 1, dx -1, 0, 1 within) to J[0..7] and the cell's
// x, y to J[8], J[9]. A paged space gives state to a cell when it is first asked for; with none left it sets `full`
// and the search stops (astarSteps: mem).
const NDX = [-1, 0, 1, -1, 1, -1, 0, 1], NDY = [-1, -1, -1, 0, 0, 1, 1, 1];
export function windowSpace(x0, y0, w, h) {
  const idx = (x, y) => (x < x0 || y < y0 || x >= x0 + w || y >= y0 + h) ? -1 : (y - y0) * w + (x - x0);
  return { N: w * h, idx, xy: (i) => [x0 + i % w, y0 + ((i / w) | 0)],
    nb: (i, J) => {
      const X = i % w, Y = (i / w) | 0, x = x0 + X, y = y0 + Y;
      J[8] = x; J[9] = y;
      if (X > 0 && Y > 0 && X < w - 1 && Y < h - 1) {
        J[0] = i - w - 1; J[1] = i - w; J[2] = i - w + 1; J[3] = i - 1; J[4] = i + 1; J[5] = i + w - 1; J[6] = i + w; J[7] = i + w + 1;
      } else for (let k = 0; k < 8; k++) J[k] = idx(x + NDX[k], y + NDY[k]);
    } };
}

// The same window with state for at most maxCells cells, in 16 x 16 pages given out as the search reaches them
// (memory ~ the cells the search touches, not the window).
export function pagedWindowSpace(x0, y0, w, h, maxCells) {
  const bw = (w + 15) >> 4, bh = (h + 15) >> 4, cap = Math.max(1, Math.min(bw * bh, Math.floor(maxCells / 256)));
  const pt = new Int32Array(bw * bh).fill(-1), pg = new Int32Array(cap);       // block -> page, page -> block
  let np = 0;
  const sp = { N: cap * 256, paged: true, ps: 256, full: false, bytes: 4 * (bw * bh + cap), pages: () => np };
  const idx = sp.idx = (x, y) => {
    const X = x - x0, Y = y - y0;
    if (X < 0 || Y < 0 || X >= w || Y >= h) return -1;
    const b = (Y >> 4) * bw + (X >> 4); let p = pt[b];
    if (p < 0) { if (np === cap) { sp.full = true; return -1; } p = pt[b] = np; pg[np++] = b; }
    return (p << 8) | ((Y & 15) << 4) | (X & 15);
  };
  sp.xy = (i) => { const b = pg[i >> 8]; return [x0 + (b % bw) * 16 + (i & 15), y0 + ((b / bw) | 0) * 16 + ((i >> 4) & 15)]; };
  sp.nb = (i, J) => {
    const b = pg[i >> 8], u = i & 15, v = (i >> 4) & 15, X = (b % bw) * 16 + u, Y = ((b / bw) | 0) * 16 + v, x = x0 + X, y = y0 + Y;
    J[8] = x; J[9] = y;
    if (u > 0 && v > 0 && u < 15 && v < 15 && X < w - 1 && Y < h - 1) {
      J[0] = i - 17; J[1] = i - 16; J[2] = i - 15; J[3] = i - 1; J[4] = i + 1; J[5] = i + 15; J[6] = i + 16; J[7] = i + 17;
    } else for (let k = 0; k < 8; k++) J[k] = idx(x + NDX[k], y + NDY[k]);
  };
  return sp;
}

// Coarse cells within `widen` cells (a square) of a coarse path, as a grid over their bounding box:
// {mx, my, cw, ch, cid: Int32Array (-1 outside the corridor, -2 inside), count}.
export function corridorGrid(cp, widen) {
  let mx = Infinity, my = Infinity, Mx = -Infinity, My = -Infinity;
  for (const [x, y] of cp) { if (x < mx) mx = x; if (y < my) my = y; if (x > Mx) Mx = x; if (y > My) My = y; }
  mx -= widen; my -= widen; Mx += widen; My += widen;
  const cw = Mx - mx + 1, ch = My - my + 1, cid = new Int32Array(cw * ch).fill(-1);
  // squares round every path cell = the path cells spread along the rows, then along the columns
  const row = new Uint8Array(cw * ch), run = new Int32Array(Math.max(cw, ch) + 1);
  for (const [x, y] of cp) row[(y - my) * cw + (x - mx)] = 1;
  for (let y = 0; y < ch; y++) {                    // rows: a cell is set where a path cell lies within widen of it
    const o = y * cw; run[0] = 0;
    for (let x = 0; x < cw; x++) run[x + 1] = run[x] + row[o + x];
    for (let x = 0; x < cw; x++) row[o + x] = run[Math.min(cw, x + widen + 1)] - run[Math.max(0, x - widen)] > 0 ? 1 : 0;
  }
  let count = 0;
  for (let x = 0; x < cw; x++) {
    run[0] = 0;
    for (let y = 0; y < ch; y++) run[y + 1] = run[y] + row[y * cw + x];
    for (let y = 0; y < ch; y++) if (run[Math.min(ch, y + widen + 1)] - run[Math.max(0, y - widen)] > 0) { cid[y * cw + x] = -2; count++; }
  }
  return { mx, my, cw, ch, cid, count };
}

// Fine cells of a set of coarse cells only (a list [[X, Y], ...] or a corridorGrid): state for at most maxCells fine
// cells, in blocks of one coarse cell (8 x 8) given out as the search reaches them (memory ~ the blocks touched, not
// the corridor or its bounding box). block(X, Y): the block of a coarse cell, -1 if none was given out.
export function corridorSpace(coarse, maxCells = Infinity) {
  let G = coarse;
  if (Array.isArray(coarse)) {
    let mx = Infinity, my = Infinity, Mx = -Infinity, My = -Infinity;
    for (const [x, y] of coarse) { mx = Math.min(mx, x); my = Math.min(my, y); Mx = Math.max(Mx, x); My = Math.max(My, y); }
    const cw = Mx - mx + 1, ch = My - my + 1, cid = new Int32Array(cw * ch).fill(-1);
    let count = 0;
    for (const [x, y] of coarse) { const k = (y - my) * cw + (x - mx); if (cid[k] === -1) { cid[k] = -2; count++; } }
    G = { mx, my, cw, ch, cid, count };
  }
  const { mx, my, cw, ch, cid } = G, cap = Math.max(1, Math.min(G.count, Math.floor(maxCells / 64)));
  const at = new Int32Array(cap);                    // block -> grid cell
  let nb_ = 0;
  const sp = { N: cap * 64, paged: true, ps: 64, full: false, bytes: 4 * cap, pages: () => nb_, grid: G };
  const idx = sp.idx = (x, y) => {
    const X = (x >> 3) - mx, Y = (y >> 3) - my; if (X < 0 || Y < 0 || X >= cw || Y >= ch) return -1;
    const k = Y * cw + X; let c = cid[k];
    if (c < 0) { if (c === -1) return -1; if (nb_ === cap) { sp.full = true; return -1; } c = cid[k] = nb_; at[nb_++] = k; }
    return c * 64 + (y & 7) * 8 + (x & 7);
  };
  sp.has = (X, Y) => { X -= mx; Y -= my; return X >= 0 && Y >= 0 && X < cw && Y < ch && cid[Y * cw + X] !== -1; };
  sp.block = (X, Y) => { X -= mx; Y -= my; return X >= 0 && Y >= 0 && X < cw && Y < ch ? Math.max(-1, cid[Y * cw + X]) : -1; };
  sp.xy = (i) => { const k = at[i >> 6], r = i & 63; return [(mx + k % cw) * F + (r & 7), (my + ((k / cw) | 0)) * F + (r >> 3)]; };
  sp.nb = (i, J) => {
    const k = at[i >> 6], u = i & 7, v = (i >> 3) & 7, x = (mx + k % cw) * F + u, y = (my + ((k / cw) | 0)) * F + v;
    J[8] = x; J[9] = y;
    if (u > 0 && v > 0 && u < 7 && v < 7) {
      J[0] = i - 9; J[1] = i - 8; J[2] = i - 7; J[3] = i - 1; J[4] = i + 1; J[5] = i + 7; J[6] = i + 8; J[7] = i + 9;
    } else for (let n = 0; n < 8; n++) J[n] = idx(x + NDX[n], y + NDY[n]);
  };
  return sp;
}

// 8-connected A*, no corner cutting, octile heuristic, over a cell space. cost(x, y) >= 1 multiplies the step
// length into a cell (default 1; cached per cell). Returns {path: [[gx, gy]...] | null, exp, closed, capped, leak}:
// closed marks every expanded cell (a failed search that was not capped has expanded all it can reach); leak is set
// when the search met a cell outside the space for which out(x, y) is true (could be open), so a failed search with
// out given and no leak proves that s cannot reach t at all. mem: true when a paged space ran out of state (capped
// is set too; nothing is known).
export function astar(open, sp, s, t, maxExp = 2e6, cost = null, out = null) {
  const g = astarSteps(open, sp, s, t, maxExp, cost, out);
  for (;;) { const r = g.next(); if (r.done) return r.value; }
}

// The same search, giving the screen back every SLICE_MS (critique finding 15: a 2-3 s leg froze the page); opt.cancelled()
// true at a pause stops it with an AbortError (a newer route request superseded this one, finding 17; Undo, Clear or
// Stop in the planner). The pause is a timer task, so drawing, taps and other timers all get their turn (a
// message-channel pause starved the timers). opt.mem: the leg's Mem (state arrays and ceiling).
export const SLICE_MS = 50;
const pause = () => new Promise((r) => setTimeout(r, 0));
export async function astarAsync(opt, ...args) {
  if (opt.mem) { while (args.length < 7) args.push(undefined); args[7] = opt.mem; }
  const g = astarSteps(...args);
  let t0 = performance.now();
  for (;;) {
    const r = g.next();
    if (r.done) return r.value;
    if (performance.now() - t0 < SLICE_MS) continue;
    await pause();
    if (opt.cancelled && opt.cancelled()) throw abortErr();
    t0 = performance.now();
  }
}

// State of a cell (one byte): 1 open, 2 blocked (neither: not looked at yet), 4 reached (g and came hold values),
// 8 cost computed, 16 corner test done, 32 corner test passed (cost.corner). With it the arrays need no fill and can serve search after search (Mem.arrays).
// The order of the pushes is the 2026-12-05 router's (neighbours by dy, then dx), and g and the cell costs are held
// as Float32 as they were, so every search expands the same cells in the same order and returns the same path.
export function* astarSteps(open, sp, s, t, maxExp = 2e6, cost = null, out = null, mem = null) {
  // a paged space starts with state for PAGED_START cells (or what the leg's arrays already hold) and grows by
  // doubling, up to its N, as pages are given out
  const N = sp.N;
  let n = sp.paged ? Math.min(N, Math.max(mem ? mem.n : 0, PAGED_START)) : N, g, came, op, cc;
  if (mem) { mem.pt = sp.bytes ?? 0; mem.arrays(n); g = mem.g; came = mem.came; op = mem.op; cc = cost ? mem.cc : null; }
  else { g = new Float32Array(n); came = new Int32Array(n); op = new Uint8Array(n); cc = cost ? new Float32Array(n) : null; }
  let closed = new Uint8Array(n);
  const grow = () => {
    const o = n; n = Math.min(N, Math.max(2 * n, sp.pages() * sp.ps));
    if (mem) { mem.grow(n); g = mem.g; came = mem.came; op = mem.op; cc = cost ? mem.cc : null; }
    else {
      const big = (a) => { const b = new a.constructor(n); b.set(a.subarray(0, o)); return b; };
      g = big(g); came = big(came); op = big(op); if (cc) cc = big(cc);
    }
    const c2 = new Uint8Array(n); c2.set(closed); closed = c2;
  };
  const nb = sp.nb ?? ((i, J) => { const [x, y] = sp.xy(i); J[8] = x; J[9] = y; for (let k = 0; k < 8; k++) J[k] = sp.idx(x + NDX[k], y + NDY[k]); });
  let leak = false;
  const end = (x, y) => {
    const i = sp.idx(x, y); if (i < 0) return -1;
    if (i >= n) grow();
    if (!(op[i] & 3)) op[i] |= open(x, y) ? 1 : 2; return op[i] & 1 ? i : -1;
  };
  const si = end(s[0], s[1]), ti = si < 0 ? -1 : end(t[0], t[1]);
  if (sp.full) return { path: null, exp: 0, closed, capped: true, leak: true, mem: true };
  if (si < 0 || ti < 0) return { path: null, exp: 0, closed, capped: false, leak: true };
  const tx = t[0], ty = t[1];
  const hf = (x, y) => { const dx = Math.abs(x - tx), dy = Math.abs(y - ty); return Math.max(dx, dy) + (SQ2 - 1) * Math.min(dx, dy); };
  const heap = new Heap(mem); g[si] = 0; op[si] |= 4; heap.push(hf(s[0], s[1]), si);
  const J = new Int32Array(10), O = new Uint8Array(8);
  // cost.corner (least-shallow fine search, 2026-12-06): the deep test; a diagonal step past a corner cell that fails it
  // costs at least cost.cornerK (as a step into a shallow cell), so the search takes the two straight steps through
  // deep cells where they exist instead of a step that pieces() must draw red (pg-run #259: "red on deep")
  const cn = cost && cost.corner ? cost.corner : null, cK = cn ? cost.cornerK : 0;
  let exp = 0;
  while (heap.size) {
    const i = heap.pop();
    if (closed[i]) continue;
    if (i === ti) break;
    closed[i] = 1;
    if (++exp > maxExp) return { path: null, exp, closed, capped: true, leak: true };
    if (!(exp & 1023)) yield;
    nb(i, J);
    if (sp.paged && sp.pages() * sp.ps > n) grow();
    const x = J[8], y = J[9], gi = g[i];
    for (let k = 0; k < 8; k++) {
      const j = J[k];
      if (j < 0) { O[k] = 0; if (out && !leak && out(x + NDX[k], y + NDY[k])) leak = true; continue; }
      let o = op[j];
      if (!(o & 3)) { o |= open(x + NDX[k], y + NDY[k]) ? 1 : 2; op[j] = o; }
      O[k] = o & 1;
    }
    if (sp.full) return { path: null, exp, closed, capped: true, leak: true, mem: true };
    for (let k = 0; k < 8; k++) {
      if (!O[k]) continue;
      const diag = k === 0 || k === 2 || k === 5 || k === 7;
      if (diag && !(O[k < 3 ? 1 : 6] && O[k === 0 || k === 5 ? 3 : 4])) continue;
      const j = J[k]; if (closed[j]) continue;
      const nx = x + NDX[k], ny = y + NDY[k];
      let c = 1;
      if (cc) { if (!(op[j] & 8)) { cc[j] = cost(nx, ny); op[j] |= 8; } c = cc[j]; }
      if (cn && diag && c < cK) {                   // a diagonal past a corner cell under the slider costs as a shallow cell
        const ja = J[k < 3 ? 1 : 6], jb = J[k === 0 || k === 5 ? 3 : 4];
        if (!(op[ja] & 16)) op[ja] |= cn(x, ny) ? 48 : 16;
        if (!(op[jb] & 16)) op[jb] |= cn(nx, y) ? 48 : 16;
        if (!(op[ja] & op[jb] & 32)) c = cK;
      }
      const ng = gi + (diag ? SQ2 : 1) * c;
      if (!(op[j] & 4) || ng < g[j]) { g[j] = ng; op[j] |= 4; came[j] = i; heap.push(ng + hf(nx, ny), j); }
    }
  }
  if (si !== ti && !(op[ti] & 4)) return { path: null, exp, closed, capped: false, leak };
  const path = []; for (let i = ti; ; i = came[i]) { path.push(sp.xy(i)); if (i === si) break; }
  return { path: path.reverse(), exp, closed, capped: false, leak };
}

// Every cell a segment between cell centres touches (supercover; through a corner, both side cells), visited in order;
// stops and returns false as soon as visit(x, y) returns false.
export function walk(visit, a, b) {
  let x = a[0], y = a[1];
  const dx = Math.abs(b[0] - x), dy = Math.abs(b[1] - y), sx = Math.sign(b[0] - x), sy = Math.sign(b[1] - y);
  let ix = 0, iy = 0;
  if (!visit(x, y)) return false;
  while (ix < dx || iy < dy) {
    const d = (0.5 + ix) / dx - (0.5 + iy) / dy;   // which border the line crosses first
    if (dx && (dy === 0 || d < -1e-12)) { x += sx; ix++; }
    else if (dy && (dx === 0 || d > 1e-12)) { y += sy; iy++; }
    else {                                           // through a corner: both side cells must be open
      if (!visit(x + sx, y) || !visit(x, y + sy)) return false;
      x += sx; y += sy; ix++; iy++;
    }
    if (!visit(x, y)) return false;
  }
  return true;
}

// Every cell the segment touches is open -> true.
export const clear = (open, a, b) => walk(open, a, b);

// Cost of the straight segment a-b: its length (cells) x the mean cost of the cells it touches; Infinity if it
// touches a closed cell.
export function lineCost(open, cost, a, b) {
  let sum = 0, n = 0;
  if (!walk((x, y) => { if (!open(x, y)) return false; sum += cost(x, y); n++; return true; }, a, b)) return Infinity;
  return Math.hypot(b[0] - a[0], b[1] - a[1]) * sum / n;
}

// Greedy string-pulling: from each kept vertex, extend to the farthest later path cell still in clear view. Exponential
// then binary search on the path index (clear() is not monotone along the path, so the result is a good vertex, not
// always the farthest; every kept segment is tested with clear(), so it never crosses a closed cell).
// With cost (decision 0039): a shortcut i -> j is kept only if it also costs no more than the path cells it replaces
// (step length x cost of the cell entered, as A* counts), so smoothing keeps the depth and clearance the search chose.
export function stringPull(open, path, cost = null) {
  if (path.length < 3) return path.slice();
  const n = path.length;
  let ok = (i, j) => clear(open, path[i], path[j]);
  if (cost) {
    const P = new Float64Array(n);                 // path cost prefix
    for (let k = 1; k < n; k++) {
      const [x, y] = path[k], diag = x !== path[k - 1][0] && y !== path[k - 1][1];
      P[k] = P[k - 1] + (diag ? SQ2 : 1) * cost(x, y);
    }
    ok = (i, j) => j === i + 1 || lineCost(open, cost, path[i], path[j]) <= P[j] - P[i] + 1e-6;
  }
  const out = [path[0]]; let i = 0;
  while (i < n - 1) {
    let lo = i + 1, step = 1;
    while (lo + step < n && ok(i, lo + step)) { lo += step; step *= 2; }
    let hi = Math.min(lo + step, n - 1);
    while (hi > lo + 1) { const m = (lo + hi) >> 1; if (ok(i, m)) lo = m; else hi = m; }
    if (hi !== lo && ok(i, hi)) lo = hi;
    out.push(path[lo]); i = lo;
  }
  return out;
}

// Clearance (decision 0039): distance in cells from an open cell to the nearest closed one (adjacent 1, half steps), capped at
// r + 1 (r <= 7). Computed per 8 x 8 fine block with a 2-3 chamfer over the block and its 8 neighbours (24 x 24), from
// the loaded tiles (cells of tiles not loaded count as closed). ok(v) is the open test on a cell value.
export const CLEAR_BYTES = 340;
export class Clearance {
  constructor(depth, ok, r, mem = null) { this.depth = depth; this.ok = ok; this.r = Math.max(1, Math.min(7, r)); this.d = new Map(); this.m = new Map(); this.w = new Uint8Array(576); this.mem = mem; if (mem) mem.clear = 0; }
  // CLEAR_BYTES for each block kept (64 flags or distances and its map entry); checked every 1024 blocks
  count() { const mem = this.mem; if (mem) { mem.clear += CLEAR_BYTES; if (!((this.d.size + this.m.size) & 1023)) mem.check(); } }
  mask(bx, by) {                                   // 64 open flags of a block
    const k = bx * 4194304 + by;
    let a = this.m.get(k);
    if (a) return a;
    a = new Uint8Array(64);
    const t = this.depth.c.get(this.depth.key(ZF, bx >> 5, by >> 5));
    if (t) {
      const ox = (bx & 31) * 8, oy = (by & 31) * 8;
      for (let v = 0; v < 8; v++) for (let u = 0; u < 8; u++) a[v * 8 + u] = this.ok(t[(oy + v) * T + ox + u]) ? 1 : 0;
    }
    this.m.set(k, a); this.count();
    return a;
  }
  block(bx, by) {
    const k = bx * 4194304 + by;
    let o = this.d.get(k);
    if (o) return o;
    const cap = 2 * (this.r + 1), w = this.w;
    let any = false;
    for (let j = 0; j < 3; j++) for (let i = 0; i < 3; i++) {
      const a = this.mask(bx - 1 + i, by - 1 + j);
      for (let v = 0; v < 8; v++) for (let u = 0; u < 8; u++) {
        const c = a[v * 8 + u]; w[(j * 8 + v) * 24 + i * 8 + u] = c ? cap : 0; if (!c) any = true;
      }
    }
    o = new Uint8Array(64);
    if (!any) o.fill(cap);
    else {
      for (let y = 0; y < 24; y++) for (let x = 0; x < 24; x++) {
        const i = y * 24 + x; let m = w[i]; if (!m) continue;
        if (x > 0) m = Math.min(m, w[i - 1] + 2);
        if (y > 0) { m = Math.min(m, w[i - 24] + 2); if (x > 0) m = Math.min(m, w[i - 25] + 3); if (x < 23) m = Math.min(m, w[i - 23] + 3); }
        w[i] = m;
      }
      for (let y = 23; y >= 0; y--) for (let x = 23; x >= 0; x--) {
        const i = y * 24 + x; let m = w[i]; if (!m) continue;
        if (x < 23) m = Math.min(m, w[i + 1] + 2);
        if (y < 23) { m = Math.min(m, w[i + 24] + 2); if (x < 23) m = Math.min(m, w[i + 25] + 3); if (x > 0) m = Math.min(m, w[i + 23] + 3); }
        w[i] = m;
      }
      for (let v = 0; v < 8; v++) for (let u = 0; u < 8; u++) o[v * 8 + u] = Math.min(cap, w[(8 + v) * 24 + 8 + u]);
    }
    this.d.set(k, o); this.count();
    return o;
  }
  dist(x, y) { return this.block(x >> 3, y >> 3)[(y & 7) * 8 + (x & 7)] / 2; }
}

// Nearest open cell to c within r cells (straight-line distance, a disc), or null. Ring by ring, and on until no
// farther ring can hold a nearer cell (router review 2026-12-05: the first square ring with an open cell could
// give a cell up to 41 % farther than the nearest one).
export function nearest(open, c, r) {
  let best = null, bd = r * r + 1e-9;
  const see = (dx, dy) => { const d = dx * dx + dy * dy; if (d <= bd && (d < bd || !best) && open(c[0] + dx, c[1] + dy)) { bd = d; best = [c[0] + dx, c[1] + dy]; } };
  for (let k = 0; k <= r && k * k <= bd; k++) {
    if (!k) { see(0, 0); continue; }
    for (let i = -k; i <= k; i++) { see(i, -k); see(i, k); }
    for (let i = 1 - k; i < k; i++) { see(-k, i); see(k, i); }
  }
  return best;
}

// End point snap (router review 2026-12-05, Opus finding 6): the cell a leg starts or ends on for a tap on cell c.
// A tap on charted water (water(x, y)) stays in its own water body: the nearest open cell among those a boat can
// reach from the tap through charted water inside the disc of r cells (flood fill with the search's moves: 8
// neighbours, no corner cutting). The plain nearest open cell only for a tap on land or outside coverage. null:
// no such cell (the least-shallow search then starts from the tap's own water).
export function snap(open, water, c, r) {
  if (!water(c[0], c[1])) return nearest(open, c, r);
  if (open(c[0], c[1])) return c;
  const w = 2 * r + 1, seen = new Uint8Array(w * w), q = new Int32Array(w * w), r2 = r * r + 1e-9;
  const ok = (dx, dy) => dx * dx + dy * dy <= r2 && water(c[0] + dx, c[1] + dy);
  let h = 0, t = 0, best = null, bd = Infinity;
  seen[r * w + r] = 1; q[t++] = r * w + r;
  while (h < t) {
    const i = q[h++], dx = i % w - r, dy = ((i / w) | 0) - r;
    for (let ey = -1; ey <= 1; ey++) for (let ex = -1; ex <= 1; ex++) {
      if (!ex && !ey) continue;
      const nx = dx + ex, ny = dy + ey, j = (ny + r) * w + nx + r;
      if (Math.abs(nx) > r || Math.abs(ny) > r || seen[j] || !ok(nx, ny)) continue;
      if (ex && ey && !(ok(dx + ex, dy) && ok(dx, dy + ey))) continue;
      seen[j] = 1; q[t++] = j;
      const d = nx * nx + ny * ny;
      if (d < bd && open(c[0] + nx, c[1] + ny)) { bd = d; best = [c[0] + nx, c[1] + ny]; }
    }
  }
  return best;
}

// cells of the bounding box of a list of cells, `pad` cells wider on every side
const boxCells = (cells, pad) => {
  let mx = Infinity, my = Infinity, Mx = -Infinity, My = -Infinity;
  for (const [x, y] of cells) { if (x < mx) mx = x; if (y < my) my = y; if (x > Mx) Mx = x; if (y > My) My = y; }
  return (Mx - mx + 1 + 2 * pad) * (My - my + 1 + 2 * pad);
};
const tilesOf = (cells) => { const s = new Map(); for (const [x, y] of cells) s.set(`${x >> 8},${y >> 8}`, [x >> 8, y >> 8]); return [...s.values()]; };
export const K_SHALLOW = 20;
// Distances on the ground (router review 2026-12-05, Fable finding 9): a fine cell is 8.66 m at lat 25 and 6.33 m at
// lat 48.5, so cell counts shrink with latitude (the "500 m" snap was 380 m there). The end point snap is SNAP_M
// (520 m: the 60 cells it has always been at lat 25, so no leg there changes; the texts round it to 500 m);
// the clearance radius (COST.r) and the channel band (CHANNEL.cr) are cell counts at REF_LAT, where the decisions
// measured them (0039: 4 cells, about 35 m; 0047: 32 cells, about 280 m), scaled to the leg's latitude and rounded
// to whole cells (both planes count whole cells). Limits of the tile format: the clearance radius is at most 7
// cells (35 m up to lat 58) and the channel plane stops at CH_RANGE cells, so the band's fade ends there (at lat
// 48.5: full to 44 cells, 280 m; fading out at 64 cells, 405 m, not 560 m).
export const SNAP_M = 520, REF_LAT = 25, CH_RANGE = 64;
export const cellM = (lat) => 40075016.686 * Math.cos(lat * Math.PI / 180) / (T * 2 ** ZF);
export function latCells(lat, cm = COST) {
  const k = cellM(REF_LAT) / cellM(lat);
  return { sn: Math.max(1, Math.round(SNAP_M / cellM(lat))),
           r: Math.max(1, Math.min(7, Math.round((cm?.r ?? COST.r) * k))),
           cr: Math.max(1, Math.min(CH_RANGE, Math.round((cm?.cr ?? CHANNEL.cr) * k))) };
}

// Coarse window: bbox of the endpoints + pad coarse cells (48 = about 3.3 km).
function coarseWindow(fa, fb, pad) {
  const a = [fa[0] >> 3, fa[1] >> 3], b = [fb[0] >> 3, fb[1] >> 3];
  return { cx0: Math.min(a[0], b[0]) - pad, cy0: Math.min(a[1], b[1]) - pad,
           cw: Math.abs(a[0] - b[0]) + 2 * pad + 1, ch: Math.abs(a[1] - b[1]) + 2 * pad + 1 };
}

// Hard-bottom defaults (decision 0044 pilot): extra cost in Coral/Algae or Rock (h), fading over m margin cells, in
// Rubble (hr); full where the water is at most full dm deeper than the slider minimum, none from fade dm deeper.
// h = K_SHALLOW: coral or rock read near the slider depth costs as much again as water charted shallower than it
// (satellite depths over hard bottom read up to 1.7 m too deep at p90, decision 0032; heads are smaller than a cell).
// head: at a marked coral head (0064; margin included) full and fade lie this many feet deeper: the router asks 1 ft more
// water there before it takes the place for deep enough (owner, 2026-12-26: "just increase the clearance a bit, 1ft?").
export const HEAD_EXTRA_FT = 1;
export const HARD = { h: K_SHALLOW, hr: 4, m: 3, full: 20, fade: 40, head: HEAD_EXTRA_FT };

// Defaults (decision 0039 pilot, docs/water-routing-pilot.md): depth term A over BAND dm above the slider minimum,
// clearance term B fading over R cells, corridor repairs, widening steps.
// Channels (decision 0047 pilot): penalty c in the CHANNEL.cr fine cells around a channel (fading out at 2 cr).
export const CHANNEL = { c: 1, cr: 32 };
// Thin margin on satellite depths (decision 0050): + f on the fine cost of a flagged cell (about 1.2 -> 1.7 x its
// length), so a path through clearer water wins when it is up to about 40 % longer.
export const FLAG = { f: 0.5 };
// Zones (decision 0055 amendment 2026-12-07; gisnav.reef bits): extra cost outside the reef line (x 3: a way inside up
// to about three times as long wins), on the reef front inside it (x 2) and on a drying bank (x 5)
export const ZONE_OUT = 1, ZONE_BANK = 2, ZONE_FRONT = 4;
export const ZONE = { out: 2, front: 1, bank: 4 };
// Inside the reef first (0055 amendment, owner 2026-12-07: "the router being built around motorboaters should stay
// inside the reef"; verify #331 finding 1). Zone costs alone did not keep a route inside: where the lagoon is narrow
// the reef front and the water behind it cost alike, and the coarse search follows the straighter edge. So a deep
// route that runs more than INSIDE.min km on the reef front or outside the reef line, farther than INSIDE.end m from
// both its ends, is searched once more with those cells costing INSIDE.k x (but within INSIDE.end m of an end, where a
// leg leaves or reaches the reef: a harbour on the reef edge, a cut): the route then leaves the lagoon only where the
// lagoon is closed at the slider. Nothing is closed (closing them proved no route at 5 ft on the Morgan's Bluff ->
// Andros Town leg, whose lagoon shoals under 5 ft in places). The second route is taken when it runs at least
// INSIDE.min km less there and is no longer than INSIDE.max x the first. opt.inside === false: off.
export const INSIDE = { min: 0.2, end: 2000, max: 1.5, k: 20 };
export const COST = { a: 0.25, band: 10, b: 1, r: 4, ...HARD, ...CHANNEL, ...FLAG, zone: ZONE };
// Unverified rocks (0057): near = the source's stated position error; k = the rubble term of 0044 (HARD.hr), a fifth of a
// charted hazard's or shoal's weight; about half of the look's rocks show nothing on the imagery.
export const ROCK = { near: 25, fade: 50, k: 4 };
// preferred lines (0069): widen = the corridor, coarse cells each side of the line; max = the longest detour, x the
// stretch replaced; on = m from the line where the route counts as on it (the drawn line is pulled apart from the
// rest from there on); unless_m = how near the leg's ends lie to the ends of the other line for that trip to keep it
export const PREFER = { widen: 3, max: 1.1, on: 60, unless_m: 2000 };
export const REPAIRS = 4, REPAIRS_SHALLOW = 4, WIDEN_STEPS = [3, 9, 27];
// Expansion caps: fine search per corridor (0039); coarse search (decision 0047): COARSE_EXP on legs up to COARSE_KM
// straight-line km (Miami - Florida Bay needs about 600 k); beyond, in proportion to the leg's length, at most
// COARSE_EXP_MAX (2026-12-05: Bimini - Chub Cay, 134 km, needs about 615 k without the owner line and gets 784 k). Once
// a long leg's coarse search hits its cap, its later coarse searches in the same mode get COARSE_EXP_LONG (0039's
// 500 k). The deep search and the least-shallow search each count their own caps (router review 2026-12-05: a capped
// deep search left the least-shallow one 500 k, and a 124.5 km leg that needs 672 k found no route), so a hopeless
// long bank crossing costs two scaled searches more than with a flat 500 k (docs/bimini-chub-dog-leg.md).
// First search (owner item 26, 2026-12-06; decision 0047 note 2): each mode's first coarse search (first window,
// nothing closed) may run on to coarseCapFirst: + COARSE_EXP_KM per km beyond COARSE_KM, up to COARSE_EXP_FIRST
// (Bimini - Morgan's Bluff, 141 km, needs 1.11 M in each mode), never under coarseCap. Wider windows and repairs keep
// coarseCap, and a first search that ran past coarseCap and left its window without a path counts as capped. A search
// that finishes under coarseCap runs as before. A first search that finds a coarse path past coarseCap opens the fine
// steps (corridors, flood, repairs at coarseCap) that a capped mode skipped; on the bench that is where the extra time
// on long legs goes (no-route legs + 0.57 M coarse expansions at most there; the fine steps are not bounded by it).
export const FINE_EXP = 2e6, COARSE_EXP = 7e5, COARSE_EXP_LONG = 5e5, COARSE_KM = 120, COARSE_EXP_MAX = 2e6;
export const coarseCap = (km) => Math.min(COARSE_EXP_MAX, COARSE_EXP * Math.max(1, km / COARSE_KM));
export const COARSE_EXP_KM = 35e3, COARSE_EXP_FIRST = 1.4e6;
export const coarseCapFirst = (km, top = COARSE_EXP_FIRST) =>
  Math.max(coarseCap(km), Math.min(top, COARSE_EXP + COARSE_EXP_KM * Math.max(0, km - COARSE_KM)));
const LEGACY = { cost: null, repairs: 0, widenSteps: [3, 9, 27], window: true, pull: 'plain', coarseMaxExp: 5e5 };

// Fine tiles of a corridor grid's cells (ring = 1: and of their 8 neighbours, which the clearance term reads)
function gridTiles(G, ring) {
  const s = new Map(), { mx, my, cw, ch, cid } = G, add = (tx, ty) => { const k = tx * 16384 + ty; if (!s.has(k)) s.set(k, [tx, ty]); };
  for (let Y = 0; Y < ch; Y++) for (let X = 0; X < cw; X++) {
    if (cid[Y * cw + X] === -1) continue;
    const x = mx + X, y = my + Y, tx0 = (x - ring) >> 5, tx1 = (x + ring) >> 5, ty0 = (y - ring) >> 5, ty1 = (y + ring) >> 5;
    for (let ty = ty0; ty <= ty1; ty++) for (let tx = tx0; tx <= tx1; tx++) add(tx, ty);
  }
  return [...s.values()];
}

// Last resort on the fine level (router review 2026-12-05, fix batch B item 4): a flood fill from both end cells at
// once over the cells where okv(value) holds, with the search's own moves (8 neighbours, no corner cutting), the
// smaller side growing first. It needs no window: fine tiles are loaded as the water reaches them. It ends when
// - one side has no cell left to grow from: that side's whole water body is known and does not hold the other end,
//   so there is no route (proof: 1 = start side, 2 = end side);
// - the two sides touch (met): a route exists; cells lists the coarse cells either side reached;
// - cells flooded reach opt.floodCells or tiles loaded opt.floodTiles (capped): nothing is known.
// Cost: a byte per cell of each tile touched and no heap, so about a tenth of an A* expansion per cell.
export const FLOOD_CELLS = 2e6, FLOOD_TILES = 128;
async function flood(depth, okv, fa, fb, opt, st) {
  const t0 = performance.now(), cap = opt.floodCells ?? FLOOD_CELLS, maxTiles = opt.floodTiles ?? FLOOD_TILES;
  const recs = new Map(), mem = opt.mem ?? null;   // fine tile -> {t: depth plane or null, L: labels, tx, ty}
  if (mem) mem.flood = 0;
  let lk = -1, lr = null, loads = 0, met = false, proof = 0, capped = false, tslice = performance.now(), mx = [], my = [];
  const rec = (tx, ty) => {
    const k = tx * 16384 + ty; if (k === lk) return lr;
    let r = recs.get(k);
    if (!r) {
      const sk = depth.key(ZF, tx, ty);
      r = depth.c.has(sk) ? { t: depth.c.get(sk), L: new Uint8Array(T * T), tx, ty } : null;
      if (r) { recs.set(k, r); if (mem) { mem.flood += T * T; mem.check(); } }
    }
    lk = k; lr = r; return r;
  };
  // cell state: 1 / 2 flooded from the start / end, 3 closed, 4 open and not flooded yet, 5 in a tile not loaded
  const state = (x, y) => {
    const r = rec(x >> 8, y >> 8); if (!r) return 5;
    const i = (y & 255) * T + (x & 255); let c = r.L[i];
    if (!c) c = r.L[i] = okv(r.t ? r.t[i] : NODATA) ? 4 : 3;
    return c;
  };
  const need = new Map(), want = (x, y) => need.set((x >> 8) * 16384 + (y >> 8), [x >> 8, y >> 8]);
  const n = [0, 1, 1], fx = [null, [fa[0]], [fb[0]]], fy = [null, [fa[1]], [fb[1]]], px = [null, [], []], py = [null, [], []];
  if (state(fa[0], fa[1]) === 5 || state(fb[0], fb[1]) === 5) await loadMem(depth, ZF, tilesOf([fa, fb]), opt);
  lk = -1;
  if (fa[0] === fb[0] && fa[1] === fb[1]) met = true;
  else if (state(fa[0], fa[1]) !== 4 || state(fb[0], fb[1]) !== 4) capped = true;      // an end is not open: no claim
  else { rec(fa[0] >> 8, fa[1] >> 8).L[(fa[1] & 255) * T + (fa[0] & 255)] = 1; rec(fb[0] >> 8, fb[1] >> 8).L[(fb[1] & 255) * T + (fb[0] & 255)] = 2; }
  while (!met && !capped) {
    let load = false;
    for (let s = 1; s <= 2 && !proof; s++) if (!fx[s].length) { if (px[s].length) load = true; else proof = s; }
    if (proof) break;
    if (load) {                                    // a side waits at tiles not loaded: load them, grow from there again
      if (loads + need.size > maxTiles) { capped = true; break; }
      loads += need.size;
      await loadMem(depth, ZF, [...need.values()], opt);
      need.clear(); lk = -1;
      for (let s = 1; s <= 2; s++) { for (let i = 0; i < px[s].length; i++) { fx[s].push(px[s][i]); fy[s].push(py[s][i]); } px[s] = []; py[s] = []; }
    }
    const s = n[1] <= n[2] ? 1 : 2, o = 3 - s, X = fx[s], Y = fy[s], nx_ = [], ny_ = [];
    for (let q = 0; q < X.length && !met; q++) {
      const x = X[q], y = Y[q]; let wait = false;
      for (let ey = -1; ey <= 1 && !met; ey++) for (let ex = -1; ex <= 1; ex++) {
        if (!ex && !ey) continue;
        const nx = x + ex, ny = y + ey, c = state(nx, ny);
        if (c === 5) { wait = true; want(nx, ny); continue; }
        if (c === 3 || c === s) continue;
        if (ex && ey) {
          const a = state(nx, y), b = state(x, ny);
          if (a === 5 || b === 5) { wait = true; if (a === 5) want(nx, y); if (b === 5) want(x, ny); continue; }
          if (a === 3 || b === 3) continue;
        }
        if (c === o) { met = true; mx = [x, nx]; my = [y, ny]; break; }
        lr = rec(nx >> 8, ny >> 8); lr.L[(ny & 255) * T + (nx & 255)] = s;
        nx_.push(nx); ny_.push(ny); n[s]++;
      }
      if (wait) { px[s].push(x); py[s].push(y); }
    }
    fx[s] = nx_; fy[s] = ny_;
    if (n[1] + n[2] >= cap) capped = !met;
    if (performance.now() - tslice >= SLICE_MS) {
      await pause();
      if (opt.cancelled && opt.cancelled()) throw abortErr();
      tslice = performance.now();
    }
  }
  const out = { met, proof: met ? 0 : proof, capped: !met && !proof, cells: null };
  if (met) {                                       // coarse cells holding a flooded cell
    out.cells = [];
    for (const r of recs.values()) for (let by = 0; by < 32; by++) for (let bx = 0; bx < 32; bx++) {
      let any = false;
      for (let v = 0; v < 8 && !any; v++) { const o = (by * 8 + v) * T + bx * 8; for (let u = 0; u < 8; u++) { const c = r.L[o + u]; if (c === 1 || c === 2) { any = true; break; } } }
      if (any) out.cells.push([r.tx * 32 + bx, r.ty * 32 + by]);
    }
    // the two cells that met and their neighbours: a diagonal meeting needs its two side cells, which may lie in
    // blocks neither side has flooded yet (independent review 2026-12-06)
    for (let i = 0; i < mx.length; i++) for (let ey = -1; ey <= 1; ey++) for (let ex = -1; ex <= 1; ex++) out.cells.push([(mx[i] + ex) >> 3, (my[i] + ey) >> 3]);
  }
  if (mem) mem.flood = 0;                           // the labels go with this call
  st.flood = met ? 'met' : proof ? 'proof' : 'capped';
  st.flood_cells = (st.flood_cells ?? 0) + n[1] + n[2]; st.flood_tiles = (st.flood_tiles ?? 0) + loads;
  st.flood_ms = (st.flood_ms ?? 0) + performance.now() - t0;
  return out;
}

// One search mode (deep, or least-shallow) between two fine cells. m = {openC, openF, okv, costC, costF, floodFirst}
// (cost null = length only; okv: the open test on a cell value). Returns the path or null. Steps:
// 1. Coarse corridor: A* on the coarse level in the endpoints' window, then in one 4 x wider (a passage can leave the
//    first), then in the widest of 16 x and 8 x that holds at most COARSE_WIN_CELLS cells, capped at COARSE_EXP_WIDE
//    (a passage round a long spit or island; router review 2026-12-05). A coarse search that hit its cap is not
//    repeated in a wider window (the wider window has at least as many cells to expand before it reaches the same
//    cost). A coarse search that ended inside its window proves there is no route.
// 2. Fine A* inside the corridor widened by widenSteps[0] coarse cells, capped at opt.maxExp (2 M). A failed fine
//    search that never met a corridor edge cell that could be open (open, or in a tile not loaded) has proved there
//    is no route: stop (checked from the start, then from the end with a small cap).
// 3. Deep mode (m.floodFirst): the fine flood fill (flood(), once) settles what it can: no route at all (stop), or a
//    route exists (used in step 6).
// 4. Repairs: a failed fine search (not capped) has expanded every corridor cell it can reach. The first coarse path
//    cell it never reached and the unreached corridor cells around it are closed on the coarse level and the coarse
//    search runs again (up to `repairs` times, while the failed narrow searches total under maxExp / 4).
// 5. The first corridor widens in steps (9, 27 coarse cells); skipped when step 3 found that a route exists.
//    Least-shallow mode: the flood fill runs after the last step (its corridor steps find better routes than the
//    flood's shortest way, which does not weigh depth).
// 6. A route the flood fill found to exist: the shortest way through the flooded cells (length only, A* over the
//    coarse cells the flood reached) gives a corridor, and the usual fine search runs in it.
// st.proof is set ('coarse', 'start', 'end', 'flood') only when a search proved that no route exists; a null without
// it means the search gave up (a cap, the window's edge, the corridor steps), which routeLeg reports as a search
// limit. opt.flood === false, opt.window3 === false and opt.capSkip === false switch the 2026-12-06 steps off (tests).
export const COARSE_WIN_CELLS = 4e6, COARSE_EXP_WIDE = 3e5;
// Known-channel search: BAND_GAP coarse cells either side of a channel block (48 = 3.3 km at lat 25: owner lines
// whose ends are up to 6.6 km apart chain), BAND_END cells round each end point (200 = 13.8 km to reach a channel).
export const BAND_GAP = 48, BAND_END = 200;
// 1 for the coarse cells of window w the known-channel search may use: open cells within `gap` steps (8 neighbours,
// through open cells) of an open block holding a channel cell, and every cell within `end` cells of a or b.
export function bandMask(depth, w, open, a, b, gap, end) {
  const { cx0, cy0, cw, ch } = w, n = cw * ch, mask = new Uint8Array(n);
  let q = new Int32Array(n), h = 0, t = 0;
  for (let Y = 0; Y < ch; Y++) for (let X = 0; X < cw; X++) {
    if (depth.ch(ZC, cx0 + X, cy0 + Y) === 0 && open(cx0 + X, cy0 + Y)) { mask[Y * cw + X] = 1; q[t++] = Y * cw + X; }
  }
  for (let step = 0; step < gap && h < t; step++) {
    for (const e = t; h < e; h++) {
      const i = q[h], X = i % cw, Y = (i / cw) | 0;
      for (let k = 0; k < 8; k++) {
        const nx = X + NDX[k], ny = Y + NDY[k]; if (nx < 0 || ny < 0 || nx >= cw || ny >= ch) continue;
        const j = ny * cw + nx; if (mask[j]) continue;
        if (open(cx0 + nx, cy0 + ny)) { mask[j] = 1; q[t++] = j; } else mask[j] = 2;      // 2: looked at, closed
      }
    }
  }
  q = null;
  for (const [px, py] of [a, b]) {
    for (let dy = -end; dy <= end; dy++) for (let dx = -end; dx <= end; dx++) {
      const X = px - cx0 + dx, Y = py - cy0 + dy;
      if (X >= 0 && Y >= 0 && X < cw && Y < ch && dx * dx + dy * dy <= end * end) mask[Y * cw + X] = 1;
    }
  }
  return mask;
}
// Connector search (decision 0054, owner 2026-12-06: "it maps a 'road' network in troughs ... taking into account the
// draft limit set by the slider"): the coarse cells a connector of at least nd dm runs through, and every cell within
// `end` cells of a or b (the end connections). The connectors were traced from the pack's own depths (gisnav.connectors);
// a cell's value is the least depth its connector crosses there, so the slider filters them here and nothing is opened.
export const CONN_END = 100;
export function connMask(depth, w, nd, a, b, end) {
  const { cx0, cy0, cw, ch } = w, mask = new Uint8Array(cw * ch);
  for (let Y = 0; Y < ch; Y++) for (let X = 0; X < cw; X++) if (depth.cn(cx0 + X, cy0 + Y) >= nd) mask[Y * cw + X] = 1;
  for (const [px, py] of [a, b]) {
    for (let dy = -end; dy <= end; dy++) for (let dx = -end; dx <= end; dx++) {
      const X = px - cx0 + dx, Y = py - cy0 + dy;
      if (X >= 0 && Y >= 0 && X < cw && Y < ch && dx * dx + dy * dy <= end * end) mask[Y * cw + X] = 1;
    }
  }
  return mask;
}
async function findPath(depth, fa, fb, m, opt, st) {
  const PAD = opt.pad ?? 48, steps = opt.widenSteps ?? WIDEN_STEPS;
  const blocked = new Set(), bk = (x, y) => x * 4194304 + y;
  const openC = (x, y) => m.openC(x, y) && !blocked.has(bk(x, y));
  const A = [fa[0] >> 3, fa[1] >> 3], B = [fb[0] >> 3, fb[1] >> 3];
  let win = null, capped = 0;                       // caps hit by this search mode (router review 2026-12-05)
  const outC = (x, y) => !depth.c.has(depth.key(ZC, x >> 8, y >> 8)) || m.openC(x, y);
  const windows = () => {
    const ws = [coarseWindow(fa, fb, PAD), coarseWindow(fa, fb, 4 * PAD)];
    if (opt.legacy || opt.window3 === false) return ws;
    for (const k of [16, 8]) {
      const w = coarseWindow(fa, fb, k * PAD);
      if (w.cw * w.ch <= (opt.coarseWindowCells ?? COARSE_WIN_CELLS)) { ws.push({ ...w, wide: true }); break; }
    }
    return ws;
  };
  // Known-channel search (opt.bandOnly, set by routeLeg alone when the open search of a leg ran out, owner 2026-12-06): the
  // coarse search may use only the water within BAND_GAP coarse cells of a block holding a channel cell (reached
  // through open cells, so lines whose ends lie up to 2 x BAND_GAP apart join) and within BAND_END cells of the two
  // end points. That space is thin, so the search is cheap and follows the chain of known channels and owner lines;
  // the fine steps then run as always in the corridor of its path. It proves nothing when it fails.
  let bandW = null, bandM = null;
  const coarseBand = async () => {
    const t1 = performance.now(), lim = opt.mem ? opt.mem.cells : SEARCH_CELLS;
    if (!bandW) for (const k of [4, 1]) { const w = coarseWindow(fa, fb, k * PAD); if (w.cw * w.ch <= lim) { bandW = w; break; } }
    const w = bandW; if (!w) return null;
    if (!bandM) {
      const ct = []; for (let tx = w.cx0 >> 8; tx <= (w.cx0 + w.cw - 1) >> 8; tx++) for (let ty = w.cy0 >> 8; ty <= (w.cy0 + w.ch - 1) >> 8; ty++) ct.push([tx, ty]);
      await loadMem(depth, ZC, ct, opt);
      if (opt.bandOnly === 'conn' || m.zoned) await loadMem(depth, 'c', ct, opt);
      if (opt.mem) { opt.mem.band = 0; opt.mem.check(5 * w.cw * w.ch); }
      bandM = opt.bandOnly === 'conn' ? connMask(depth, w, m.nd, A, B, opt.connEnd ?? CONN_END)
        : bandMask(depth, w, m.openC, A, B, opt.bandGap ?? BAND_GAP, opt.bandEnd ?? BAND_END);
      if (opt.mem) opt.mem.band = w.cw * w.ch;
      if (opt.cancelled && opt.cancelled()) throw abortErr();
    }
    const mask = bandM, cap = opt.coarseMaxExp ?? COARSE_EXP;
    const big = !!opt.mem && w.cw * w.ch > (opt.pageFrom ?? PAGE_FROM);
    const c = await astarAsync(opt, (x, y) => mask[(y - w.cy0) * w.cw + (x - w.cx0)] === 1 && openC(x, y),
                               big ? pagedWindowSpace(w.cx0, w.cy0, w.cw, w.ch, opt.mem.cells) : windowSpace(w.cx0, w.cy0, w.cw, w.ch), A, B, cap, m.costC, null);
    if (c.mem) throw memErr();
    st.coarse_ms = (st.coarse_ms ?? 0) + performance.now() - t1; st.coarse_exp = (st.coarse_exp ?? 0) + c.exp;
    const sk = opt.bandOnly === 'conn' ? 'conn' : 'band';
    st[sk + '_exp'] = (st[sk + '_exp'] ?? 0) + c.exp; (st[sk + '_caps'] ??= []).push(cap);   // coarse_caps: the open search's
    if (c.path) win = w;
    return c.path;
  };
  const coarse = async () => {
    if (opt.bandOnly) return coarseBand();
    const ws = win ? [win] : windows();
    for (const w of ws) {
      const t1 = performance.now();
      const ct = []; for (let tx = w.cx0 >> 8; tx <= (w.cx0 + w.cw - 1) >> 8; tx++) for (let ty = w.cy0 >> 8; ty <= (w.cy0 + w.ch - 1) >> 8; ty++) ct.push([tx, ty]);
      await loadMem(depth, ZC, ct, opt);
      if (m.zoned) await loadMem(depth, 'c', ct, opt);    // zone plane (0055 amendment): read by the cost on both levels
      const base = capped ? (opt.coarseMaxExpAfter ?? opt.coarseMaxExp ?? COARSE_EXP) : (opt.coarseMaxExp ?? COARSE_EXP);
      // the mode's first search (first window, nothing closed) may run on to coarseMaxExpFirst (long legs, owner item 26)
      const first = !win && !capped && !blocked.size && w === ws[0];
      let cap = first ? Math.max(base, opt.coarseMaxExpFirst ?? base) : base;
      if (w.wide) cap = Math.min(cap, opt.coarseMaxExpWide ?? COARSE_EXP_WIDE);
      // a window with more cells than one search may hold state for is searched page by page (decision 0053); so is
      // one of more than PAGE_FROM cells (pg-run #259: state for the pages the search reaches, not the whole window;
      // the same expansions in the same order)
      const big = !!opt.mem && w.cw * w.ch > Math.min(opt.mem.cells, opt.pageFrom ?? PAGE_FROM);
      const spc = big ? pagedWindowSpace(w.cx0, w.cy0, w.cw, w.ch, opt.mem.cells) : windowSpace(w.cx0, w.cy0, w.cw, w.ch);
      const c = await astarAsync(opt, openC, spc, A, B, cap, m.costC, outC);
      if (big) st.paged = (st.paged ?? 0) + 1;
      if (c.mem) throw memErr();
      (st.coarse_caps ??= []).push(cap);
      // a first search that ran past the normal cap and left its window without a path counts as capped (no wider
      // window): with the normal cap it would have stopped there
      if (c.capped || (!c.path && c.leak && first && c.exp > base)) { capped++; st.coarse_capped = (st.coarse_capped ?? 0) + 1; c.capped = true; }
      st.coarse_ms = (st.coarse_ms ?? 0) + performance.now() - t1; st.coarse_exp = (st.coarse_exp ?? 0) + c.exp;
      if (c.path) { win = w; return c.path; }
      // the coarse level is the deepest of each block, so every fine route has a coarse one: a coarse search that
      // ended inside its window (no cap, no open or unloaded cell beyond the edge, nothing closed by a repair) has
      // proved there is no route, and a wider window cannot find one
      if (!c.capped && !c.leak && !blocked.size) { st.proof = 'coarse'; return null; }
      if (c.capped && !opt.legacy && opt.capSkip !== false) return null;
    }
    return null;
  };
  let cpath = await coarse();
  if (!cpath) return null;
  const cpath0 = cpath;
  const maxExp = opt.maxExp ?? FINE_EXP;
  let repairs = opt.repairs ?? REPAIRS, rbudget = maxExp / 4;   // fine expansions allowed for searches that end in repairs
  const out = opt.window ? null : (x, y) => !depth.c.has(depth.key(ZF, x >> 8, y >> 8)) || m.openF(x, y);
  // fine search inside cp widened by `widen` coarse cells
  const corridor = async (cp, widen, cost = m.costF) => {
    const t2 = performance.now();
    const mem = opt.mem ?? null;
    if (mem) { mem.cor = 0; mem.check(5 * boxCells(cp, widen)); }
    const G = corridorGrid(cp, widen);
    if (mem) mem.cor = 4 * G.cw * G.ch;
    await loadMem(depth, ZF, gridTiles(G, cost ? 1 : 0), opt);
    st.load2_ms = (st.load2_ms ?? 0) + performance.now() - t2;
    const t3 = performance.now();
    const sp = corridorSpace(G, mem ? mem.cells : Infinity);
    const r = await astarAsync(opt, m.openF, sp, fa, fb, maxExp, cost, out);
    st.fine_ms = (st.fine_ms ?? 0) + performance.now() - t3; st.fine_exp = (st.fine_exp ?? 0) + r.exp; st.corridor_cells = G.count * F * F;
    st.widen = widen;
    if (r.mem) throw memErr();
    return { r, sp };
  };
  let hit = null, flooded = !!opt.window || opt.flood === false || !m.okv;
  for (let si = 0; si < steps.length; si++) {
    if (si > 0 && hit) break;                       // a route is known to exist: its own corridor below, not a wider one
    const widen = steps[si];
    const { r, sp } = await corridor(cpath, widen);
    if (r.path) return r.path;
    if (out) {
      if (!r.leak) { st.proof = 'start'; return null; }
      const t6 = performance.now(), rb = await astarAsync(opt, m.openF, sp, fb, fa, 1e5, null, out);
      st.fine_ms += performance.now() - t6; st.fine_exp += rb.exp;
      if (rb.mem) throw memErr();
      if (!rb.path && !rb.capped && !rb.leak) { st.proof = 'end'; return null; }
    }
    if (!flooded && (m.floodFirst || si === steps.length - 1)) {
      flooded = true;
      const f = await flood(depth, m.okv, fa, fb, opt, st);
      if (f.proof) { st.proof = 'flood'; return null; }
      if (f.met) hit = f;
    }
    if (si === 0 && repairs > 0 && !r.capped && r.exp > 0 && (rbudget -= r.exp) > 0) {
      const reached = (X, Y) => { const c = sp.block(X, Y); if (c < 0) return false; for (let k = 0; k < 64; k++) if (r.closed[c * 64 + k]) return true; return false; };
      const kc = cpath.findIndex(([X, Y]) => !reached(X, Y));
      if (kc > 0) {
        const [X0, Y0] = cpath[kc], nb = blocked.size;
        for (let dy = -widen; dy <= widen; dy++) for (let dx = -widen; dx <= widen; dx++) {
          const X = X0 + dx, Y = Y0 + dy;
          if (sp.has(X, Y) && !reached(X, Y) && !(X === B[0] && Y === B[1])) blocked.add(bk(X, Y));
        }
        repairs--; st.repairs = (st.repairs ?? 0) + 1;
        const c2 = blocked.size > nb && cpath.some(([X, Y]) => blocked.has(bk(X, Y))) ? await coarse() : null;
        if (c2) { cpath = c2; si = -1; continue; }   // retry the narrow corridor on the repaired coarse path
      }
    }
    if (si === 0) cpath = cpath0;                   // repairs did not help: widen around the first corridor
  }
  if (hit) {
    // the shortest way through the cells the flood reached (length only; weighed by the zones where the flooded blocks
    // touch one, 0055 amendment: else the way round outside the reef is the shortest), then the usual search in its
    // corridor
    const t7 = performance.now();
    if (opt.mem) { opt.mem.cor = 0; opt.mem.check(4 * boxCells(hit.cells, 0)); opt.mem.cor = 4 * boxCells(hit.cells, 0); }
    const zc = m.zoneF && hit.cells.some(([X, Y]) => depth.zn(X, Y) !== 0) ? m.zoneF : null;
    if (zc) st.flood_zoned = true;
    const r2 = await astarAsync(opt, m.openF, corridorSpace(hit.cells, opt.mem ? opt.mem.cells : Infinity), fa, fb, Number.MAX_SAFE_INTEGER, zc);   // bounded by the flooded blocks
    if (r2.mem) throw memErr();
    st.flood_exp = r2.exp; st.flood_ms += performance.now() - t7;
    if (r2.path) {
      const cp = [];
      for (const [x, y] of r2.path) { const l = cp[cp.length - 1]; if (!l || l[0] !== x >> 3 || l[1] !== y >> 3) cp.push([x >> 3, y >> 3]); }
      const { r } = await corridor(cp, steps[0]);
      return r.path ?? r2.path;
    }
    return null;
  }
  if (!opt.window) return null;
  // 0027 last resort (legacy only): fine search over the endpoints' window (coarse window x 8), capped at 2 M
  // expansions and maxWindow cells (about 10 bytes per cell)
  const { cx0, cy0, cw, ch } = coarseWindow(fa, fb, PAD);
  const fx0 = cx0 * F, fy0 = cy0 * F, fw = cw * F, fh = ch * F;
  if (fw * fh > (opt.maxWindow ?? 16e6)) return null;
  const t5 = performance.now();
  const tl = []; for (let tx = fx0 >> 8; tx <= (fx0 + fw - 1) >> 8; tx++) for (let ty = fy0 >> 8; ty <= (fy0 + fh - 1) >> 8; ty++) tl.push([tx, ty]);
  await loadMem(depth, ZF, tl, opt);
  const r = await astarAsync(opt, m.openF, windowSpace(fx0, fy0, fw, fh), fa, fb, 2e6, m.costF);
  st.window_ms = (st.window_ms ?? 0) + performance.now() - t5; st.window_exp = (st.window_exp ?? 0) + r.exp; st.window_cells = fw * fh;
  return r.path;
}

// Distance (cells) from cell p to the polyline L (cells)
export function lineDist(L, p) {
  let b = Infinity;
  for (let i = 1; i < L.length; i++) {
    const ax = L[i - 1][0], ay = L[i - 1][1], dx = L[i][0] - ax, dy = L[i][1] - ay, q = dx * dx + dy * dy;
    const t = q ? Math.min(1, Math.max(0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / q)) : 0;
    b = Math.min(b, Math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy));
  }
  return b;
}
const stepKm = (path, i, j) => { let n = 0; for (let k = i + 1; k <= j; k++) n += path[k][0] !== path[k - 1][0] && path[k][1] !== path[k - 1][1] ? SQ2 : 1; return n; };

// Preferred lines (0069) on a found path. Returns the path, or a new one whose stretch between the ends of a line runs
// in the line's corridor; the new path then has .held = [[i, j, inside], ...]: its cells i..j are pulled apart from
// the rest, over cells where inside(x, y) only, so that smoothing cannot take the route back to the other line.
async function preferLines(depth, path, m, opt, st, legLL, nd) {
  const O = { ...PREFER, ...(opt.preferOpt ?? {}) };
  let out = path;
  for (const l of depth.pl) {
    const t0 = performance.now(), info = { id: l.id }, say = (used) => { info.used = used; info.ms = Math.round(performance.now() - t0); (st.prefer ??= []).push(info); };
    const nearLL = (p, q, r) => hav(p, q) <= r;
    if (l.unless) {
      const [u, v] = l.unless, [a, b] = legLL, r = l.unless_m ?? O.unless_m;
      if ((nearLL(a, u, r) && nearLL(b, v, r)) || (nearLL(a, v, r) && nearLL(b, u, r))) { say('unless'); continue; }
    }
    let L = l.coords.map(([x, y]) => globalCell(x, y, ZF));
    const cell = cellM(l.coords[0][1]), lim = SNAP_M / cell;
    // the path cells nearest to the two ends of the line
    const at = (c) => { let k = -1, bd = lim; for (let i = 0; i < out.length; i++) { const d = Math.hypot(out[i][0] - c[0], out[i][1] - c[1]); if (d <= bd) { bd = d; k = i; } } return k; };
    let i = at(L[0]), j = at(L[L.length - 1]);
    if (i < 0 || j < 0 || i === j) continue;                         // the route does not pass both ends
    if (i > j) { [i, j] = [j, i]; L = L.slice().reverse(); }
    if ((out.held ?? []).some(([a, b]) => i < b && j > a)) continue;   // the stretch of an earlier line
    let far = 0;
    for (let k = i; k <= j && far <= lim; k += 4) far = Math.max(far, lineDist(L, out[k]));
    if (far <= lim) { say('on it'); continue; }
    // the line's coarse cells, with the way to it from the route at both ends
    const cp = new Map(), G = [out[i], ...L, out[j]];
    for (let k = 1; k < G.length; k++) walk((x, y) => { cp.set((x >> 3) * 4194304 + (y >> 3), [x >> 3, y >> 3]); return true; }, G[k - 1], G[k]);
    const cells = [...cp.values()], mem = opt.mem ?? null;
    let r = null, grid = null;
    try {
      if (mem) { mem.release(); mem.cor = mem.pt = mem.flood = mem.band = 0; mem.check(5 * boxCells(cells, O.widen)); }
      grid = corridorGrid(cells, O.widen);
      if (mem) mem.cor = 4 * grid.cw * grid.ch;
      await loadMem(depth, ZF, gridTiles(grid, m.costF ? 1 : 0), opt);
      if (m.zoned) await loadMem(depth, 'c', tilesOf(cells), opt);
      r = await astarAsync(opt, m.openF, corridorSpace(grid, mem ? mem.cells : Infinity), out[i], out[j], opt.maxExp ?? FINE_EXP, m.costF, null);
      if (r.mem) throw memErr();
    } catch (e) {
      if (!e || e.name !== 'MemLimit') throw e;
      // tiles of earlier legs held: the leg once more from an empty cache (routeLeg), so it routes as it would cold
      if (opt.warm && depth.pins === 1) throw e;
      if (mem) { mem.release(); mem.cor = mem.pt = 0; }
      say('mem'); continue;
    }
    info.exp = r.exp;
    if (!r.path) { say('closed'); continue; }
    const red = (p, a, b) => { let n = 0; for (let k = a; k <= b; k++) if (depth.v(ZF, p[k][0], p[k][1]) < nd) n++; return n; };
    const was = stepKm(out, i, j), now = stepKm(r.path, 0, r.path.length - 1);
    info.was_km = was * cell / 1000; info.km = now * cell / 1000;
    if (now > O.max * was) { say('longer'); continue; }
    if (red(r.path, 0, r.path.length - 1) > red(out, i, j)) { say('red'); continue; }
    // held from where the route reaches the line to where it leaves it
    const on = O.on / cell, n = r.path.length;
    let a = 0, b = n - 1;
    while (a < n - 1 && lineDist(L, r.path[a]) > on) a++;
    while (b > a && lineDist(L, r.path[b]) > on) b--;
    if (a >= b) { a = 0; b = n - 1; }
    const inside = (x, y) => { const X = (x >> 3) - grid.mx, Y = (y >> 3) - grid.my; return X >= 0 && Y >= 0 && X < grid.cw && Y < grid.ch && grid.cid[Y * grid.cw + X] !== -1; };
    const d = n - 1 - (j - i), next = out.slice(0, i).concat(r.path, out.slice(j + 1));
    next.held = (out.held ?? []).map(([p, q, f]) => (p >= j ? [p + d, q + d, f] : [p, q, f])).concat([[i + a, i + b, inside]]).sort((p, q) => p[0] - q[0]);
    out = next; say('taken');
  }
  return out;
}

// Split a cell path into pieces by step: a step is deep when its segment crosses only cells >= need (clear(), so a
// diagonal past a shallow corner cell counts as shallow), else shallow. Each run of steps is pulled with its own open
// test (deep, or any charted water), so a deep piece never touches water below need. Pieces share their end cells.
// cost (optional): the search's cell cost, for the cost-aware pull (stringPull).
export function pieces(path, deep, water, cost = null) {
  const out = [], n = path.length;
  if (n < 2) return n ? [{ shallow: !deep(path[0][0], path[0][1]), cells: path.slice() }] : out;
  const sh = []; for (let k = 1; k < n; k++) sh.push(!clear(deep, path[k - 1], path[k]));
  let a = 0;
  while (a < sh.length) {
    let b = a; while (b + 1 < sh.length && sh[b + 1] === sh[a]) b++;
    out.push({ shallow: sh[a], cells: stringPull(sh[a] ? water : deep, path.slice(a, b + 2), cost) });
    a = b + 1;
  }
  return out;
}

// Length (km) of the drawn route over cells where at(x, y) holds (0044: Coral/Algae or Rock read shallower than the
// slider minimum + fade): each segment's length times the share of the cells it touches where it holds. 0 for packs
// without the bottom plane.
export function hardKm(ps, at) {
  let km = 0;
  for (const p of ps) for (let i = 1; i < p.cells.length; i++) {
    let n = 0, h = 0;
    walk((x, y) => { n++; if (at(x, y)) h++; return true; }, p.cells[i - 1], p.cells[i]);
    if (h) { const [a, b] = [cellLonLat(p.cells[i - 1][0] + 0.5, p.cells[i - 1][1] + 0.5, ZF), cellLonLat(p.cells[i][0] + 0.5, p.cells[i][1] + 0.5, ZF)]; km += lineKm([a, b]) * h / n; }
  }
  return km;
}

// How many of the rocks ([lon, lat]) lie within ROCK.fade m of the drawn pieces.
export function rocksNear(rocks, ps) {
  let w = 180, s = 90, e = -180, n = -90;
  for (const p of ps) for (const c of p.coords) { w = Math.min(w, c[0]); e = Math.max(e, c[0]); s = Math.min(s, c[1]); n = Math.max(n, c[1]); }
  const M = 111320, pad = ROCK.fade / 1e5 * 1.2;
  let k = 0;
  for (const [x, y] of rocks) {
    if (x < w - pad || x > e + pad || y < s - pad || y > n + pad) continue;
    const kx = M * Math.cos(y * Math.PI / 180);
    if (ps.some((p) => p.coords.some((c, i) => {
      const a = p.coords[Math.max(0, i - 1)], ax = (a[0] - x) * kx, ay = (a[1] - y) * M, dx = (c[0] - a[0]) * kx, dy = (c[1] - a[1]) * M;
      const l = dx * dx + dy * dy, t = l ? Math.min(1, Math.max(0, -(ax * dx + ay * dy) / l)) : 0;
      return Math.hypot(ax + t * dx, ay + t * dy) <= ROCK.fade;
    }))) k++;
  }
  return k;
}

// Shoalest cell value under the drawn route: the minimum of v(x, y) over every cell the drawn (pulled) segments touch,
// as hardKm and thinRuns walk them, not over the search path (a pulled shortcut can cross cells off that path).
// NODATA (255) for an empty route.
export function shoalestAlong(ps, v) { return shoalestCell(ps, v)[0]; }
// [value, x, y] of the shoalest cell under the drawn route (the first one met); [NODATA, null, null] when empty
export function shoalestCell(ps, v) {
  let m = NODATA, mx = null, my = null;
  const see = (x, y) => { const c = v(x, y); if (c < m) { m = c; mx = x; my = y; } return true; };
  for (const p of ps) {
    if (p.cells.length === 1) see(p.cells[0][0], p.cells[0][1]);
    for (let i = 1; i < p.cells.length; i++) walk(see, p.cells[i - 1], p.cells[i]);
  }
  return [m, mx, my];
}

// Flagged stretches of the drawn route (decision 0050): for each segment of the deep pieces, the runs of cells it
// touches where at(x, y) holds, as sub-segments [[lon, lat], [lon, lat]] (each cell covers its share of the segment),
// and their length in km. all = true: the shallow (red) pieces too (survey-quality and inferred marking, 0027 item 3,
// 0050 item 2).
export function thinRuns(ps, at, all = false) {
  const segs = [];
  let km = 0;
  const ll = (p) => cellLonLat(p[0] + 0.5, p[1] + 0.5, ZF);
  for (const p of ps) {
    if (p.shallow && !all) continue;
    for (let i = 1; i < p.cells.length; i++) {
      const a = p.cells[i - 1], b = p.cells[i], dx = b[0] - a[0], dy = b[1] - a[1], L2 = dx * dx + dy * dy;
      const h = L2 ? 0.5 / Math.sqrt(L2) : 0.5;
      let run = null;
      const flush = () => {
        if (!run) return;
        const t0 = Math.max(0, run[0] - h), t1 = Math.min(1, run[1] + h);
        const s = [ll([a[0] + dx * t0, a[1] + dy * t0]), ll([a[0] + dx * t1, a[1] + dy * t1])];
        segs.push(s); km += lineKm(s); run = null;
      };
      walk((x, y) => {
        const t = L2 ? Math.min(1, Math.max(0, ((x - a[0]) * dx + (y - a[1]) * dy) / L2)) : 0;
        if (at(x, y)) run = run ? [Math.min(run[0], t), Math.max(run[1], t)] : [t, t];
        else flush();
        return true;
      }, a, b);
      flush();
    }
  }
  return { segs, km };
}

const hav = (a, b) => { const r = Math.PI / 180, s = Math.sin((b[1] - a[1]) * r / 2) ** 2 + Math.cos(a[1] * r) * Math.cos(b[1] * r) * Math.sin((b[0] - a[0]) * r / 2) ** 2; return 2 * 6371008.8 * Math.asin(Math.sqrt(s)); };
export const lineKm = (c) => c.slice(1).reduce((s, p, i) => s + hav(c[i], p), 0) / 1000;

// One leg a -> b ([lon, lat]) at slider dft. Without a route, reason says why: "no passage ..." only when the search
// proved there is none (stats.proof); "search limit reached" (limit: true) when it gave up, and then a point between
// the two may find a route; "no ... water within 500 m of start / end" when an end point has no water to start from.
// Returns {coords | null, pieces: [{shallow, coords}], shallow_km, thin,
// thin_km (0050 flagged stretches; thin also holds the warned ones of 0061), warn ([{id, note, km}]), shoalest (cell value under the drawn line), zoc / zoc_km and inf / inf_km (amber
// and inferred stretches as sub-segments, km), reason, stats}. opt.fallback === false skips the least-shallow route (option A
// only). opt.cost = {a, band, b, r, ...} overrides COST (null: length only); opt.flag === false drops the 0050 thin-
// margin cost; opt.legacy = true is the 0027 search.
// opt.cancelled: () => true when the request is stale (the search stops with an AbortError at its next pause).
// MEM_KEEP (pg-run #259 efficiency review): tiles of earlier legs a leg starts with, at most (least recently loaded
// out first). They count against its ceiling: with more held, a long leg ran over it and searched twice (once more
// from an empty cache, decision 0053), and the 783 km bench leg reached 251 of 256 MB (pg-run #246 finding 4).
export const MEM_KEEP = 40e6;
export async function routeLeg(depth, a, b, dft, opt = {}) {
  if (!depth.pins && opt.mem !== false && depth.bytes > (opt.memKeep ?? MEM_KEEP)) depth.trimBytes(opt.memKeep ?? MEM_KEEP);
  depth.pin();
  const st = {}, t0 = performance.now();
  // the leg's memory ceiling (decision 0053); opt.mem === false: none (benches of the old behaviour)
  const mem = opt.mem === false ? null : new Mem(depth, opt.memMax ?? MEM_MAX, opt.searchCells ?? SEARCH_CELLS);
  const held = depth.c.size;                       // tiles of earlier legs
  let st2 = st, mem2 = mem;
  try {
    try { return await routeLegPinned(depth, a, b, dft, { ...opt, mem, warm: !!held }, st, t0); }
    catch (e) {
      if (!e || e.name !== 'MemLimit') throw e;
      // over the ceiling with tiles of earlier legs held, and no other leg running: once more from an empty cache
      if (!held || depth.pins !== 1) throw e;
      depth.clear();
      mem.g = mem.came = mem.op = mem.cc = null; mem.n = 0;          // the first try's arrays go before the retry's come
      st2 = { cold_retry: true }; mem2 = new Mem(depth, mem.max, mem.cells);
      return await routeLegPinned(depth, a, b, dft, { ...opt, mem: mem2, warm: false }, st2, t0);
    }
  } catch (e) {
    if (!e || e.name !== 'MemLimit') throw e;
    st2.mem_limit = true; st2.total_ms = performance.now() - t0;
    return { coords: null, pieces: [], shallow_km: 0, reason: MEM_REASON, limit: true, mem: true, stats: st2 };
  } finally { if (mem2) { st2.mem_peak = Math.max(mem.peak, mem2.peak); st2.mem_at = (mem2.peak >= mem.peak ? mem2 : mem).at ?? null; st2.tile_bytes = depth.bytes; } depth.unpin(); }
}

async function routeLegPinned(depth, a, b, dft, opt, st, t0) {
  if (opt.legacy) opt = { ...LEGACY, ...opt };
  if (depth.rkp) await depth.rkp;
  if (depth.wkp) await depth.wkp;
  // every search: the path, then the owner's preferred lines on it (0069)
  const find = async (fs, ft, m, o, si) => {
    const p = await findPath(depth, fs, ft, m, o, si);
    return p && depth.pl.length && !o.legacy && o.prefer !== false ? preferLines(depth, p, m, o, si, [a, b], need(dft)) : p;
  };
  const nd = need(dft), K = opt.k ?? K_SHALLOW, cm = opt.cost === undefined ? COST : opt.cost;
  if (opt.coarseMaxExp === undefined) {
    const km = lineKm([a, b]);
    opt = { ...opt, coarseMaxExp: coarseCap(km), coarseMaxExpFirst: coarseCapFirst(km), coarseMaxExpAfter: km > COARSE_KM ? COARSE_EXP_LONG : undefined };
  }
  const vC = (x, y) => depth.v(ZC, x, y), vF = (x, y) => depth.v(ZF, x, y);
  const deepC = (x, y) => { const v = vC(x, y); return v !== NODATA && v >= nd; };
  const deepF = (x, y) => { const v = vF(x, y); return v !== NODATA && v >= nd; };
  const waterC = (x, y) => { const v = vC(x, y); return v !== NODATA && v >= 1; };
  const waterF = (x, y) => { const v = vF(x, y); return v !== NODATA && v >= 1; };
  const fa0 = globalCell(a[0], a[1], ZF), fb0 = globalCell(b[0], b[1], ZF);
  const LA = latCells(a[1], cm), LB = latCells(b[1], cm), LM = latCells((a[1] + b[1]) / 2, cm);
  st.snap_cells = [LA.sn, LB.sn]; st.clear_cells = LM.r; st.channel_cells = LM.cr;
  await loadMem(depth, ZF, tilesOf([[fa0, LA.sn], [fb0, LB.sn]].flatMap(([[x, y], n]) => [[x - n, y - n], [x + n, y - n], [x - n, y + n], [x + n, y + n]])), opt);
  st.load1_ms = performance.now() - t0;
  // cell costs (0039): depth term on both levels (coarse value = deepest of its block), clearance on the fine level
  const dterm = (v) => (v >= nd ? 1 + (cm ? cm.a * Math.min(1, Math.max(0, (nd + cm.band - v) / cm.band)) : 0) : K);
  // hard bottom (0044): weight by how close the water is to the slider minimum, then the class and margin term
  const H = cm && opt.hard !== false ? (cm.h ?? 0) : 0, HR = H ? (cm.hr ?? 0) : 0, M = cm?.m ?? 0;
  const hFull = cm?.full ?? HARD.full, hFade = Math.max(hFull + 1, cm?.fade ?? HARD.fade);
  const hw = (v) => (v < nd ? 1 : Math.min(1, Math.max(0, (nd + hFade - v) / (hFade - hFull))));
  const C = cm && opt.channels !== false ? (cm.c ?? 0) : 0, CR = LM.cr, CRC = Math.max(1, CR / F);
  const HX = (cm?.head ?? HARD.head) * 3.048, hNear = (d) => (d === 0 ? H : d <= M ? H * (M + 1 - d) / (M + 1) : 0);
  const hF = (x, y, v) => {
    const c = depth.b(ZF, x, y); if (c === HARD_NONE) return 0;
    if (C && depth.ch(ZF, x, y) === 0) return 0;      // in a known channel (0050 amendment)
    let h = hNear(c & 7); if (c & 8) h = Math.max(h, HR);
    const t = h ? h * hw(v) : 0, e = c >> 5, g = e ? hNear(e - 1) : 0;      // e: a marked coral head near (0064)
    return g ? Math.max(t, g * hw(v - HX)) : t;
  };
  // where the term applies (0044 item 3): coral or rock, shallower than the fade, and not in a known channel (as hF)
  const hardAt = (x, y) => (depth.b(ZF, x, y) & 7) === 0 && vF(x, y) < nd + hFade && !(C && depth.ch(ZF, x, y) === 0);
  const hC = (x, y, v) => {
    if (C && depth.ch(ZC, x, y) === 0) return 0;      // a block holding a channel cell (0050 amendment)
    const n = depth.b(ZC, x, y, 2), r = depth.b(ZC, x, y, 3); return n || r ? (H * n + HR * r) / 64 * hw(v) : 0;
  };
  // channels (0047): factor 1 + C x w, w = 1 within CR cells of a channel (0 in one), fading to 0 at 2 CR
  // (e: where the fade ends, 2 r or the plane's range)
  const chw = (d, r, e) => (d === 0 || d >= e ? 0 : Math.min(1, (e - d) / Math.max(e - r, 1e-9)));
  const CE = Math.min(2 * CR, CH_RANGE), CEC = Math.min(2 * CRC, CH_RANGE / F);
  const chF = C ? (x, y) => 1 + C * chw(depth.ch(ZF, x, y), CR, CE) : () => 1;
  const chC = C ? (x, y) => 1 + C * chw(depth.ch(ZC, x, y), CRC, CEC) : () => 1;
  // thin margin on satellite depths (0050): open, code 7, estimate - 1.5 ft < d; code 9 (item 42) and a bridged gap (11):
  // routed < d + 1.5 ft
  const fMax = flagMax(dft), f9Max = looseFlagMax(dft), FP = cm && opt.flag !== false ? (cm.f ?? 0) : 0;
  const flagged = (x, y) => {
    const v = vF(x, y);
    if (v === NODATA || v < nd) return false;
    const z = depth.zoc(x, y);
    return ((z === CONF_SDB_LOOSE || z === CONF_BRIDGE) && v < f9Max) || (z === CONF_SDB && v < fMax);
  };
  // depth warnings (0061): the kinds (bits) at an open cell whose depth is inferred; its cost is the thin margin's
  const WN = !!depth.wl && opt.warnings !== false;
  const warned = WN ? (x, y) => { const k = depth.warn(x, y); if (!k) return 0; const v = vF(x, y);
    return v !== NODATA && v >= nd && inferredCode(depth.zoc(x, y)) ? k : 0; } : () => 0;
  const fF = FP ? (x, y) => (flagged(x, y) || warned(x, y) ? FP : 0) : () => 0;
  const RK = !!(cm && depth.rm && opt.rocks !== false), rF = RK ? (x, y) => depth.rock(x, y) : () => 0;
  // zones (0055 amendment): factor by the coarse cell's bits, the largest that applies. They are a plane of the
  // connector file, so opt.connectors false (benches: the file off) leaves them off as well.
  const ZN = cm && opt.zones !== false && opt.connectors !== false && depth.cget ? (cm.zone ?? ZONE) : null;
  const ZT = new Float32Array(8).fill(1);
  if (ZN) for (let z = 1; z < 8; z++) ZT[z] = 1 + Math.max(z & ZONE_OUT ? ZN.out ?? 0 : 0, z & ZONE_FRONT ? ZN.front ?? 0 : 0, z & ZONE_BANK ? ZN.bank ?? 0 : 0);
  const zoned = !!ZN && ZT.some((v) => v > 1);
  // a cell under the slider (least-shallow mode, red) costs the dearest zone's factor wherever it is: a zone never
  // makes red water inside the reef cheaper than open water outside it (pg-run #332: Exumas legs took 0.5 km more red)
  // A known channel (plane 4: owner lines, charted channels, AIS tracks; 0047) is where boats go: no zone applies on it
  // (pg-run #332: the owner's Bimini - Chub Cay line runs outside the bank-wide reef zone in places).
  const ZMAX = Math.max(...ZT);
  const chanC = C ? (x, y) => depth.ch(ZC, x, y) === 0 : () => false, chanF = C ? (x, y) => depth.ch(ZF, x, y) === 0 : () => false;
  const zbC = (x, y) => (chanC(x, y) ? 0 : depth.zn(x, y) & 7), zbF = (x, y) => (chanF(x, y) ? 0 : depth.zn(x >> 3, y >> 3) & 7);
  const zC = (x, y) => (vC(x, y) < nd ? ZMAX : ZT[zbC(x, y)]), zF = (x, y) => (vF(x, y) < nd ? ZMAX : ZT[zbF(x, y)]);
  // inside the reef first (INSIDE): fine cells within INSIDE.end m of an end point; EDGE the zone bits it closes
  const IN = { ...INSIDE, ...(opt.insideOpt ?? {}) }, EDGE = IN.bits ?? (ZONE_OUT | ZONE_FRONT);
  const endF = Math.round(IN.end / cellM((a[1] + b[1]) / 2)), endF2 = endF * endF;
  const nearEnd = (x, y) => { const ax = x - fa0[0], ay = y - fa0[1], bx = x - fb0[0], by = y - fb0[1];
    return ax * ax + ay * ay <= endF2 || bx * bx + by * by <= endF2; };
  const nearEndC = (x, y) => nearEnd(x * F + 4, y * F + 4);
  const model = (okv) => {
    const mc = model0(okv);
    if (!zoned || !mc.costC) return mc;
    const c = mc.costC, f = mc.costF;
    return { zoned, zoneF: zF, costC: (x, y) => c(x, y) * zC(x, y), costF: (x, y) => f(x, y) * zF(x, y) };
  };
  const model0 = (okv) => {
    if (!cm) return { costC: null, costF: null };
    const clr = cm.b > 0 ? new Clearance(depth, okv, LM.r, opt.mem ?? null) : null, R = clr ? clr.r : 1;
    if (!H) return { costC: (x, y) => dterm(vC(x, y)) * chC(x, y),
                     costF: (x, y) => (dterm(vF(x, y)) + fF(x, y) + rF(x, y) + (clr ? cm.b * Math.max(0, (R + 1 - clr.dist(x, y)) / R) : 0)) * chF(x, y) };
    return { costC: (x, y) => { const v = vC(x, y); return (dterm(v) + hC(x, y, v)) * chC(x, y); },
             costF: (x, y) => { const v = vF(x, y); return (dterm(v) + hF(x, y, v) + fF(x, y) + rF(x, y) + (clr ? cm.b * Math.max(0, (R + 1 - clr.dist(x, y)) / R) : 0)) * chF(x, y); } };
  };
  let costF = null;
  // openF: the cells a straightened line may cross (deep mode; the inside search's cells for its route)
  const done = (path, shallowMode, openF = deepF) => {
    const t4 = performance.now(), pc = opt.pull === 'plain' ? null : costF;
    // held stretches (preferred lines, 0069) are pulled on their own, inside the line's corridor
    const cut = []; let from = 0;
    for (const [i, j, f] of path.held ?? []) { if (i > from) cut.push([from, i, null]); cut.push([i, j, f]); from = j; }
    if (!cut.length || from < path.length - 1) cut.push([from, path.length - 1, null]);
    const ps = cut.flatMap(([i, j, f]) => {
      const part = cut.length > 1 ? path.slice(i, j + 1) : path, both = (g) => (f ? (x, y) => f(x, y) && g(x, y) : g);
      return shallowMode ? pieces(part, both(deepF), both(waterF), pc) : [{ shallow: false, cells: stringPull(both(openF), part, pc) }];
    });
    st.pull_ms = performance.now() - t4; st.cells = path.length;
    const toLL = ([x, y]) => cellLonLat(x + 0.5, y + 0.5, ZF);
    const out = ps.map((p) => ({ shallow: p.shallow, coords: p.cells.map(toLL) }));
    const coords = [];
    for (const p of out) for (const c of p.coords) { const l = coords[coords.length - 1]; if (!l || l[0] !== c[0] || l[1] !== c[1]) coords.push(c); }
    st.vertices = coords.length; st.total_ms = performance.now() - t0;
    const shallow_km = out.filter((p) => p.shallow).reduce((s, p) => s + lineKm(p.coords), 0);
    // flagged stretches by cause (critique finding 10): code 7 with under 1.5 ft below the keel by the estimate
    // (thin7), code 9 with a routed depth under the need + 1.5 ft (loose: outside the model's checked range; item 42);
    // drawn alike (yellow dashes)
    const z7 = (x, y) => depth.zoc(x, y) === CONF_SDB, brg = (x, y) => depth.zoc(x, y) === CONF_BRIDGE;
    // on a traced piece open at the slider (0055 amendment): high confidence, not marked thin or loose
    const onNet = depth.cget ? (x, y) => depth.net(x >> 3, y >> 3) >= nd : () => false;
    const th7 = thinRuns(ps, (x, y) => flagged(x, y) && z7(x, y) && !onNet(x, y)),
          th9 = thinRuns(ps, (x, y) => flagged(x, y) && !z7(x, y) && !brg(x, y) && !onNet(x, y)),
          thB = thinRuns(ps, (x, y) => flagged(x, y) && brg(x, y));       // a bridged gap: no traced piece vouches for it
    // warned water (0061): the yellow dashes where they are not drawn already, and the km of each kind
    const wr = WN ? thinRuns(ps, (x, y) => warned(x, y) && !(flagged(x, y) && (brg(x, y) || !onNet(x, y)))) : { segs: [], km: 0 };
    const warn = !WN ? [] : depth.wl.kinds.map(({ id, note }, b) => ({ id, note, km: thinRuns(ps, (x, y) => warned(x, y) >> b & 1).km })).filter((w) => w.km > 0);
    const netR = thinRuns(ps, onNet, true), outR = thinRuns(ps, (x, y) => (depth.zn(x >> 3, y >> 3) & ZONE_OUT) !== 0, true);
    const bankR = thinRuns(ps, (x, y) => (depth.zn(x >> 3, y >> 3) & ZONE_BANK) !== 0, true);
    const edgeR = zoned ? thinRuns(ps, (x, y) => (zbF(x, y) & EDGE) !== 0 && !nearEnd(x, y), true) : { km: 0 };
    // survey quality (0027 item 3: CATZOC C, D, U and GEBCO, amber) and inferred depths (0049/0050: codes 7, 9,
    // orange), per run of cells the drawn line crosses; GEBCO (code 10) also on its own for the route note, and
    // bridged gaps (11: amber, inferred) on their own and not among the satellite depths
    const isInf = (x, y) => inferredCode(depth.zoc(x, y));
    const zr = thinRuns(ps, (x, y) => zocLow(depth.zoc(x, y)), true), ir = thinRuns(ps, (x, y) => isInf(x, y) && !brg(x, y), true);
    const gr = thinRuns(ps, (x, y) => depth.zoc(x, y) === CONF_GEBCO, true), br = thinRuns(ps, brg, true);
    // the red stretches over inferred (satellite, bridged) depths: their source is not the chart (critique finding 5)
    const sir = thinRuns(ps.filter((p) => p.shallow), (x, y) => vF(x, y) < nd && isInf(x, y), true);
    const [sh, sx, sy] = shoalestCell(ps, vF);
    return { coords, pieces: out, shallow_km, shallow_inf_km: sir.km, hard_km: hardKm(ps, hardAt), hard_max_dm: nd + hFade - 1,
             thin: th7.segs.concat(th9.segs, thB.segs, wr.segs), warn, thin_km: th7.km + th9.km + thB.km, bridge_thin_km: thB.km, thin7_km: th7.km, loose_km: th9.km,
             shoalest: sh, shoalest_code: sx == null ? null : depth.zoc(sx, sy), shoalest_at: sx == null ? null : toLL([sx, sy]),
             zoc: zr.segs, zoc_km: zr.km, gebco_km: gr.km, bridge_km: br.km, inf: ir.segs, inf_km: ir.km, net_km: netR.km,
             rocks_near: RK ? rocksNear(depth.rl, out) : 0, out_km: outR.km, bank_km: bankR.km, edge_km: edgeR.km, raw: path, stats: st };
  };
  // A: water at least d all the way
  const fa = snap(deepF, waterF, fa0, LA.sn), fb = snap(deepF, waterF, fb0, LB.sn);
  let reason, limit = false;                       // limit: no route found and none ruled out (router review 2026-12-05)
  let limA = false;
  const modeA = () => { const mc = model((v) => v !== NODATA && v >= nd); costF = mc.costF;
    return { openC: deepC, openF: deepF, okv: (v) => v !== NODATA && v >= nd, floodFirst: true, nd, ...mc }; };
  // the deep search again with the reef front and the water outside it closed but near the ends (INSIDE)
  const inside = async (r) => {
    if (!zoned || opt.inside === false || !(r.edge_km > IN.min)) return r;
    const t = performance.now(), first = { ...st }, info = { tried: true, first_km: lineKm(r.coords), first_edge_km: r.edge_km, exp: 0 };
    const okv = (v) => v !== NODATA && v >= nd;
    const run = async (m) => {
      if (opt.mem) { opt.mem.release(); opt.mem.cor = opt.mem.pt = opt.mem.flood = opt.mem.clear = opt.mem.band = 0; }
      const si = {};
      let p = null;
      try { p = await find(fa, fb, m, opt, si); }
      catch (e) { if (!e || e.name !== 'MemLimit') throw e; si.mem = true; }
      info.exp += (si.coarse_exp ?? 0) + (si.fine_exp ?? 0);
      if (si.mem) info.mem = true;
      return p;
    };
    // 1. the reef front and outside closed but near the ends (their tiles are loaded with the coarse window; past it
    //    a cell is open only near an end)
    let zk = -1, zh = false;
    const zoneOk = (X, Y) => { const k = (X >> 8) * 16384 + (Y >> 8); if (k !== zk) { zk = k; zh = depth.c.has(`c/${X >> 8}/${Y >> 8}`); }
      return zh && !(depth.zn(X, Y) & EDGE); };
    const mA = modeA(), oC = mA.openC, oF = mA.openF;
    const shut = { ...mA, openC: (x, y) => oC(x, y) && (zoneOk(x, y) || chanC(x, y) || nearEndC(x, y)),
                   openF: (x, y) => oF(x, y) && (zoneOk(x >> 3, y >> 3) || chanF(x, y) || nearEnd(x, y)), floodFirst: false };
    let p = await run({ ...shut, okv: null }), how = 'closed';           // okv null: no flood fill (it reads depths only)
    // 2. else those cells cost x IN.k (the route leaves the lagoon only where it is closed at the slider)
    if (!p) {
      const mc = model0(okv), ZI = ZT.map((v, z) => (z & EDGE ? Math.max(v, IN.k) : v));
      const zCi = (x, y) => { const z = zbC(x, y); return z & EDGE && !nearEndC(x, y) ? ZI[z] : ZT[z]; };
      const zFi = (x, y) => { const z = zbF(x, y); return z & EDGE && !nearEnd(x, y) ? ZI[z] : ZT[z]; };
      const m = { openC: deepC, openF: deepF, okv, floodFirst: true, nd, zoned: true, zoneF: zFi,
                  costC: (x, y) => mc.costC(x, y) * zCi(x, y), costF: (x, y) => mc.costF(x, y) * zFi(x, y) };
      costF = m.costF;
      p = await run(m); how = 'cost';
    }
    const back = () => { for (const k of Object.keys(st)) delete st[k]; Object.assign(st, first, { inside: info }); info.ms = Math.round(performance.now() - t); };
    if (!p) { info.found = false; back(); return r; }
    const ri = done(p, false), k = lineKm(ri.coords);
    Object.assign(info, { found: how, km: k, edge_km: ri.edge_km });
    if (k > IN.max * info.first_km) { info.longer = true; back(); return r; }
    if (!(ri.edge_km < r.edge_km - IN.min)) { info.same = true; back(); return r; }
    info.used = true; info.ms = Math.round(performance.now() - t); st.inside = info; st.inside_exp = info.exp;
    return ri;
  };
  if (fa && fb) {
    const p = await find(fa, fb, modeA(), opt, st);
    if (p) return inside(done(p, false));
    // zones make long legs that must run outside dearer to search (x 3 over most of the way): a zoned search that ran
    // out without proving anything is run once more without them, as before zones (pg-run #332: Staniel Cay ->
    // George Town at 3 ft). A route it finds goes outside where the zoned search found no way at all.
    if (zoned && !st.proof && opt.unzonedRetry !== false) {
      const t = performance.now(), first = { ...st };
      if (opt.mem) { opt.mem.release(); opt.mem.cor = opt.mem.pt = opt.mem.flood = opt.mem.clear = opt.mem.band = 0; }
      const okv = (v) => v !== NODATA && v >= nd, mc = model0(okv), si = {};
      costF = mc.costF;
      let p2 = null;
      try { p2 = await find(fa, fb, { openC: deepC, openF: deepF, okv, floodFirst: true, nd, ...mc }, opt, si); }
      catch (e) { if (!e || e.name !== 'MemLimit') throw e; }
      for (const k of Object.keys(st)) delete st[k];
      Object.assign(st, first, { unzoned: { found: !!p2, ms: Math.round(performance.now() - t), exp: (si.coarse_exp ?? 0) + (si.fine_exp ?? 0) } });
      if (si.proof) st.proof = si.proof;
      if (p2) return done(p2, false);
    }
    reason = st.proof ? `no passage at ${dft} ft` : `search limit reached at ${dft} ft`;
    limit = limA = !st.proof;
  } else reason = `no water at ${dft} ft within 500 m of ${!fa ? 'start' : 'end'}`;
  // Connectors (decision 0054): the open search at d ran out without ruling a route out. Search again along the
  // pack's connectors of at least d (findPath: coarseBand over connMask), then the usual fine search in their corridor
  // (not widened). A leg the open search finds never comes here, so its route does not change. The phase is kept
  // apart: if it finds nothing, or would pass the leg's memory ceiling, the tiles it loaded go and the search goes on
  // from the cache it found (the least-shallow search then runs as it did before connectors). Over the ceiling with
  // tiles of earlier legs held, the leg is searched once more from an empty cache (routeLeg, as 0053), so what the
  // phase finds never depends on the leg before. opt.connectors === false: off.
  if (limA && fa && fb && depth.cget && !opt.legacy && opt.connectors !== false) {
    const tc = performance.now(), sp = st.proof, held = new Set(depth.c.keys());
    st.conn = 'tried'; st.proof = undefined;
    if (opt.mem) opt.mem.release();               // the open search's arrays (up to 84 MB on a long leg) go first
    try {
      const p = await find(fa, fb, modeA(), { ...opt, bandOnly: 'conn', flood: false, widenSteps: [(opt.widenSteps ?? WIDEN_STEPS)[0]] }, st);
      if (p) { const r = done(p, false); st.conn = 'found'; st.conn_ms = performance.now() - tc; return r; }
    } catch (e) {
      if (!e || e.name !== 'MemLimit') throw e;
      // tiles of earlier legs held: the leg once more from an empty cache (routeLeg), so it routes as it would cold
      if (opt.warm && depth.pins === 1) throw e;
      st.conn = 'mem';
    }
    st.conn_ms = performance.now() - tc; st.proof = sp;
    for (const k of [...depth.c.keys()]) if (!held.has(k)) depth.drop(k);
    depth.lk = depth.bk = depth.hk = depth.zk = depth.ck = -1; depth.lt = depth.bt = depth.ht = depth.zt = depth.ct = null;
    if (opt.mem) { opt.mem.release(); opt.mem.cor = opt.mem.pt = opt.mem.flood = opt.mem.clear = opt.mem.band = 0; }
  }
  if (opt.fallback === false) { st.total_ms = performance.now() - t0; return { coords: null, pieces: [], shallow_km: 0, reason, limit, stats: st }; }
  // B (0027 amendment 1): least-shallow route through any charted water
  st.fallback = true; st.deep_fine_exp = st.fine_exp ?? 0; st.deep_fine_ms = st.fine_ms ?? 0; st.deep_proof = st.proof;
  st.proof = undefined; limit = false;
  const sa = snap(waterF, waterF, fa0, LA.sn), sb = snap(waterF, waterF, fb0, LB.sn);
  const modeB = (zones = true) => { const okB = (v) => v !== NODATA && v >= 1, mc = cm ? (zones ? model(okB) : model0(okB))
      : { costC: (x, y) => dterm(vC(x, y)), costF: (x, y) => dterm(vF(x, y)) };
    // no diagonal past a shallow corner where two deep straight steps exist (astarSteps: cost.corner); pieces() draws
    // such a step red although neither of its end cells is under the slider (pg-run #246 finding 1)
    if (!opt.legacy && opt.corner !== false) { const f = mc.costF; mc.costF = (x, y) => f(x, y); mc.costF.corner = deepF; mc.costF.cornerK = K; }
    costF = mc.costF;
    return { openC: waterC, openF: waterF, okv: (v) => v !== NODATA && v >= 1, ...mc }; };
  const optB = { ...opt, repairs: opt.repairsShallow ?? (opt.legacy ? 0 : REPAIRS_SHALLOW), maxExp: opt.maxExpShallow ?? opt.maxExp };
  if (sa && sb) {
    const p = await find(sa, sb, modeB(), optB, st);
    if (p) {
      const r = done(p, true);
      // depth first (pg-run #332): a zoned route with red is checked against the route without zones, and the one
      // with less red is taken (the reef side never buys red; Exumas legs took 0.1-0.2 km more)
      if (!zoned || !(r.shallow_km > 0) || opt.unzonedRetry === false) return r;
      const t = performance.now(), first = { ...st }, si = {};
      if (opt.mem) { opt.mem.release(); opt.mem.cor = opt.mem.pt = opt.mem.flood = opt.mem.clear = opt.mem.band = 0; }
      let p2 = null;
      try { p2 = await find(sa, sb, modeB(false), optB, si); }
      catch (e) { if (!e || e.name !== 'MemLimit') throw e; }
      const r2 = p2 ? done(p2, true) : null;
      const info = { found: !!p2, shallow_km: r2 ? r2.shallow_km : null, ms: Math.round(performance.now() - t) };
      if (r2 && r2.shallow_km < r.shallow_km - 0.05) { info.used = true; st.unzoned_b = info; return r2; }
      for (const k of Object.keys(st)) delete st[k];
      Object.assign(st, first, { unzoned_b: info });
      return r;
    }
    reason = st.proof ? 'no passage through charted water' : 'search limit reached';
    limit = !st.proof;
  } else reason = `no charted water within 500 m of ${!sa ? 'start' : 'end'}`;
  // Known channels (owner 2026-12-06: "There are multiple owner drawn tracks that together allow for easy computation
  // of this route"): the open search ran out in both modes and ruled nothing out. Search again along the pack's
  // channel cells (findPath: coarseBand), deep first, then least-shallow. A leg the open search finds is never
  // searched this way, so its route does not change. opt.band === false: off.
  if (limit && C && !opt.legacy && opt.band !== false) {
    st.band = true;
    // the corridor of a channel path is not widened (steps 9 and 27 load some hundred tiles on a 200 km leg)
    const one = { bandOnly: true, widenSteps: [(opt.widenSteps ?? WIDEN_STEPS)[0]] };
    const tb = performance.now();
    if (limA && fa && fb) {
      st.proof = undefined;
      const p = await find(fa, fb, modeA(), { ...opt, ...one }, st);
      st.band_ms = performance.now() - tb;
      if (p) { st.fallback = false; return done(p, false); }
    }
    st.proof = undefined;
    const p = await find(sa, sb, modeB(), { ...optB, ...one }, st);
    st.band_ms = performance.now() - tb;
    if (p) { st.fallback = true; return done(p, true); }
    if (st.proof) { reason = 'no passage through charted water'; limit = false; }
  }
  st.total_ms = performance.now() - t0;
  return { coords: null, pieces: [], shallow_km: 0, reason, limit, stats: st };
}
