// Tide state for tracks and routes (decision 0027 item 4) from the pack's routing/tides.json (gisnav.tides): NOAA
// CO-OPS high/low predictions per station (MLLW, GMT; times in minutes since 1970, heights in mm). Between two extremes
// the height comes from NOAA's hourly predictions where the station has them (harmonic stations; cubic Catmull-Rom,
// within 3.4 mm of NOAA's 6-minute values in the 2026-12-01 check), else from a half cosine (usual tide-table
// practice; NOAA calls values between subordinate extremes approximations); the tide is rising when the next extreme is higher than the last (a high, where extremes alternate;
// NOAA has two lows or highs in a row at a few stations, e.g. Vaca Key 8723970). The station is the nearest one to the fix
// (great circle), chosen again at every sample. Outside the table's window there is no tide (null).
// Inner bank (decision 0057; the table's optional key "bank", gisnav.banktide): every NOAA station here stands on an
// ocean-side shore. Where the published maps say the tide runs 3 h or more after Fresh Creek (west of Andros), the
// height is Fresh Creek's, later by the map's lag and with its range scaled about the mean level (bank.w, ramped over
// the last 2 km so the figure does not jump). On other inner banks (bank.inner) the figure stays the ocean-side one and
// the sample says so (inner: true). A table without the key reads as before.

const R = 6371008.8;
const RAD = Math.PI / 180;
const MIN = 60000;

export function distM(lon1, lat1, lon2, lat2) {
  const s = Math.sin(((lat2 - lat1) * RAD) / 2) ** 2 +
    Math.cos(lat1 * RAD) * Math.cos(lat2 * RAD) * Math.sin(((lon2 - lon1) * RAD) / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(s)));
}

// Height (same unit as h1, h2) at time t between extremes (t1, h1) and (t2, h2).
export const cosine = (t1, h1, t2, h2, t) => h1 + ((h2 - h1) * (1 - Math.cos((Math.PI * (t - t1)) / (t2 - t1)))) / 2;

// Cubic Hermite with centred slopes (Catmull-Rom) between p1 (u = 0) and p2 (u = 1); same as gisnav.tides.catmull.
export function catmull(p0, p1, p2, p3, u) {
  const m1 = (p2 - p0) / 2, m2 = (p3 - p1) / 2, u2 = u * u, u3 = u2 * u;
  return (2 * u3 - 3 * u2 + 1) * p1 + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * p2 + (u3 - u2) * m2;
}

// Height (mm) at minute m from an hourly series {t0, step, h}, or null where a neighbour value is missing.
export function hourlyAt(d, m) {
  const x = (m - d.t0) / d.step, k = Math.floor(x);
  if (k < 1 || k + 2 >= d.h.length) return null;
  return catmull(d.h[k - 1], d.h[k], d.h[k + 1], d.h[k + 2], x - k);
}

export class Tides {
  constructor(table) {
    this.table = table;
    this.stations = table.stations;
    // window [start 00:00 UTC, day after end 00:00 UTC) in ms
    this.start = Date.parse(table.window[0] + 'T00:00:00Z');
    this.end = Date.parse(table.window[1] + 'T00:00:00Z') + 86400000;
    this._dec = new Map();
    const bk = table.bank, k = bk ? this.stations.findIndex((s) => s.id === bk.station) : -1;
    this.bank = k < 0 ? null : bk;
    this.bankStation = k;
  }

  // {lag_min, range, w} of the inner-bank tide at a place, bilinear between the grid's cell centres; null where it has
  // no weight. Same as gisnav.banktide.shift_at.
  shiftAt(lon, lat) {
    if (!this.bank) return null;
    const g = this.bank.grid, x = (lon - g.w) / g.dx - 0.5, y = (g.n - lat) / g.dy - 0.5, i = Math.floor(x), j = Math.floor(y);
    if (!(i >= 0 && j >= 0 && i + 1 < g.nx && j + 1 < g.ny)) return null;
    const u = x - i, v = y - j, k = j * g.nx + i;
    const b = (a) => (a[k] * (1 - u) + a[k + 1] * u) * (1 - v) + (a[k + g.nx] * (1 - u) + a[k + g.nx + 1] * u) * v;
    const w = b(g.weight) / 100;
    return w > 0 ? { lag_min: b(g.lag), range: b(g.range) / 100, w } : null;
  }

  // Inner bank by its own test: more than bank.inner.from_deep_km over water from the ocean's edge.
  isInner(lon, lat) {
    if (!this.bank) return false;
    const a = this.bank.inner, c = Math.floor((lon - a.w) / a.d), r = Math.floor((a.n - lat) / a.d);
    if (!(c >= 0 && r >= 0 && c < a.nx && r < a.ny)) return false;
    const q = a.rows[r];
    for (let k = 0; k < q.length; k += 2) if (c >= q[k] && c < q[k] + q[k + 1]) return true;
    return false;
  }

  // Height (mm) at minute m on the inner bank, or null outside the table: ocean-side station i, shift s.
  _bankH(i, s, m) {
    const mean = this.bank.mean_mm, b = this.heightMm(this.bankStation, m - s.lag_min);
    if (b == null) return null;
    const h = mean + s.range * (b - mean);
    if (s.w >= 1) return h;
    const o = this.heightMm(i, m);
    return o == null ? null : (1 - s.w) * o + s.w * h;
  }

  // As at(), for a place with shift s. The next high or low is read off the curve itself: 6-minute steps to the first
  // turn, then a parabola through its three points.
  atBank(i, s, tMs) {
    if (!(tMs >= this.start && tMs < this.end)) return null;
    const m = tMs / MIN, f = (x) => this._bankH(i, s, x), h0 = f(m), D = 6;
    if (h0 == null) return null;
    let a = h0, b = f(m + D), out = { h_m: Math.round(h0) / 1000, trend: b == null || b >= a ? 'rising' : 'falling', next_t: null, next_h_m: null, next_type: null };
    const up = b != null && b >= a;
    for (let x = m + D; b != null && x < m + 20 * 60; x += D) {
      const c = f(x + D);
      if (c == null) break;
      if (up ? c < b : c > b) {
        const q = a - 2 * b + c, dx = q ? (D * (a - c)) / (2 * q) : 0;
        const t = x + Math.max(-D, Math.min(D, dx));
        out = { ...out, next_t: Math.round(t) * MIN, next_h_m: Math.round(f(t) ?? b) / 1000, next_type: up ? 'H' : 'L' };
        break;
      }
      a = b; b = c;
    }
    return out;
  }

  // Times (minutes), heights (mm) and types ('H'/'L') of station i, decoded once.
  series(i) {
    let d = this._dec.get(i);
    if (d) return d;
    const s = this.stations[i];
    const n = s.h.length;
    const t = new Float64Array(n);
    t[0] = s.t0;
    for (let k = 1; k < n; k++) t[k] = t[k - 1] + s.dt[k - 1];
    let types = s.types;
    if (!types) {
      const other = s.first === 'H' ? 'L' : 'H';
      types = { length: n, charAt: (k) => (k % 2 ? other : s.first) };
    }
    let hourly = null;
    if (s.hourly) {
      const hh = new Float64Array(s.hourly.dh.length + 1);
      hh[0] = s.hourly.h0;
      for (let k = 1; k < hh.length; k++) hh[k] = hh[k - 1] + s.hourly.dh[k - 1];
      hourly = { t0: s.hourly.t0, step: s.hourly.step, h: hh };
    }
    d = { t, h: s.h, high: (k) => types.charAt(k) === 'H', hourly };
    this._dec.set(i, d);
    return d;
  }

  nearest(lon, lat) {
    let best = -1, bd = Infinity;
    for (let i = 0; i < this.stations.length; i++) {
      const s = this.stations[i];
      const d = distM(lon, lat, s.lon, s.lat);
      if (d < bd) { bd = d; best = i; }
    }
    return best < 0 ? null : { i: best, distance_m: bd };
  }

  // Predicted height (mm) of station i at minute m; null outside its extremes.
  heightMm(i, m) {
    const { t, h, hourly } = this.series(i);
    if (!(m >= t[0] && m <= t[t.length - 1])) return null;
    let lo = 0, hi = t.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (t[mid] <= m) lo = mid; else hi = mid; }
    if (m === t[lo]) return h[lo];
    return (hourly ? hourlyAt(hourly, m) : null) ?? cosine(t[lo], h[lo], t[hi], h[hi], m);
  }

  // Tide at station i, time tMs (epoch ms): {h_m, trend, next_t (ms), next_h_m, next_type}, or null outside the window.
  at(i, tMs) {
    if (!(tMs >= this.start && tMs < this.end)) return null;
    const { t, h, high, hourly } = this.series(i);
    const m = tMs / MIN;
    if (m < t[0] || m > t[t.length - 1]) return null;
    let lo = 0, hi = t.length - 1;                 // last extreme at or before m
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (t[mid] <= m) lo = mid; else hi = mid; }
    if (t[hi] <= m) lo = hi;
    if (lo === t.length - 1) {                      // exactly the last extreme
      return { h_m: h[lo] / 1000, trend: high(lo) ? 'falling' : 'rising', next_t: null, next_h_m: null, next_type: null };
    }
    const k = lo, nx = lo + 1;
    const hr = m === t[k] || !hourly ? null : hourlyAt(hourly, m);
    const hm = m === t[k] ? h[k] : hr ?? cosine(t[k], h[k], t[nx], h[nx], m);
    return { h_m: Math.round(hm) / 1000, trend: h[nx] > h[k] || (h[nx] === h[k] && high(nx)) ? 'rising' : 'falling', next_t: t[nx] * MIN,
             next_h_m: h[nx] / 1000, next_type: high(nx) ? 'H' : 'L' };
  }

  // One track sample: nearest station and its tide at tMs; null when the table has no tide then. On the inner bank with
  // a map: the shifted tide, station the one it is shifted from, bank: {lag_min, range, w}. On other inner banks: the
  // ocean-side tide with inner: true.
  sample(lon, lat, tMs) {
    const n = this.nearest(lon, lat);
    if (!n) return null;
    const sh = this.shiftAt(lon, lat);
    if (sh) {
      const b = this.stations[this.bankStation], v = this.atBank(n.i, sh, tMs);
      if (!v) return null;
      return { station: b.id, name: b.name, distance_m: Math.round(distM(lon, lat, b.lon, b.lat)), t: tMs, ...v,
               bank: { lag_min: Math.round(sh.lag_min), range: +sh.range.toFixed(2), w: +sh.w.toFixed(2) } };
    }
    const v = this.at(n.i, tMs);
    if (!v) return null;
    const s = this.stations[n.i];
    return { station: s.id, name: s.name, distance_m: Math.round(n.distance_m), t: tMs, h_m: v.h_m, trend: v.trend,
             next_t: v.next_t, next_h_m: v.next_h_m, next_type: v.next_type, ...(this.isInner(lon, lat) ? { inner: true } : {}) };
  }
}

// The words that go with a figure on the inner bank (decision 0057); '' elsewhere.
export const INNER_WORD = 'ocean-side tide, may be hours later here';
export const shortName = (s) => s.name.split(',')[0];
export function bankWord(s) {
  if (s.bank) return s.bank.w >= 0.995 ? `inner bank: ${shortName(s)} + ${(s.bank.lag_min / 60).toFixed(1)} h` : 'edge of the inner bank, estimated';
  return s.inner ? INNER_WORD : '';
}

// The pack's table, parsed once per key (pack id and version); null when the pack has none.
const cache = new Map();
export function load(packText, key, path = 'routing/tides.json') {
  if (!cache.has(key)) {
    cache.clear();
    cache.set(key, packText(path).then((txt) => (txt ? new Tides(JSON.parse(txt)) : null)).catch(() => null));
  }
  return cache.get(key);
}
