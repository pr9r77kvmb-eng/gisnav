// Compass rose (owner, 2026-12-04: "So we know what way the phone is pointing but the maps always stays oriented
// north"; the logo's look: "clear, with a red circle outline, red tip N white tip S ... a small chevron at the 0/360
// mark to indicate that the chart always points north, while the arrow swings. there should be no N anywhere").
// The map stays north-up; the chevron at the top of the red circle is the chart's north. The needle is a compass
// needle seen on the phone: its red tip points to north (true, so it agrees with the chart), the white tip south;
// the phone's top faces north when the red tip meets the chevron. Heading from the phone's own compass (iOS: webkitCompassHeading, magnetic; Android Chrome: deviceorientationabsolute, taken as magnetic). No
// network: the sensor and the variation table below are on the phone. iOS asks once per page load, from a tap.
//
// Magnetic variation: WMM2025 at epoch 2027.0 (NOAA NCEI / BGS, public domain), computed 2026-12-04 with pygeomag
// 1.1.0 on a 1-degree grid, lon -84..-72, lat 20..28 (both packs). West negative. Bilinear in between; null outside,
// where the rose shows magnetic only. The variation changes by about 0.1 degree a year here.
export const DECL = {
  lon0: -84, lat0: 20, step: 1,
  rows: [
    [-4.4, -5.1, -5.7, -6.3, -6.9, -7.5, -8.1, -8.6, -9.2, -9.7, -10.3, -10.8, -11.3],
    [-4.6, -5.2, -5.8, -6.4, -7.0, -7.6, -8.2, -8.7, -9.3, -9.8, -10.4, -10.9, -11.3],
    [-4.7, -5.3, -5.9, -6.5, -7.1, -7.7, -8.3, -8.8, -9.4, -9.9, -10.4, -10.9, -11.4],
    [-4.8, -5.4, -6.0, -6.6, -7.2, -7.8, -8.4, -8.9, -9.5, -10.0, -10.5, -11.0, -11.5],
    [-4.9, -5.5, -6.1, -6.7, -7.3, -7.9, -8.5, -9.0, -9.6, -10.1, -10.6, -11.1, -11.6],
    [-5.0, -5.6, -6.2, -6.8, -7.4, -8.0, -8.6, -9.1, -9.7, -10.2, -10.7, -11.2, -11.6],
    [-5.1, -5.7, -6.3, -7.0, -7.5, -8.1, -8.7, -9.2, -9.8, -10.3, -10.8, -11.3, -11.7],
    [-5.2, -5.8, -6.5, -7.1, -7.7, -8.2, -8.8, -9.3, -9.9, -10.4, -10.9, -11.3, -11.8],
    [-5.3, -5.9, -6.6, -7.2, -7.8, -8.3, -8.9, -9.4, -10.0, -10.5, -11.0, -11.4, -11.9],
  ],
};

// Variation (degrees, west negative) at lat, lon; null outside the table.
export function declination(lat, lon) {
  const { lon0, lat0, step, rows } = DECL;
  const x = (lon - lon0) / step, y = (lat - lat0) / step;
  if (!(x >= 0 && y >= 0 && x <= rows[0].length - 1 && y <= rows.length - 1)) return null;
  const i = Math.min(Math.floor(x), rows[0].length - 2), j = Math.min(Math.floor(y), rows.length - 2);
  const fx = x - i, fy = y - j;
  const a = rows[j][i] * (1 - fx) + rows[j][i + 1] * fx;
  const b = rows[j + 1][i] * (1 - fx) + rows[j + 1][i + 1] * fx;
  return a * (1 - fy) + b * fy;
}

const norm = (d) => ((d % 360) + 360) % 360;

// Magnetic heading of the top of the phone from a deviceorientation event, or null. screenAngle: the screen's
// rotation (0 portrait, 90 landscape with the top to the left), so the heading follows the screen's top.
export function headingFrom(e, screenAngle = 0) {
  if (e.webkitCompassHeading != null && e.webkitCompassHeading >= 0) return norm(e.webkitCompassHeading + screenAngle);
  if (e.absolute && e.alpha != null) return norm(360 - e.alpha + screenAngle);
  return null;
}

// Smoothed angle: a low-pass on the unit vector, so 359 -> 1 does not swing through 180.
export function smoother(k = 0.25) {
  let s = null, c = null;
  return (deg) => {
    const r = deg * Math.PI / 180;
    if (s == null) { s = Math.sin(r); c = Math.cos(r); } else { s += k * (Math.sin(r) - s); c += k * (Math.cos(r) - c); }
    return norm(Math.atan2(s, c) * 180 / Math.PI);
  };
}

// The rose drawing, shared by the map button and the Symbols page. Owner, 2026-12-04, second pass: "matches the current
// app logo but is transparent with a thin circle border ... The navy background should swap with the white circle", then
// the icon itself). So the logo's shapes (icon-512.png, measured: ring radius 134 px, darts 120 px long, 46 px half-wide,
// notched 17 px, so in rose units 23.3, 8.9 and 3.3) with navy and white swapped: a see-through white disc (the rim path,
// filled) in a thin navy circle that breaks at 0/360 into the chevron (the chart's north); red dart north (owner, same
// day), navy dart south. The two touch only at their side corners. The needle turns by `rotate` degrees.
export function roseSvg(rotate = null) {
  const r = rotate == null ? '' : ` transform="rotate(${rotate})"`;
  return '<svg class="rose" viewBox="-35 -36 70 70" aria-hidden="true">' +
    '<path d="M5.85 -25.33A26 26 0 1 1 -5.85 -25.33L0 -33.5Z" class="rim"/>' +
    `<g class="needle"${r}><path d="M0-23.3L8.9 0L0-3.3L-8.9 0Z" class="tip"/>` +
    '<path d="M0 23.3L8.9 0L0 3.3L-8.9 0Z" class="tail"/></g>' +
    '</svg>';
}

// The rose: a map button. Off: the needle at rest on the chevron, no number. On: the needle's red tip at north as the
// phone sees it (turned by minus the true heading), and the phone's magnetic heading as a number. Taps (owner,
// 2026-12-04: "tappable such that it changes from small unobtrusive element to an oversized version for easy reading"):
// the first tap turns it on, later taps switch small / large (BIG; owner, same day: 25-35 % bigger, then "even bigger": 60 %), a long press (HOLD_MS) turns it off.
// where() gives {lat, lon} for the variation (the GPS fix, else the map centre).
export const BIG = 1.6;
export const HOLD_MS = 600;

export function attach(btn, where) {
  btn.innerHTML = roseSvg() + '<span class="hdg"></span>';
  const needle = btn.querySelector('.needle'), hdg = btn.querySelector('.hdg');
  let on = false, smooth = smoother(), frame = 0, last = null;
  const evName = 'ondeviceorientationabsolute' in window ? 'deviceorientationabsolute' : 'deviceorientation';
  const screenAngle = () => (screen.orientation && screen.orientation.angle) || window.orientation || 0;

  function draw() {
    frame = 0;
    if (last == null) return;
    const p = where();
    const d = p ? declination(p.lat, p.lon) : null;
    const t = d == null ? last : norm(last + d);
    needle.setAttribute('transform', `rotate(${norm(360 - t).toFixed(1)})`);
    hdg.textContent = `${String(Math.round(last) % 360).padStart(3, '0')}°M`;
    btn.title = d == null ? 'Phone heading, magnetic' :
      `Phone heading ${Math.round(last) % 360}°M, ${Math.round(t) % 360}°T (variation ${Math.abs(d).toFixed(1)}°${d < 0 ? 'W' : 'E'})`;
  }
  function onEvent(e) {
    const h = headingFrom(e, screenAngle());
    if (h == null) return;
    last = smooth(h);
    if (!frame) frame = requestAnimationFrame(draw);
  }
  function stop() {
    window.removeEventListener(evName, onEvent);
    on = false; last = null; smooth = smoother();
    btn.setAttribute('aria-pressed', 'false');
    btn.classList.remove('big');
    needle.removeAttribute('transform');
    hdg.textContent = '';
  }
  async function start() {
    const DOE = window.DeviceOrientationEvent;
    if (!DOE) return 'This browser has no compass.';
    if (typeof DOE.requestPermission === 'function') {
      let r;
      try { r = await DOE.requestPermission(); } catch (err) { return 'Compass: ' + err.message; }
      if (r !== 'granted') return 'Compass permission was not given.';
    }
    window.addEventListener(evName, onEvent);
    on = true;
    btn.setAttribute('aria-pressed', 'true');
    hdg.textContent = '…';
    return null;
  }
  // tap(): off -> on (small); on -> small / large. Returns a message for the status line, or null.
  function tap() {
    if (!on) return start();
    btn.classList.toggle('big');
    return Promise.resolve(null);
  }
  // A long press turns the rose off; the click that ends it is swallowed.
  let timer = 0, held = false;
  const cancel = () => { clearTimeout(timer); timer = 0; };
  btn.addEventListener('pointerdown', () => {
    held = false; cancel();
    if (on) timer = setTimeout(() => { held = true; stop(); }, HOLD_MS);
  });
  ['pointerup', 'pointerleave', 'pointercancel'].forEach((t) => btn.addEventListener(t, cancel));
  btn.addEventListener('contextmenu', (e) => e.preventDefault());
  const takeHeld = () => { const h = held; held = false; return h; };
  return { tap, toggle: () => (on ? (stop(), Promise.resolve(null)) : start()), on: () => on, big: () => btn.classList.contains('big'),
           stop, takeHeld };
}
