import { stack } from './letters.js';
import { h, s, redraw, plural } from './dom.js';
import { enter, travel, move, settle } from './motion.js';
import { game, you, change, get, post, quest, trader, lineOf, doneCount, tell, locked } from './data.js';
import { icon, goal, owned, pick } from './parts.js';
import { Plan } from './plan.js';
import { shown, sought, seek, forget, squad, wanted, learn, points, describe, drawKey } from './key.js';
import { drawDoors, forgetKey, pickKey, picked, visible } from './doors.js';
import { mark } from './marks.js';
import { badge } from './faces.js';
import { compose } from './type.js';
import { forkLine } from './keep.js';

let look = 'plan', bare = false; // bare: only where to go, the ways out and the names, to see the place itself
const LOOKS = [['plan', 'Plan'], ['aerial', 'From above'], ['inside', 'Inside']];
try { look = LOOKS.find(([l]) => l === localStorage.getItem('look'))?.[0] || 'plan'; } catch { /* first visit */ }

let root, plan, title, board, line, ticket, body, looks, tab = 'todo', place = null, chosen = false, live = null, clock, focus = null, stand = null, late, need = new Set(), wish = null;

const trip = () => you.plan.trips.find(t => t.id === place);
const go = (page, detail) => document.dispatchEvent(new CustomEvent('go', { detail: { page, ...detail } }));

// Each quest is a short piece of its trader's line, with one stop per objective.
function pieces(quests) {
  const max = 16;
  let x = 5, used = 0;
  const out = [];
  for (const q of quests) {
    const n = Math.min(q.objectives.length, max - used);
    if (n <= 0) break;
    const g = s('g', { 'data-line': lineOf(q.quest) });
    if (n > 1) g.append(s('path', { d: `M${x} 6H${x + (n - 1) * 11}`, stroke: 'var(--c)', 'stroke-width': 3 }));
    for (let i = 0; i < n; i++) g.append(s('circle', { cx: x + i * 11, cy: 6, r: 4, fill: 'var(--c)' }));
    out.push(g); x += (n - 1) * 11 + 15; used += n;
  }
  return s('svg', { class: 'pieces', width: x, height: 12, 'aria-hidden': 'true' }, out);
}

function drawBoard(animate) {
  const free = you.plan.trips.filter(t => !t.locked), busy = free.filter(t => t.quests.length && t.open), idle = free.filter(t => !busy.includes(t));
  const shut = you.plan.trips.filter(t => t.locked && (game.maps[t.id].min <= game.maxLevel || t.id === place)).sort((a, b) => game.maps[a.id].turn - game.maps[b.id].turn);
  const row = t => {
    const m = game.maps[t.id];
    return h('button.dest', { 'data-id': t.id, 'data-k': `dest-${t.id}`, 'aria-current': t.id === place ? 'true' : null, onclick: () => choose(t.id) },
      mark(t.id, busy.includes(t) ? 28 : 20), h('span.name', m.name),
      h('span.min', live?.map === t.id ? h('b.now', 'In raid') : !t.locked ? `${m.minutes} min` : t.quests.length ? plural(t.quests.length, 'quest') : ''),
      t.locked ? you.profile.next.includes(t.id) && h('span.errand', m.opens) : t.quests.length > 0 && pieces(t.quests));
  };
  const fill = () => redraw(board,
    h('h1', 'Where to go next'),
    busy.map(row),
    idle.length > 0 && h('p.idle', busy.length ? 'No open quests there' : shut.some(t => t.quests.length) ? 'Your quests are on maps still locked' : 'No open quest needs one map in particular'), idle.map(row),
    shut.length > 0 && h('p.idle', 'Locked'), shut.map(row));
  if (animate) travel(board, fill); else fill();
}

const TABS = [['todo', 'To do'], ['doors', 'Doors'], ['key', 'Map key']];
const askedKeys = () => new Set(trip().quests.flatMap(q => q.keys));

function drawTicket() {
  if (tab === 'doors') {
    if (plan.data?.id !== place) { body.replaceChildren(); return; }
    redraw(body, drawDoors(plan.data, askedKeys(), {
      show: key => { pickKey(key); drawTicket(); drawPins(false); if (key) plan.around(visible(plan.data, askedKeys(), true)); },
      seek: key => { seek(plan.data.goods.findIndex(g => g[0] === key)); open_('key'); gather(); },
      go: id => go('quests', { quest: id }),
    }));
    return;
  }
  if (tab === 'key') { if (plan.data?.id === place) redraw(body, drawKey(plan.data, drawTicket, quick => { if (bare && !quick) strip(false); else drawPins(false); if (quick) gather(); })); else body.replaceChildren(); return; }
  const t = trip(), m = game.maps[place];
  const things = new Map();
  for (const q of t.quests) for (const b of q.bring) { const key = b.items[0]; const was = things.get(key); things.set(key, { ...b, count: b.count + (was?.count || 0) }); }
  const keys = [...new Set(t.quests.flatMap(q => q.keys))];
  const anywhere = you.plan.anywhere, mixed = t.quests.some(q => q.finishes) && t.quests.some(q => !q.finishes);
  const isReady = id => quest(id).objectives.every(o => o.optional || doneCount(o) >= o.count);
  const block = (id, ids, finishes) => {
    const q = quest(id), ready = isReady(id);
    return h('article', { 'data-line': lineOf(id), 'data-quest': id, 'data-lit': focus === id, onpointerenter: () => light(id), onpointerleave: () => light(null) },
      h('header', h('span.ring'), h('button.title', { 'data-k': `t-${id}`, onclick: () => go('quests', { quest: id }) }, q.name),
        ready ? h('button.link', { 'data-k': `hand-${id}`, onclick: () => change({ op: 'quest', id, status: 'done' }) }, 'Hand in') : finishes && mixed && h('span.soft', 'Finish it here')),
      forkLine(id) && h('button.fork-line', { 'data-k': `fork-${id}`, onclick: () => go('quests', { quest: id }) }, forkLine(id)),
      !(ready && !ids.length) && h('ul.goals', q.objectives.filter(o => ids.includes(o.id) || (doneCount(o) >= o.count && o.places.includes(place))).map(o => goal(id, o))));
  };
  const base = you.plan.base.map(id => ({ id, left: quest(id).objectives.filter(o => !o.optional && doneCount(o) < o.count).map(o => o.id) }));
  const offer = o => h('article', { 'data-line': lineOf(o.quest), 'data-offer': true }, h('header', h('span.ring'), h('button.title', { 'data-k': `t-${o.quest}`, onclick: () => go('quests', { quest: o.quest }) }, quest(o.quest).name),
    h('button.link', { 'data-k': `take-${o.quest}`, onclick: () => change({ op: 'quest', id: o.quest, status: 'active' }) }, 'Accepted it')));
  const set = is => change({ op: 'map', id: place, open: is });
  redraw(body,
    live?.map === place && h('div', h('p.live', h('b', live.side === 'scav' ? 'You are in raid as a Scav' : 'You are in raid'), h('span.time', elapsed())), live.side === 'scav' && h('p.soft', 'Kills and visits do not count for quests, but what you find and take out does. The map shows the exits of a Scav.')),
    t.locked && live?.map !== place && h('section', h('h3', 'You cannot go here yet'), h('p', { style: { 'margin-bottom': '12px' } }, m.opens), h('button.act.quiet', { 'data-k': 'unlock', onclick: () => set(true) }, 'It is open for me')),
    you.plan.ready.length > 0 && h('section.jobs', h('h3', 'Ready to hand in'), you.plan.ready.map(id => block(id, [], false))),
    m.access.length > 0 && h('section', h('h3', 'To get in'), h('ul.things', m.access.slice(0, 4).map(k => h('li', icon(k, { small: true }), h('span', game.items[k]?.name), owned(k))))),
    (keys.length > 0 || things.size > 0) && !(live?.map === place && live.side === 'scav') && h('section', h('h3', 'Take with you'), h('ul.things',
      keys.map(k => h('li', icon(k, { small: true }), h('span', game.items[k].name), owned(k))),
      [...things.values()].map(b => h('li', icon(b.items[0], { small: true }), h('span', b.of > 1 ? `Any of ${b.of}, such as ${game.items[b.items[0]].name}` : game.items[b.items[0]].name), h('b', `× ${b.count}`))))),
    t.quests.length > 0
      ? h('section.jobs', t.quests.map(q => block(q.quest, q.objectives, q.finishes)))
      : t.locked ? null : t.open ? !anywhere.length && !t.offers.length && h('section', h('p.soft', 'Nothing to do here yet.')) : h('section', h('h3', 'Closed for now'), h('p.soft', `Opens at level ${m.min}.`)),
    t.offers.length > 0 && h('section.jobs.offers', h('div', h('h3', 'Not accepted yet'), h('p.soft', 'They need this map too, if the trader has them for you.')), t.offers.map(offer)),
    anywhere.length > 0 && h('section.jobs', h('h3', 'Counts on any map'), anywhere.map(a => block(a.quest, a.objectives, false))),
    base.length > 0 && h('section.jobs', h('h3', 'No raid needed'), base.map(q => block(q.id, q.left, false))),
    !t.locked && place !== 'ground-zero' && h('button.link.shut', { 'data-k': 'lock', onclick: () => set(false) }, 'I cannot go here yet'));
}

function sentence() {
  const t = trip(), goals = t.quests.reduce((n, q) => n + q.objectives.length, 0), ends = t.quests.filter(q => q.finishes).length;
  const some = `${plural(goals, 'objective')} for ${plural(t.quests.length, 'quest')}`;
  line.replaceChildren(t.locked ? t.quests.length ? `Locked, with ${some} waiting.` : 'Locked for now.' : t.quests.length
    ? `${some}.${ends ? ` You can finish ${ends === t.quests.length ? ends > 1 ? 'them all' : 'it' : `${ends} of them`} here.` : ''}`
    : 'No open quest sends you here.');
}

const colour = {};
function colourOf(slug) {
  const lights = document.documentElement.dataset.lights;
  return colour[slug + lights] ??= getComputedStyle(root.appendChild(h('i', { 'data-line': slug, hidden: true }))).getPropertyValue('--c');
}

// After choosing an item, step back far enough to see every place it may be in.
function gather() {
  if (sought == null) return;
  const spots = plan.points.filter(p => p.items?.includes(sought));
  if (spots.length && !spots.some(p => plan.here(p.level))) plan.reach(spots[0].level);
  plan.fit();
}

function pin(kind, at, label, rank, extra = {}) {
  const inner = h('span.head', extra.face && badge(extra.face, 26));
  const node = h(extra.click ? 'button' : 'div', { class: `pin ${kind}`, 'data-line': extra.line, 'data-quest': extra.quest, title: extra.title, onclick: extra.click, 'aria-label': extra.click ? label : null }, inner, label && h('span.tag', label, h('small.where')));
  return { at, node, rank, level: extra.level, centre: extra.centre, away: extra.face ? 18 : 13 };
}

// A boss with a page of their own can be opened from the map.
function meet(b) {
  const id = game.bosses[b.mob] ? b.mob : Object.keys(game.bosses).find(k => game.bosses[k] === b.name);
  return id && !squad(b) ? { face: id, title: 'What they wear and what to bring', click: () => document.dispatchEvent(new CustomEvent('go', { detail: { page: 'arms', boss: id } })) } : {};
}

function drawPins(animate) {
  const data = plan.data;
  if (!data) return;
  const marks = [], areas = [], t = trip();
  need = wanted();
  const asked = new Map(t.quests.flatMap(q => q.objectives.map(o => [o, q.quest])));
  for (const spot of data.quests) {
    if (!asked.has(spot.objective)) continue;
    const q = quest(spot.quest), text = q.objectives.find(o => o.id === spot.objective)?.text;
    const extra = { line: lineOf(q.id), quest: q.id, title: text, click: () => reveal(q.id, spot.objective) };
    for (const z of spot.zones) {
      if (z.zone.length > 2) areas.push({ points: z.zone, color: colourOf(extra.line), quest: q.id, dim: focus && focus !== q.id });
      // Two objectives of a quest in one room are one place to go to.
      if (!marks.some(m => m.quest === q.id && m.level === z.level && Math.hypot(m.at[0] - z.at[0], m.at[1] - z.at[1]) < 8)) marks.push(Object.assign(pin('aim', z.at, q.name, 0, { ...extra, level: z.level }), { quest: q.id }));
    }
    spot.spots.forEach(([x, y, level], i) => marks.push(pin(spot.spots.length > 1 ? 'aim maybe' : 'aim', [x, y], i ? '' : q.name, 1, { ...extra, level })));
  }
  const scav = live?.map === place && live.side === 'scav';
  for (const e of data.exits) if (scav ? e.side !== 'pmc' : e.side === 'scav' ? shown.scav : shown.exits) marks.push(pin(`exit ${e.side}`, e.at, e.name, e.side === 'scav' ? 5 : 2, { title: { scav: 'Scav exit', shared: 'Exit that needs company or both sides', pmc: 'PMC exit' }[e.side], level: e.level }));
  if (shown.transits && !bare) for (const e of data.transits) if (game.maps[e.to]) marks.push(pin('transit', e.at, `To ${game.maps[e.to].name}`, 3, { level: e.level }));
  for (const b of bare ? [] : data.bosses) if (squad(b) ? shown.squads : shown.bosses) marks.push(pin(squad(b) ? 'boss squad' : 'boss', b.at, `${squad(b) ? `${b.name} squad` : b.name} ${Math.round(b.chance * 100)}%`, 4, { level: b.level, ...meet(b) }));
  // The mark of a door is on the canvas; here goes its name, once for doors side by side.
  const keys = askedKeys(), named = [];
  for (const l of visible(data, keys, tab === 'doors' || shown.locks && !bare)) {
    if (l.box && !picked || named.some(n => n.key === l.key && n.level === l.level && Math.hypot(n.x - l.x, n.y - l.y) < 12)) continue;
    named.push(l); marks.push(pin(keys.has(l.key) ? 'lock asked' : 'lock', [l.x, l.y], data.keys[l.key].name.replace(/ key$/, ''), keys.has(l.key) ? 2.5 : 6, { level: l.level }));
  }
  if (shown.names) for (const n of data.names) marks.push(pin('place', n.at, n.name, 1.5, { centre: true, level: n.level }));
  plan.numbered = shown.rooms;
  if (shown.un && !bare) for (const z of [...data.un, ...data.checkpoints]) if (z.zone.length > 2) areas.push({ points: z.zone, hatch: true, level: z.level });
  plan.trails = shown.rounds && !bare ? data.rounds.filter(r => r.stops.length > 1) : [];
  // What you look for by hand shows all the same.
  plan.setPoints(bare && sought == null && tab !== 'doors' ? [] : points(data, need, keys, tab === 'doors'));
  plan.setPins(marks, areas, animate);
  light(focus);
}

function light(id) {
  focus = id;
  if (!plan) return; // the page is on its way out
  root.querySelectorAll('.pin.aim').forEach(n => n.classList.toggle('dim', !!id && n.dataset.quest !== id));
  for (const a of plan.areas) a.dim = !!id && a.quest !== id;
  plan.paint();
}

function reveal(id, objective) {
  if (tab !== 'todo') open_('todo');
  const block = ticket.querySelector(`[data-quest="${id}"]`), row = ticket.querySelector(`[data-goal="${objective}"]`);
  block?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  if (row) move(row, { backgroundColor: ['var(--lime-well)', 'var(--lime-well)', 'transparent'] }, { duration: 1300, easing: 'ease' });
}

// The name of the map stays on one line: as tall as it can be, and never on top of the plan.
function fitName() {
  if (!title?.isConnected) return;
  const all = [...title.querySelectorAll('svg.letters')], gap = .3, wide = all.reduce((sum, n) => sum + n.viewBox.baseVal.width / 100, gap * (all.length - 1));
  const tall = Math.floor(Math.min(96, title.parentElement.clientWidth / wide));
  title.style.gap = `${gap * tall}px`; all.forEach(n => n.style.setProperty('height', `${tall}px`, 'important'));
}
addEventListener('resize', fitName);

async function choose(id, instant) {
  chosen = !instant || chosen;
  const same = id === place;
  place = id; focus = null; if (!same) { forget(); forgetKey(); }
  board.querySelectorAll('.dest').forEach(n => n.dataset.id === id ? n.setAttribute('aria-current', 'true') : n.removeAttribute('aria-current'));
  title.innerHTML = stack(game.maps[id].name, 420, 96); title.setAttribute('aria-label', game.maps[id].name); fitName();
  if (!same) compose(title, { delay: 80, step: 30 });
  if (!same) move(line, { opacity: [0, 1] }, { duration: 500, delay: 260 });
  sentence(); drawTicket(); ticket.scrollTop = 0;
  if (!same) enter(body.children, { y: 12, step: 45, delay: 120 });
  try {
    if (await plan.show(id)) {
      learn(plan.data); drawPins(true); drawLooks();
      plan.stand(stand?.map === id ? stand : null);
      if (tab !== 'todo') { drawTicket(); enter(body.children, { y: 8, step: 30 }); }
      find();
    }
  } catch (error) { tell('error', `The map could not be drawn: ${error.message}`); }
}

// Someone asked for a thing: show where on this map it can be.
function find() {
  const i = wish ? plan.data.goods.findIndex(g => g[0] === wish) : -1;
  wish = null;
  if (i < 0) return;
  seek(i);
  if (tab === 'key') drawTicket(); else open_('key');
  drawPins(false); gather();
}

function open_(name) {
  if (tab === name) return;
  const doors = tab === 'doors' || name === 'doors';
  if (doors) forgetKey();
  tab = name; drawTicket(); ticket.scrollTop = 0; enter(body.children, { y: 8, step: 30 });
  if (doors) drawPins(false);
  ticket.querySelectorAll('.tabs button').forEach((b, i) => b.setAttribute('aria-pressed', String(TABS[i][0] === name)));
  settle(ticket.querySelector('.tabs .pick'));
}

// The ways to look at this map: one without a sky cannot be seen from above.
function drawLooks() {
  const has = plan.data.drawing?.looks;
  redraw(looks, has && pick(LOOKS.filter(([l]) => has[l]), plan.look, see, 'look'),
    !has && game.undrawn > 0 && h('button.link', { 'data-k': 'draw', title: 'With floors, rooms and the view from above. Opens a window that works for 20 minutes or more', onclick: () => post('/api/draw').catch(error => tell('error', error.message)) }, 'Draw the maps from your game'),
    h('button.link', { 'data-k': 'bare', title: `${bare ? 'Loot, enemies and doors come back' : 'Objectives, exits and names stay'} (H)`, onclick: () => strip(!bare) }, bare ? 'Show markers' : 'Hide markers'));
  looks.hidden = false;
}
function strip(on) { bare = on; drawLooks(); drawPins(false); }
// Another floor or a key can change the view too: the red line slides over to it.
function markLook() {
  const box = looks.querySelector('.pick'); if (!box) return;
  box.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.k === `pick-look-${plan.look}`)));
  settle(box);
}
function see(v) {
  look = v; plan.setLook(v); markLook();
  try { localStorage.setItem('look', v); } catch { /* not kept */ }
}

function elapsed() {
  const total = Math.max(0, Date.now() / 1000 - live.started);
  return `${Math.floor(total / 60)}:${String(Math.floor(total % 60)).padStart(2, '0')}`;
}
function tick() { const n = ticket?.querySelector('.time'); if (n && live) n.textContent = elapsed(); }

export default {
  mount(node, params) {
    root = node; wish = params.seek;
    const wide = h('div.trip');
    plan = new Plan(wide, {
      look, inset: () => ({ near: board.offsetWidth, lean: board.offsetWidth * .11, l: board.offsetWidth + 26, t: root.querySelector('.headline').offsetHeight + 40, r: ticket.offsetWidth + 56, b: 70 }),
      describe: (p, held) => describe(p, plan.data, need, plan.here(p.level) ? '' : plan.floorName(p.level), held),
    });
    plan.onlook = markLook;
    title = h('h2.flaps.set');
    line = h('p.line-text');
    board = h('nav.board.scroll', { 'aria-label': 'Destinations' });
    body = h('div.ticket-body');
    ticket = h('aside.plate.ticket.scroll.no-pan', { 'aria-label': 'What to do there' }, h('div.tabs', pick(TABS, tab, open_, 'ticket')), body);
    looks = h('div.looks.no-pan', { hidden: true });
    wide.append(h('div.headline', title, line), looks, ticket);
    root.append(board, wide);
    const first = params.place || (chosen && place) || game.maps[live?.map] && live.map || you.plan.trips[0].id;
    place = null; chosen = !!params.place || chosen;
    drawBoard(); enter(board.children, { y: 0, x: -14, step: 26 });
    choose(first, true);
    clock = setInterval(tick, 1000);
    get('/api/where').then(({ where }) => { if (where) this.where(where); else if (stand) { stand = null; plan?.stand(null); } }).catch(() => {});
    get('/api/raids').then(({ raids }) => { const r = raids[0]; if (r && !r.ended && Date.now() / 1000 - r.started < 5400) this.raid(r); else if (live) this.raid({ ...live, ended: 1 }); }).catch(() => {});
  },
  arrive(params) { wish = params.seek; if (params.place) choose(params.place); },
  update({ moved, quiet }) {
    clearTimeout(late);
    drawBoard(true);
    const best = you.plan.trips[0].id;
    // Follow the best destination until the player picks one.
    if (!chosen && !live && best !== place && !quiet) { choose(best, true); return; }
    sentence(); drawTicket(); drawPins(false);
  },
  raid(raid) {
    const under = !raid.ended && Date.now() / 1000 - raid.started < 5400;
    if (!under && live?.id !== raid.id) return; // an old one: the logs are read again at every start
    live = under ? raid : null;
    if (stand && stand.raid !== live?.id) { stand = null; plan?.stand(null); }
    if (!plan || !root.isConnected) return;
    drawBoard(true);
    if (live && game.maps[live.map] && live.map !== place) choose(live.map, true); else { drawTicket(); drawPins(false); }
  },
  // Where you are, from the screenshot you just took.
  where(spot) {
    stand = spot;
    if (!plan || !root.isConnected) return;
    if (spot.map !== place) choose(spot.map, true); else if (plan.data?.id === place) plan.stand(spot);
  },
  dusk() { if (plan) { plan.paint(); drawPins(false); } }, // the map is painted, so it has to be told about the lights
  key(e) {
    const step = { PageUp: 1, PageDown: -1 }[e.key], has = LOOKS.map(([l]) => l).filter(l => plan?.data?.drawing?.looks[l]);
    if (step) { e.preventDefault(); plan?.climb(step); }
    else if (e.key.toLowerCase() === 'm' && has.length && !e.repeat) see(has[(has.indexOf(plan.look) + 1) % has.length]);
    else if (e.key.toLowerCase() === 'h' && plan?.data && !e.repeat) strip(!bare);
  },
  escape() { if (plan.held) plan.hold(null); else plan.fit(); },
  leave() { plan?.destroy(); plan = null; clearInterval(clock); },
};
