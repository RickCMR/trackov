// The map key: what every mark means, which ones are shown, and where an item can turn up.
import { h, glyph, number, plural } from './dom.js';
import { game, you, haveOf } from './data.js';
import { icon } from './parts.js';
import { badge } from './faces.js';
import { sign } from './signs.js';
import { inWords, known } from './keep.js';
import { describeDoor, face, keyLines, picked, visible } from './doors.js';

const START = { names: true, rooms: true, exits: true, transits: true, bosses: true, rounds: true, un: true, pads: true, loose: true, weapons: true, safes: true, caches: true };
export const shown = { ...START };
try { Object.assign(shown, JSON.parse(localStorage.getItem('key'))); } catch { /* first visit */ }
const keep = () => { try { localStorage.setItem('key', JSON.stringify(shown)); } catch { /* not kept */ } };

export let sought = null;          // the item being looked for: index into data.goods
let text = '', first = 0;
export const seek = i => { sought = i; text = ''; };
export const forget = () => seek(null);

const RAIDERS = new Set(['BEAR', 'USEC']);
export const squad = b => RAIDERS.has(b.name);

// What the player still has to find, for quests, for the hideout, and the keys of open quests:
// what is needed today (0), or soon as well (1).
export function wanted(when = 0) {
  const out = new Set();
  for (const r of you.needs.rows) if (r.when <= when && r.have < r.need) for (const i of r.items) out.add(i);
  for (const t of you.plan.trips) for (const q of t.quests) for (const k of q.keys) if (!haveOf(k)) out.add(k);
  return out;
}

// The catalogue sent at the start only has quest and hideout items; loot adds its own.
export function learn(data) {
  for (const [id, name, short] of data.goods) game.items[id] ??= { id, name, short, w: 1, h: 1 };
  for (const [id, { name, short }] of Object.entries(data.keys)) game.items[id] ??= { id, name, short, w: 1, h: 1 };
}

// Shares of a small sample say more as a count.
const share = (n, seen) => (seen < 100 ? `${n} of ${seen}` : n / seen < .01 ? 'under 1%' : `${Math.round(100 * n / seen)}%`);

// The containers most likely to have an item, as far as the practice raids show.
function holders(data, item) {
  const all = data.held.map((k, title) => ({ title, seen: k?.seen, n: k?.items.find(([i]) => i === item)?.[1] || 0 })).filter(k => k.n).sort((a, b) => b.n / b.seen - a.n / a.seen);
  return all.filter(k => k.n / k.seen >= all[0].n / all[0].seen / 4).slice(0, 4);
}

const crate = data => r => ({ kind: data.groups[r[3]].id, title: data.titles[r[4]], what: 'container', held: data.held[r[4]], spots: r[5], key: r[6] });

// asked: the keys of the open quests; doors: whether the page of doors is open, which clears the loot away.
export function points(data, need, asked, doors) {
  const out = [], add = (rows, kind, more) => rows.forEach(r => out.push({ x: r[0], y: r[1], level: r[2], kind, ...more?.(r) }));
  const locked = visible(data, asked, doors || shown.locks), taken = new Set(locked.map(l => l.box));
  if (doors) { /* only doors */ } else if (sought != null) {
    const likely = new Set(holders(data, sought).map(k => k.title));
    const boxes = data.containers.filter(r => likely.has(r[4])), big = boxes.length < 160;
    add(boxes, 'x', r => ({ ...crate(data)(r), big }));
    for (const r of data.loose) if (r[3].includes(sought)) out.push({ x: r[0], y: r[1], level: r[2], kind: 'wanted', big: true, items: r[3], what: 'loose' });
  } else {
    const boxes = data.containers.filter(r => shown[data.groups[r[3]].id] && !taken.has(r));
    if (shown.loose) {
      const good = data.goods.map(([id]) => need.has(id)), later = [];
      for (const r of data.loose) {
        const hit = r[3].some(i => good[i]), p = { x: r[0], y: r[1], level: r[2], kind: hit ? 'wanted' : 'loose', small: !hit, hit, items: r[3], what: 'loose' };
        (hit ? later : out).push(p);
      }
      add(boxes, 'x', crate(data));
      out.push(...later);
    } else add(boxes, 'x', crate(data));
  }
  if (shown.switches) add(data.switches, 'switches', r => ({ big: true, title: r[3] ? `Switch for ${r[3]}` : 'Switch' }));
  if (shown.guns) add(data.guns, 'guns', r => ({ big: true, title: r[3] }));
  for (const { box, ...l } of locked) out.push({ ...(box ? crate(data)(box) : { what: 'door' }), ...l, kind: face(l.key, asked), big: !box || picked === l.key, hit: asked.has(l.key) });
  if (shown.pmc) add(data.spawns.pmc, 'pmc', () => ({ title: 'PMC spawn' }));
  if (shown.scavs) add(data.spawns.scav, 'scav', () => ({ title: 'Scav spawn', notes: eyes(data, 'scav') }));
  if (shown.snipers) add(data.spawns.sniper, 'sniper', () => ({ title: 'Sniper Scav', big: true, notes: eyes(data, 'sniper') }));
  if (shown.pads) out.push(...keypads(data));
  if (shown.un) out.push(...peacekeepers(data));
  if (shown.rounds) out.push(...stops(data));
  return out;
}

const eyes = (data, who) => (data.sees[who] ? [`Sees up to ${data.sees[who]} m`] : []);

// Where bosses stop. Some have a post for each of the people they bring.
function stops(data) {
  const title = r => (r.who === 'alarm' ? `${r.name} comes here after an alarm` : r.who !== 'boss' ? `Post of ${r.name}’s ${r.who}` : r.stops.length > 1 ? `${r.name} stops here` : `Post of ${r.name}`);
  return data.rounds.flatMap(r => r.stops.map(([x, y, level]) => ({
    x, y, level, kind: 'stops', round: r, title: title(r),
    notes: r.stops.length > 1 ? [`One of the ${r.stops.length} stops of a round. The line only joins the nearest ones: the game files do not give the order.`] : [],
  })));
}

// The rooms and roads the UN keeps for itself.
function peacekeepers(data) {
  const out = data.un.map(z => ({
    x: z.at[0], y: z.at[1], level: z.level, kind: 'un', big: true, title: 'UN zone',
    notes: [z.shelled && 'Marked as hostile, with artillery on it', z.squad && (z.shelled ? 'A UN squad comes here too' : 'A UN squad comes here'), z.blocked && 'Opens with the UN Door blocker key'].filter(Boolean),
  }));
  for (const c of data.checkpoints) out.push({ x: c.at[0], y: c.at[1], level: c.level, kind: 'checkpoints', big: true, title: 'UN checkpoint', notes: data.sees.un ? [`Its soldiers see up to ${data.sees.un} m`] : [] });
  return out;
}

// A keypad and the wall its code is written on, tied to each other.
function keypads(data) {
  const make = (kind, title) => ([x, y, level, code, over]) => ({ x, y, level, code, over, kind, big: true, title });
  const pads = data.pads.map(make('pads', 'Keypad')), clues = data.clues.map(make('clues', 'A code is written here'));
  for (const p of [...pads, ...clues]) p.tied = (p.kind === 'pads' ? clues : pads).filter(o => o.code === p.code);
  for (const p of pads) p.notes = [p.tied.length ? 'The line goes to the wall where its code is written' : data.codes[p.code] === 'quest' ? 'Its code comes from a quest' : 'Nobody knows where its code is'];
  for (const c of clues) c.notes = [`It opens ${c.tied.length > 1 ? `these ${c.tied.length} keypads` : 'this keypad'}`];
  for (const p of [...pads, ...clues]) if (p.over) p.notes.push(`${p.over} m above the top floor drawn here`);
  return [...pads, ...clues];
}

// How many items a sign that stays open can list before it leaves the window.
const room = () => Math.max(5, Math.min(24, Math.floor((innerHeight - 250) / 40)));

// A thing in a sign, with who wants it if somebody does.
const named = (id, name) => { const why = inWords(known(id)); return h('span', name, why && h('span.for', why)); };

// What the little sign next to a mark says.
export function describe(p, data, need, floor, held) {
  const where = floor && h('p.soft', floor);
  if (p.what === 'container') return inside(p, data, need, where, held);
  if (p.what === 'door') return describeDoor(p, data, floor);
  if (p.what !== 'loose') return [h('b', p.title), where, ...(p.notes || []).map(n => h('p.soft', n))];
  const rank = i => (i === sought ? 0 : need.has(data.goods[i][0]) ? 1 : 2);
  const items = [...p.items].sort((a, b) => rank(a) - rank(b) || a - b), most = held ? room() : 6;
  return [
    h('b', p.items.length > 1 ? 'One of these may lie here' : 'May lie here'), where,
    h('ul.may', items.slice(0, most).map(i => { const [id, name] = data.goods[i]; return h('li', { 'data-need': rank(i) < 2 }, icon(id, { small: true }), named(id, name)); })),
    items.length > most && h('p.soft', held ? `And ${items.length - most} more` : `And ${items.length - most} more: click to see them`),
  ];
}

function inside(p, data, need, where, held) {
  const rows = p.held?.items || [], most = held ? room() : 5;
  const rank = ([i]) => (i === sought ? 0 : need.has(data.goods[i][0]) ? 1 : 2);
  // Its usual contents, commonest first; what is looked for leads, and up to two needed things
  // that turn up now and then get a place too.
  const usual = rows.filter(r => rank(r) > 0), top = usual.slice(0, most);
  const extra = held ? [] : usual.slice(most).filter(r => rank(r) === 1 && r[1] / p.held.seen >= .01).slice(0, 2);
  const list = [...rows.filter(r => rank(r) === 0), ...top.slice(0, most - extra.length), ...extra];
  return [
    h('b', p.title), where,
    ...(p.key ? keyLines(p.key, data) : []),
    p.spots && h('p.soft', p.spots[0] ? `One of ${p.spots[1]} spots. At least ${p.spots[0]} are filled each raid` : 'Not there every raid'),
    rows.length > 0 && h('p.soft', 'What it held, and how often'),
    rows.length > 0 && h('ul.may', list.slice(0, most).map(row => { const [id, name] = data.goods[row[0]]; return h('li', { 'data-need': rank(row) < 2 }, icon(id, { small: true }), named(id, name), h('small', share(row[1], p.held.seen))); })),
    rows.length > most && h('p.soft', held ? `And ${rows.length - most} more, seldom seen` : `And ${rows.length - most} more: click to see them`),
    !rows.length && h('p.soft', 'No record of what these hold'),
  ];
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const month = s => `${MONTHS[s.slice(5) - 1]} ${s.slice(0, 4)}`;

export function drawKey(data, redrawKey, change) {
  const row = (id, title, count, mark = id) => count > 0 && h('button.key-row', {
    'aria-pressed': String(!!shown[id]), 'data-k': `key-${id}`, onclick: e => { shown[id] = !shown[id]; keep(); e.currentTarget.setAttribute('aria-pressed', String(shown[id])); change(); redrawKey(); },
  }, id === 'bosses' ? badge(Object.keys(game.bosses).find(k => data.bosses.some(b => b.mob === k)) || 'bossKilla', 22) : sign(mark), h('span', title), h('small', number(count)));
  const boxes = data.groups.map((g, i) => [g.id, g.name, data.containers.filter(r => r[3] === i).length]).filter(g => g[2]);
  const all = boxes.every(([id]) => shown[id]), side = s => data.exits.filter(e => (e.side === 'scav') === s).length;
  const bosses = data.bosses.filter(b => !squad(b)).length;
  const note = (mark, text) => h('p.key-note', sign(mark), h('span', text));
  const part = (title, ...rows) => rows.flat().some(Boolean) && h('section', title && h('h3', title), h('div.key-rows', rows));
  return [
    data.goods.length > 0 && h('section.seek', finder(data, redrawKey, change)),
    part('Ways out', row('exits', 'Exits', side(false)), row('scav', 'Scav exits', side(true), 'scavExits'), row('transits', 'Transits', data.transits.length)),
    part('Who is there', row('bosses', 'Bosses', bosses), row('rounds', 'Where bosses stop', data.rounds.reduce((n, r) => n + r.stops.length, 0), 'stops'), row('squads', 'PMC squads', data.bosses.length - bosses), row('scavs', 'Scav spawns', data.spawns.scav.length, 'scav'),
      row('snipers', 'Sniper Scavs', data.spawns.sniper.length, 'sniper'), row('pmc', 'PMC spawns', data.spawns.pmc.length),
      row('un', 'UN zones', data.un.length || data.checkpoints.length), data.checkpoints.length > 0 && note('checkpoints', 'UN checkpoint')),
    part('Loot', row('loose', 'Loose loot', data.loose.length), shown.loose && data.loose.length > 0 && note('wanted', 'Loose loot you need'), boxes.map(([id, name, n]) => row(id, name, n)),
      boxes.length > 1 && h('button.link', { 'data-k': 'key-all', onclick: () => { for (const [id] of boxes) shown[id] = !all; keep(); change(); redrawKey(); } }, all ? 'Hide every container' : 'Show every container'),
      data.raids.raids > 0 && data.held.some(Boolean) && h('p.soft.source', `What containers held is counted from the ${data.raids.raids} practice raids that come with the game, made from ${month(data.raids.from)} to ${month(data.raids.to)}. The live odds are not public.`)),
    part('Places', row('names', 'Place names', data.names.length), row('rooms', 'Room numbers', data.rooms?.length || 0),
      row('locks', 'Locked doors', data.locks.length), data.locks.length > 0 && [note('asked', 'Door for an open quest'), note('unlocked', 'You have its key')], row('pads', 'Keypads', data.pads.length), data.clues.length > 0 && note('clues', 'Where a code is written'), row('switches', 'Switches', data.switches.length), row('guns', 'Mounted guns', data.guns.length)),
  ];
}

function finder(data, redrawKey, change) {
  const set = i => { sought = i; text = ''; change(true); redrawKey(); };
  if (sought != null) {
    const [id, name] = data.goods[sought], n = data.loose.filter(r => r[3].includes(sought)).length, boxes = holders(data, sought);
    return [
      h('div.found', icon(id, { small: true }), h('p', h('b', name), h('span.soft', n ? `May lie in ${plural(n, 'place')} here` : 'Not known to lie loose here')), h('button.step', { 'aria-label': 'Stop looking for it', 'data-k': 'seek-stop', onclick: () => set(null) }, glyph('cross'))),
      boxes.length > 0 && h('div.holders', h('p.soft', 'How often containers held one'), h('ul', boxes.map(k => {
        const kind = data.containers.find(r => r[4] === k.title);
        return h('li', sign(data.groups[kind[3]].id), h('span', data.titles[k.title]), h('small', share(k.n, k.seen)));
      }))),
    ];
  }
  const hits = h('ul.hits');
  const list = () => {
    const q = text.trim().toLowerCase(); first = 0;
    const found = q ? data.goods.map((g, i) => [g, i]).filter(([g]) => g[1].toLowerCase().includes(q) || g[2].toLowerCase().includes(q)).slice(0, 7) : [];
    hits.replaceChildren(...found.map(([g, i]) => h('li', h('button', { onclick: () => set(i) }, icon(g[0], { small: true }), h('span', g[1])))));
    if (q && !found.length) hits.append(h('li.soft', 'Nothing on this map is known to hold it.'));
    first = found[0]?.[1];
  };
  const soon = wanted(1), now = wanted(), useful = data.goods.map(([id, name], i) => ({ id, name, i })).filter(g => soon.has(g.id)).sort((a, b) => now.has(b.id) - now.has(a.id) || a.i - b.i).slice(0, 7);
  const input = h('input', { type: 'text', placeholder: 'Find an item on this map', 'aria-label': 'Find an item on this map', value: text, 'data-k': 'seek', spellcheck: 'false',
    oninput: e => { text = e.target.value; list(); }, onkeydown: e => { if (e.key === 'Enter' && first != null && text) set(first); } });
  list();
  return [h('label.field', glyph('search'), input), hits,
    useful.length > 0 && h('div.useful', h('p.soft', 'You need these, and they can lie here'), h('div', useful.map(g => h('button', { title: [g.name, inWords(known(g.id))].filter(Boolean).join(': '), 'aria-label': g.name, 'data-k': `use-${g.id}`, onclick: () => set(g.i) }, icon(g.id, { small: true })))))];
}
