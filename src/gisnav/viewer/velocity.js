// Speed and course over ground (SOG, COG) from the GPS fixes (owner, 2026-12-04: "Add COG and the velocity feature",
// "If it has to be an average over time that is OK"; no time to destination).
//
// Two sources, the first that has data:
//  1. the phone's own speed and heading (Geolocation coords.speed / coords.heading, from the GPS chip's Doppler; iOS
//     gives them while moving): speeds averaged over the last AVG_MS, headings averaged as unit vectors;
//  2. else the positions: distance and bearing from the oldest fix at least MIN_SPAN_MS old within POS_MS to the
//     newest. Under the fixes' own accuracy (mean of the two) the boat is taken as stopped: GPS jitter of a few metres
//     would otherwise read as speed.
// Under STOP_KN no course is given (it is noise when stopped). Nothing is given STALE_MS after the last fix (the app
// in the background, or the GPS lost). Courses are true, as the phone gives them, and shown so (°T).
export const AVG_MS = 10000;
export const POS_MS = 30000;
export const MIN_SPAN_MS = 5000;
export const STALE_MS = 15000;
export const STOP_KN = 0.5;
export const KN = 1.943844;                     // knots per m/s

const R = 6371008.8;
const rad = (d) => d * Math.PI / 180;
const norm = (d) => ((d % 360) + 360) % 360;

export function distance(a, b) {
  const dp = rad(b.lat - a.lat), dl = rad(b.lon - a.lon);
  const h = Math.sin(dp / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function bearing(a, b) {
  const p1 = rad(a.lat), p2 = rad(b.lat), dl = rad(b.lon - a.lon);
  return norm(Math.atan2(Math.sin(dl) * Math.cos(p2), Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl))
    * 180 / Math.PI);
}

function meanAngle(degs) {
  let s = 0, c = 0;
  for (const d of degs) { s += Math.sin(rad(d)); c += Math.cos(rad(d)); }
  return norm(Math.atan2(s, c) * 180 / Math.PI);
}

const ok = (v) => v != null && Number.isFinite(v) && v >= 0;

// A tracker of recent fixes {lat, lon, t (ms), acc (m), spd (m/s) | null, cog (deg true) | null}.
// Speed as text (owner, 2026-12-04: "Speed when over land should be mph"): miles per hour in a land pack, knots in a
// pack with sea routing (the caller passes plan.hasWater()). The rules above stay in knots.
export const MPH_PER_KN = 1.150779;
export const speedText = (kn, water) => (water ? `${kn.toFixed(1)} kn` : `${(kn * MPH_PER_KN).toFixed(1)} mph`);

export function tracker() {
  let fixes = [];
  return {
    add(f) {
      if (!f || !Number.isFinite(f.lat) || !Number.isFinite(f.lon)) return;
      const t = f.t ?? Date.now();
      if (fixes.length && t < fixes[fixes.length - 1].t) fixes = [];        // clock went back: start again
      fixes.push({ ...f, t });
      const keep = t - Math.max(AVG_MS, POS_MS);
      while (fixes.length && fixes[0].t < keep) fixes.shift();
    },
    reset() { fixes = []; },
    // {sog_kn, cog (deg true) | null, src: 'gps' | 'positions'} or null (no recent fix).
    get(now = Date.now()) {
      if (!fixes.length) return null;
      const last = fixes[fixes.length - 1];
      if (now - last.t > STALE_MS) return null;
      const recent = fixes.filter((f) => f.t >= last.t - AVG_MS);
      const spds = recent.filter((f) => ok(f.spd));
      if (spds.length) {
        const sog = spds.reduce((a, f) => a + f.spd, 0) / spds.length * KN;
        const cogs = spds.filter((f) => ok(f.cog) && f.spd * KN >= STOP_KN).map((f) => f.cog);
        let cog = cogs.length ? meanAngle(cogs) : null;
        if (cog == null && sog >= STOP_KN) cog = fromPositions(fixes, last)?.cog ?? null;
        return { sog_kn: sog, cog: sog >= STOP_KN ? cog : null, src: 'gps' };
      }
      const p = fromPositions(fixes, last);
      return p ? { ...p, src: 'positions' } : null;
    },
  };
}

function fromPositions(fixes, last) {
  const first = fixes.find((f) => f.t >= last.t - POS_MS);
  if (!first || last.t - first.t < MIN_SPAN_MS) return null;
  const d = distance(first, last), dt = (last.t - first.t) / 1000;
  const noise = ((first.acc || 10) + (last.acc || 10)) / 2;
  if (d < noise) return { sog_kn: 0, cog: null };
  const sog = d / dt * KN;
  return { sog_kn: sog, cog: sog >= STOP_KN ? bearing(first, last) : null };
}
