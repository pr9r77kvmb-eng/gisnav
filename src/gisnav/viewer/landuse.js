// Who may use a road or trail today (decision 0065, docs/land-schema.md "Land use"). The pack gives every line its answers
// as calendars with sources ("y0501-1130,n@mv!cl": yes 1 May to 30 Nov, else no, by source mv; source cl was read too) and
// the style a table of sources, offices and texts (metadata gisnav:landuse). The day is the phone's own, no network.
// Three answers only: yes, no, not known. No answer in the data, a day no part covers, a source past its end date: not known.

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const GROUP = 'land use';
export const MARK = 'gisnav:landuse-state';   // layer metadata: 'y', 'l', 'n', '?' or '*' (every line with an answer)

const pad = (n) => String(n).padStart(2, '0');
export const mmdd = (d) => pad(d.getMonth() + 1) + pad(d.getDate());
export const iso = (d) => `${d.getFullYear()}-${mmdd(d).slice(0, 2)}-${mmdd(d).slice(2)}`;
export const dayText = (md) => `${+md.slice(2)} ${MONTHS[+md.slice(0, 2) - 1]}`;
// "2026-12-15" -> 15 Dec 2026; anything else as it is
export const dateText = (s) => (/^\d{4}-\d\d-\d\d/.test(s || '') ? `${dayText(s.slice(5, 7) + s.slice(8, 10))} ${s.slice(0, 4)}` : s || '');
// The day of the map: today, or ?today=2026-07-01 (screenshots, tests).
export function today(search = '') {
  const t = new URLSearchParams(search).get('today');
  const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(t || '');
  return m ? new Date(+m[1], +m[2] - 1, +m[3]) : new Date();
}

// "y0501-1130,n@mv!cl" -> {parts: [{s, a, b}], src: ['mv', 'cl']}
export function split(v) {
  const [body, srcs = ''] = String(v || '').split('@');
  return { parts: body.split(',').filter(Boolean).map((p) => ({ s: p[0], a: p.slice(1, 5), b: p.slice(6, 10) })),
           src: srcs.split('!').filter(Boolean) };
}
const covers = (p, md) => !p.a || (p.a <= p.b ? md >= p.a && md <= p.b : md >= p.a || md <= p.b);
const calendar = (parts, md) => (parts.find((p) => covers(p, md)) || { s: '?' }).s;

// The sources whose last valid day is over.
export const expired = (src, table, day) => src.filter((c) => ((table.sources || {})[c] || {}).end < iso(day));

// 'y' | 'n' | 'l' | '?' for a value on a day.
export function state(v, table, day) {
  if (!v) return '?';
  const { parts, src } = split(v);
  return expired(src, table, day).length ? '?' : calendar(parts, mmdd(day));
}

// Runs of the year [{s, a, b}] (MMDD, both days included), the last one joined to the first over New Year.
export function runs(parts) {
  const out = [];
  for (let d = new Date(2028, 0, 1); d.getFullYear() === 2028; d.setDate(d.getDate() + 1)) {
    const md = mmdd(d), s = calendar(parts, md), last = out[out.length - 1];
    if (last && last.s === s) last.b = md; else out.push({ s, a: md, b: md });
  }
  if (out.length > 1 && out[0].s === out[out.length - 1].s) out[0].a = out.pop().a;
  return out;
}

// First day of the next run, or null when the answer never changes: {s, md}
export function next(v, table, day) {
  const { parts, src } = split(v);
  if (expired(src, table, day).length) return null;
  const rs = runs(parts), md = mmdd(day);
  if (rs.length < 2) return null;
  const i = rs.findIndex((r) => covers(r, md));
  const n = rs.map((r) => r).sort((p, q) => (p.a < q.a ? -1 : 1));
  const after = n.find((r) => r.a > md) || n[0];
  return i < 0 ? null : { s: after.s, md: after.a };
}

const WORD = { y: 'Yes', n: 'No', l: 'Yes, on a leash', '?': 'Not known' };
const CLS = { y: 'yes', l: 'yes', n: 'no', '?': 'unk' };
// The dates of a value in words: "Yes 1 May to 30 Nov. No 1 Dec to 30 Apr." ('' when it is the same all year)
export function seasonText(v) {
  const rs = runs(split(v).parts);
  if (rs.length < 2) return '';
  const by = new Map();
  for (const r of rs) by.set(r.s, [...(by.get(r.s) || []), r.a === r.b ? dayText(r.a) : `${dayText(r.a)} to ${dayText(r.b)}`]);
  return ['y', 'l', 'n', '?'].filter((s) => by.has(s)).map((s) => `${WORD[s]} ${by.get(s).join(', ')}.`).join(' ');
}

// The u_mot calendars that give each state on this day.
export function byState(table, day) {
  const out = { y: [], l: [], n: [], '?': [] };
  for (const c of (table || {}).cals || []) out[state(c, table, day)].push(c);
  return out;
}

// The filter of a line layer marked for one state: the lines whose calendar gives that state on this day.
export function filter(mark, table, day) {
  const by = byState(table, day);
  return ['in', ['get', 'u_mot'], ['literal', mark === '*' ? Object.values(by).flat() : by[mark] || []]];
}

const USES = [['u_car', 'cars, trucks'], ['u_ohv', 'side-by-sides'], ['u_atv', 'ATVs'], ['u_mc', 'motorcycles']];
const REST = [['u_foot', 'On foot'], ['u_horse', 'Horses, pack stock'], ['u_bike', 'Bicycles'], ['u_eb', 'E-bikes'],
  ['u_e2', 'E-bikes with a throttle (class 2)'], ['u_dog', 'Dogs']];
const isPark = (u) => /^[A-Z]{4}$/.test(u || '');      // the Park Service's unit codes: YELL, GRCA
const isTribe = (u) => /^LAR/.test(u || '');
const HIGHWAY = new Set(['motorway', 'trunk', 'primary', 'secondary', 'tertiary']);
const has = (v) => v != null && v !== '' && v !== '<NA>' && v !== 'nan';
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
const isHighway = (p) => HIGHWAY.has(p.class) || (p.class === 'minor' && /^CR\b/.test(p.ref || ''));

// Has the card anything to say about this feature?
export function covered(sl, p, table) {
  if (!table || !p || (sl !== 'transportation' && sl !== 'trails')) return false;
  return Object.keys(p).some((k) => k.startsWith('u_') && has(p[k])) ||
    (sl === 'transportation' && !!(table.parking || {}).hwy && isHighway(p));
}

const office = (u) => u && (u.office || u.name);
function askText(u) {
  if (!u) return '';
  return [office(u) || u.forest, u.phone].filter(Boolean).join(', ') + (u.extra ? `; ${u.extra}` : '');
}

// The card as data: {title, sub, box: {cls, text}, rows: [{label, state, text, src}], src: [codes]}
export function card(sl, p, table, day) {
  if (!covered(sl, p, table)) return null;
  const road = sl === 'transportation', md = mmdd(day), when = dayText(md), unit = (table.units || {})[p.u_unit];
  const park = isPark(p.u_unit), rows = [], order = [];
  const cite = (codes) => codes.filter((c) => (table.sources || {})[c]).map((c) => {
    if (!order.includes(c)) order.push(c);
    return order.indexOf(c) + 1;
  });
  const usual = road && !has(p.u_mot);                 // a highway or a private drive: only what is known gets a line
  const st = (k) => state(p[k], table, day);
  const row = (label, v, extra = '') => {
    if (!has(v)) { if (!usual) rows.push({ label, state: '?', text: extra, src: [] }); return; }
    const { src } = split(v), old = expired(src, table, day), s = state(v, table, day);
    const words = old.length ? `${table.sources[old[0]].name} ended on ${dateText(table.sources[old[0]].end)}. Ask whether it was renewed.`
      : seasonText(v);
    const why = s === 'n' && src[0] === 'wa' ? 'Wilderness.' : '';
    rows.push({ label, state: s, text: [why, words, extra].filter(Boolean).join(' '), src: cite(src), dated: !!words && !old.length });
  };
  // motor vehicles: classes with the same answer share a line
  const groups = [];
  for (const [k, name] of USES) {
    const v = has(p[k]) ? p[k] : '', g = groups.find((x) => x.v === v);
    if (g) g.names.push(name); else groups.push({ v, names: [name] });
  }
  const motor = groups.map((g) => [groups.length === 1 ? 'Motor vehicles' : cap(g.names.join(', ')), g.v]);
  if (road) motor.forEach(([l, v]) => row(l, v));
  // roadside parking: what the rule says, never a distance
  const pk = table.parking || {}, kind = has(p.u_park) ? p.u_park : park ? 'park' : isHighway(p) ? 'hwy' : null;
  if (road && kind && pk[kind]) {
    const car = kind === 'hwy' || !has(p.u_car) && park ? 'y' : { y: 'y', n: 'n' }[st('u_car')] || 'u';
    rows.push({ label: 'Parking at the roadside', text: pk[kind][car] || pk[kind].y, src: cite([pk[kind].src]) });
  }
  const rest = REST.filter(([k]) => k !== 'u_e2' || has(p.u_e2));
  const same = has(p.u_eb) && p.u_eb === p.u_bike && !has(p.u_e2);
  for (const [k, label] of rest) {
    if (same && k === 'u_eb') continue;
    row(same && k === 'u_bike' ? 'Bicycles, e-bikes' : label, p[k]);
  }
  if (!road) motor.forEach(([l, v]) => row(l, v));
  // the box: what counts first
  let box = null;
  const change = (v, words) => {
    if (!has(v) || expired(split(v).src, table, day).length) return '';
    const n = next(v, table, day);
    if (!n) return ' All year.';
    if (n.s !== '?') return ` ${words[n.s]} ${dayText(n.md)}.`;
    // the dates are open for a while: say from when to when, and what holds after it
    const y = new Date(day.getFullYear() + (n.md > md ? 0 : 1), +n.md.slice(0, 2) - 1, +n.md.slice(2)), z = next(v, table, y);
    return ` Not known from ${dayText(n.md)}${z && words[z.s] ? `; ${words[z.s].toLowerCase()} by ${dayText(z.md)}` : ''}.`;
  };
  if (road && has(p.u_mot)) {
    const s = st('u_mot'), car = st('u_car');
    if (s === 'n') box = { cls: 'no', text: `Closed to motor vehicles today (${when}).${change(p.u_mot, { y: 'Opens', l: 'Opens to ATVs or motorcycles' })}` };
    else if (s === 'y') box = { cls: 'yes', text: `Open to cars today (${when}).${change(p.u_car, { n: 'Closes', l: 'Closes' })}` };
    else if (s === 'l') {
      const names = USES.filter(([k]) => st(k) === 'y').map(([, n]) => n).join(', ');
      box = { cls: 'small', text: `Today (${when}) open to: ${names}. ${car === 'n' ? 'Closed to cars.' : 'Not known for cars.'}` };
    } else box = { cls: 'unk', text: `Not known whether it is open to motor vehicles today (${when})` };
  } else if (!road) {
    const s = st('u_foot');
    if (s === 'n') box = { cls: 'no', text: `Closed today (${when}), on foot too.${change(p.u_foot, { y: 'Opens' })}` };
    else if (s === '?') box = { cls: 'unk', text: `Not known whether it is open on foot today (${when})` };
  }
  const notes = (has(p.u_note) ? p.u_note.split(',') : []).map((k) => (table.notes || {})[k]).filter(Boolean);
  for (const n of notes) {
    const code = n.src === 'unit' ? (unit || {}).src : n.src;
    const old = code ? expired([code], table, day) : [];
    if (!old.length) rows.push({ label: box && box.cls === 'unk' ? 'Why' : 'Note', text: n.text, src: code ? cite([code]) : [] });
  }
  const ask = askText(unit), unsure = (box && box.cls === 'unk') || rows.some((r) => r.state === '?');
  if (ask) rows.push({ label: unsure ? 'Ask' : 'Office', text: ask, src: cite(['ph']) });
  else if (unsure) rows.push({ label: 'Ask', text: 'The owner or manager of the land. This map has no office for this line.', src: [] });
  const ref = has(p.ref) ? p.ref : null, name = has(p.name) ? p.name : null;
  const what = !road ? (park ? 'Park trail' : isTribe(p.u_unit) ? 'Trail on a reservation' : unit ? 'Forest trail' : 'Trail') :
    p.u_unit && has(p.u_mot) && !park ? (/^blm-/.test(p.u_unit) ? 'Road on BLM land' : isTribe(p.u_unit) ? 'Road on a reservation' : 'Forest road') : park ? 'Park road' : cap(p.class === 'track' ? 'track' : 'road');
  const kindText = /^blm-/.test(p.u_unit || '') && !road ? 'Trail on BLM land' : what;
  const place = unit && [unit.forest && !/Bureau/.test(unit.forest) ? unit.forest.replace(/ National Forest$/, '') : null, unit.name].filter(Boolean).join(', ');
  return { title: [name, ref && !(name || '').includes(ref) ? ref : null].filter(Boolean).join(', ') || kindText,
           sub: [name || ref ? kindText : null, place || null].filter(Boolean).join(' · '), box, rows, src: order };
}

const sourceHtml = (c, i, table, day, esc) => {
  const s = table.sources[c], end = s.end === 'none stated' ? ', no end date stated' : s.end ? (s.end < iso(day) ? `, ended ${dateText(s.end)}` : `, valid to ${dateText(s.end)}`) : '';
  const name = /^https:\/\//.test(s.url || '') ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>` : esc(s.name);
  return `<span>${i + 1} ${name}, ${esc(dateText(s.date))}${esc(end)}</span>`;
};
// One line per use, the numbers point to the sources with their dates under the table.
export function html(c, table, day, esc) {
  const rows = c.rows.map((r) => {
    const st = r.state ? `<b class="${CLS[r.state]}">${WORD[r.state]}${r.dated ? ' today' : ''}</b>${r.text ? '. ' : ''}` : '';
    const nums = r.src.length ? ` <sup>${r.src.join(', ')}</sup>` : '';
    const two = r.src.length > 1 && !r.one ? ' <span class="two">(the stricter source counts)</span>' : '';
    return `<tr><td>${esc(r.label)}</td><td>${st}${esc(r.text || '')}${two}${nums}</td></tr>`;
  }).join('');
  return `<div class="landuse"><h3>${esc(c.title)}</h3>${c.sub ? `<div class="sub">${esc(c.sub)}</div>` : ''}` +
    `${c.box ? `<div class="box ${c.box.cls}">${esc(c.box.text)}</div>` : ''}<table class="uses">${rows}</table>` +
    `<div class="srcs">${c.src.map((s, i) => sourceHtml(s, i, table, day, esc)).join(' · ')}</div></div>`;
}

// Metres are not needed: the squared screen distance from a point to a feature's line, for "which one was tapped".
export function distance(geometry, project, pt) {
  const lines = geometry.type === 'LineString' ? [geometry.coordinates] : geometry.type === 'MultiLineString' ? geometry.coordinates : [];
  let best = Infinity;
  for (const ln of lines) {
    let a = null;
    for (const c of ln) {
      const b = project(c);
      if (a) {
        const dx = b.x - a.x, dy = b.y - a.y, n = dx * dx + dy * dy;
        const t = n ? Math.max(0, Math.min(1, ((pt.x - a.x) * dx + (pt.y - a.y) * dy) / n)) : 0;
        best = Math.min(best, (a.x + t * dx - pt.x) ** 2 + (a.y + t * dy - pt.y) ** 2);
      }
      a = b;
    }
  }
  return best;
}
