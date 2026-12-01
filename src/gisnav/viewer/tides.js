// Tide state for tracks and routes (decision 0027 item 4) from the pack's routing/tides.json (gisnav.tides): NOAA
// CO-OPS high/low predictions per station (MLLW, GMT; times in minutes since 1970, heights in mm). Between two extremes
// the height comes from NOAA's hourly predictions where the station has them (harmonic stations; cubic Catmull-Rom,
// within 3.4 mm of NOAA's 6-minute values in the 2026-12-01 check), else from a half cosine (usual tide-table
// practice; NOAA calls values between subordinate extremes approximations); the tide is rising when the next extreme is higher than the last (a high, where extremes alternate;
// NOAA has two lows or highs in a row at a few stations, e.g. Vaca Key 8723970). The station is the nearest one to the fix
// (great circle), chosen again at every sample. Outside the table's window there is no tide (null).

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

  // One track sample: nearest station and its tide at tMs; null when the table has no tide then.
  sample(lon, lat, tMs) {
    const n = this.nearest(lon, lat);
    if (!n) return null;
    const v = this.at(n.i, tMs);
    if (!v) return null;
    const s = this.stations[n.i];
    return { station: s.id, name: s.name, distance_m: Math.round(n.distance_m), t: tMs, h_m: v.h_m, trend: v.trend,
             next_t: v.next_t, next_h_m: v.next_h_m, next_type: v.next_type };
  }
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
