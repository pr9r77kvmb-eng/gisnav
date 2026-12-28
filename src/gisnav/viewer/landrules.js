// Whose land, may I enter, may I camp, and what is closed for wildlife today (decision 0066, docs/land-schema.md "Land
// rules"). The tiles say which entry holds at a place (source-layer land_units: k, unit, over, also; closures: k), the style's
// table gisnav:landrules has the words, dates and sources. The day is the phone's own, as in landuse.js.
import { split, expired, next, mmdd, dayText, dateText } from './landuse.js';

export const GROUP = 'land rules';
export const MARK = 'gisnav:closure-state';     // layer metadata: 'all' closed to everyone, 'part' closed to some, or not sure

const covers = (r, md) => !r || (r.slice(0, 4) <= r.slice(5) ? md >= r.slice(0, 4) && md <= r.slice(5) : md >= r.slice(0, 4) || md <= r.slice(5));
const list = (v) => (v == null ? [] : Array.isArray(v) ? v : [v]);
const asList = (v) => list(v);

// The part of a row that holds on this day: the first whose dates (`d`: "0501-0907" or several) cover it; no dates = the rest.
export const partOf = (parts, day) => asList(parts).find((p) => !p.d || asList(p.d).some((d) => covers(d, mmdd(day)))) || null;

// 'n' closed today, '?' would be closed but the order has ended, '' open
export function closed(c, table, day) {
  const s = split(c.cal).parts.find((p) => !p.a || covers(`${p.a}-${p.b}`, mmdd(day)));
  if (!s || s.s === 'y') return '';
  const old = expired(split(c.cal).src, table, day).length;
  if (old && c.once) return '';        // an order for one season (a fire): after its last day it is gone, not "ask again next winter"
  return s.s === '?' || old ? '?' : 'n';
}

// The closures to draw today: everyone kept out, or some (or an order past its end).
export function today(table, day) {
  const out = { all: [], part: [] };
  for (const [k, c] of Object.entries((table || {}).closures || {})) {
    const s = closed(c, table, day);
    if (s) out[s === 'n' && c.who === 'all' ? 'all' : 'part'].push(k);
  }
  return out;
}
export const filter = (mark, table, day) => ['in', ['get', 'k'], ['literal', today(table, day)[mark] || []]];

const officeText = (u) => [u.office || (u.name && u.forest ? `${u.name} (${u.forest})` : u.name) || u.forest, u.phone].filter(Boolean).join(', ') +
  (u.extra ? `; ${u.extra}` : '');

function citer(table) {
  const order = [];
  return { order, cite: (codes) => asList(codes).filter((c) => (table.sources || {})[c]).map((c) => {
    if (!order.includes(c)) order.push(c);
    return order.indexOf(c) + 1;
  }) };
}

// One row of the card on this day: {label, state, text, src}; an order past its end answers nothing.
function rowOf(label, parts, table, day, cite) {
  const p = partOf(parts, day);
  if (!p) return null;
  const old = expired(asList(p.s), table, day);
  if (old.length) {
    const s = table.sources[old[0]];
    return { label, state: '?', text: `${s.name} ended on ${dateText(s.end)}. Ask whether it was renewed.`, src: cite(old), one: true };
  }
  return { label, state: p.a || '', text: p.t || '', src: cite(p.s), one: true };
}

const BOX = { y: 'yes', l: 'small', n: 'no', '?': 'unk' };

// p: properties of a land_units feature. near: another kind of land lies within a finger's width.
export function unitCard(p, table, day, near = false) {
  const e = p && table && (table.entries || {})[p.k];
  if (!e) return null;
  const { order, cite } = citer(table), over = p.over ? (table.overlays || {})[p.over] : null;
  const rows = [], all = { ...e.rows, ...((over || {}).rows || {}) }, labels = table.labels || {};
  const enter = rowOf('', all.enter, table, day, cite);
  const box = enter ? { cls: BOX[enter.state] || 'unk', text: enter.text } : null;
  const head = partOf(all.enter, day);
  if (enter && enter.src.length) rows.push({ label: labels.enter || 'Entry', text: (head && head.more) || 'As above.', src: enter.src, one: true });
  if (p.also) {
    const other = (table.entries || {})[p.also], note = (table.also || {})[p.also];
    const text = note ? note.t : other ? (table.also || {}).other.t.replace('{other}', other.title) : '';
    if (text) rows.push({ label: note ? note.label : (table.also || {}).other.label, text, src: cite((note || {}).s || 'pad'), one: true });
  }
  for (const k of Object.keys(labels)) {
    if (k === 'enter' || k === 'ask' || !all[k]) continue;
    const r = rowOf(labels[k], all[k], table, day, cite);
    if (r) rows.push(r);
  }
  if (near) rows.push({ label: 'Note', text: 'The edge of this land is close. Map lines are not exact: look for signs and fences.', src: [] });
  const u = (table.units || {})[p.unit];
  const ask = u ? officeText(u) : e.ask;
  if (ask) rows.push({ label: labels.ask || 'Ask', text: ask, src: cite((u || {}).s) });
  const place = u && u.forest ? u.name : null;
  cite('pad');
  return { title: p.name || e.title, sub: [p.name ? e.title : null, e.kind, place, over ? over.title : null].filter(Boolean).join(' · '), box, rows, src: order };
}

// what the end of the closure brings: entry, or for a limit its end; a rule can name another word (it eases into a limit)
const opens = (c) => c.opens || (c.who === 'all' ? 'Opens' : 'Ends');

export function closureCard(p, table, day) {
  const c = p && table && (table.closures || {})[p.k];
  const s = c && closed(c, table, day);
  if (!s) return null;
  const { order, cite } = citer(table), rows = [], src = split(c.cal).src, old = expired(src, table, day);
  const n = next(c.cal, table, day), when = dayText(mmdd(day));
  const box = s === 'n' ? { cls: c.who === 'all' ? 'no' : 'small', text: `${c.now} today (${when})${c.too ? `, ${c.too}` : ''}.${n ? ` ${opens(c)} ${dayText(n.md)}${c.at ? `, ${c.at}` : ''}.` : ''}` }
    : { cls: 'unk', text: `Not known whether it is closed today (${when})` };
  rows.push({ label: 'Closed', text: old.length ? `${table.sources[old[0]].name} ended on ${dateText(table.sources[old[0]].end)}. Ask whether it was renewed.` : c.t, src: cite(src), one: true });
  if (c.note && !old.length) rows.push({ label: 'Note', text: c.note, src: cite(c.s), one: true });
  const u = (table.units || {})[c.unit];
  if (u) rows.push({ label: 'Ask', text: officeText(u), src: cite(u.s) });
  return { title: c.title, sub: c.why, box, rows, src: order };
}

// The card of a trail or road (landuse.js) at a spot inside areas closed to everyone today: a trail must not say "yes" there. A road
// may stay open through a closed area (the parks keep their main roads open), so a road only gets a line that points to the closure.
export function inside(card, sourceLayer, shut, table, day) {
  const c = shut.find((k) => ((table.closures || {})[k.k] || {}).who === 'all' && closed(table.closures[k.k], table, day) === 'n');
  if (!card || !c) return card;
  const e = table.closures[c.k], n = next(e.cal, table, day), until = n ? ` ${opens(e)} ${dayText(n.md)}.` : '';
  if (sourceLayer !== 'trails') {
    return { ...card, rows: [...card.rows, { label: 'Note', text: `This spot is inside a closed area: ${e.title}. Leave the road only if the card of that area allows it.`, src: [] }] };
  }
  return { ...card, box: { cls: 'no', text: `Closed today (${dayText(mmdd(day))}), on foot too: ${e.title}.${until}` },
    rows: card.rows.map((r) => (r.state && r.state !== 'n' ? { ...r, state: 'n', text: 'Inside the closed area.', src: [], dated: true } : r)) };
}
