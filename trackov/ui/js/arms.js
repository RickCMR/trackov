import { h, redraw, number } from './dom.js';
import { enter } from './motion.js';
import { game, get, quest, lineOf, statusOf, you, tell } from './data.js';
import { photo, pick } from './parts.js';
import { drawAmmo, seekRound } from './ammo.js';
import { drawBuild, verdict } from './builds.js';
import { drawBoss } from './bosses.js';
import { drawGear, seekGear, SORTS } from './gear.js';
import { mark } from './marks.js';
import { badge } from './faces.js';
import { cartridge } from './cartridge.js';

// The tab already says Gunsmith, so the row says the weapon once and then how its build stands, or when it opens.
const subline = o => {
  const answer = answers.get(`${o.id}:${now}`), q = quest(o.quest), short = game.items[o.weapon].short;
  if (answer) return verdict(answer, now).replace(/^./, c => c.toUpperCase());
  const status = statusOf(o.quest);
  return status === 'done' ? 'Handed in' : status === 'open' ? 'Open now' : !q.name.includes(short) ? short : q.opens_at > you.profile.level ? `From level ${q.opens_at}` : 'After other quests';
};
let root, side, main, sheet, view = 'ammo', data = null, orders = null, turn = 0;
let caliber = 'all', gun = null, boss = null, order = null, now = true, sort = 'armor', worn = null, shot = null;
const answers = new Map(), slot = () => `${order}:${now}`;

const show = (what, value) => {
  if (what === 'ammo') { caliber = value; gun = null; } else if (what === 'bosses') boss = value; else if (what === 'gear') sort = value; else order = value;
  const same = what === view; view = what; main.scrollTop = sheet.scrollTop = 0;
  drawSide(!same); draw(true);
};
const showGun = id => {
  const fresh = view !== 'ammo'; view = 'ammo'; gun = id; if (id) caliber = data.guns[id].caliber;
  main.scrollTop = 0; drawSide(fresh); draw(true);
  if (fresh) side.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' });
};
const toGear = id => { const r = data.gear.find(g => g.id === id); if (!r) return; seekGear(id); show('gear', r.sort); };
const row = (current, k, onclick, art, name, n, share) => h('button.track-row.marked', { 'aria-current': current ? 'true' : null, 'data-k': k, onclick },
  h('span.art', { 'data-shells': view === 'ammo' ? '' : null }, art), h('span.name', name), h('span.n', n), share != null && h('span.track', h('i', { style: { transform: `scaleX(${share})` } })));

function drawSide(first) {
  const body = [];
  if (view === 'ammo') {
    const count = id => { const all = data.ammo.filter(r => id === 'all' || r.caliber === id); return [all.filter(r => r.now).length, all.length]; };
    const line = (id, name) => { const [a, b] = count(id); return row(caliber === id, `cal-${id}`, () => show('ammo', id), id === 'all' ? mark('rounds', 24) : cartridge(id, .44), name, `${a}/${b}`, a / b); };
    body.push(line('all', 'All rounds'), Object.values(data.calibers).sort((a, b) => b.guns.length - a.guns.length).map(c => line(c.id, c.name)));
  } else if (view === 'gear') {
    for (const [id, { name }] of Object.entries(SORTS)) {
      const all = data.gear.filter(r => r.sort === id), near = all.filter(r => r.now).length;
      body.push(row(sort === id, `sort-${id}`, () => show('gear', id), mark(id, 26), name, `${near}/${all.length}`, near / all.length));
    }
  } else if (view === 'bosses') {
    const most = Math.max(...data.bosses.map(b => b.total));
    for (const [group, title] of [['boss', 'Bosses'], ['other', 'Also out there'], ['guard', 'Guards']])
      body.push(h('h2', title), data.bosses.filter(b => b.group === group).map(b => row(boss === b.id, `boss-${b.id}`, () => show('bosses', b.id), badge(b.id, 38), b.name, b.total ? number(b.total) : '', b.total ? b.total / most : null)));
  } else {
    const all = [...orders.values()].sort((a, b) => quest(a.quest).opens_at - quest(b.quest).opens_at || quest(a.quest).name.localeCompare(quest(b.quest).name, 'en', { numeric: true }));
    const sorts = [['Open now', o => statusOf(o.quest) === 'open'], ['Later', o => ['locked', 'hidden'].includes(statusOf(o.quest))], ['Finished', o => ['done', 'failed'].includes(statusOf(o.quest))]];
    for (const [title, fits] of sorts) {
      const some = all.filter(fits);
      if (some.length) body.push(h('h2', title), some.map(o => h('button.order', { 'aria-current': order === o.id ? 'true' : null, 'data-k': `order-${o.id}`, 'data-line': lineOf(o.quest), 'data-status': statusOf(o.quest), onclick: () => show('gunsmith', o.id) },
        h('span.ring'), h('span.name', quest(o.quest).name.replace(/^Gunsmith - /, '')), h('span.soft', subline(o)), game.guns[o.weapon] && photo(game.guns[o.weapon], order === o.id ? 'ink' : 'chalk'))));
    }
  }
  redraw(side, h('div.which', pick([['ammo', 'Ammo'], ['gunsmith', 'Gunsmith'], ['gear', 'Gear'], ['bosses', 'Bosses']], view, v => { view = v; main.scrollTop = side.scrollTop = 0; open_(true); }, 'arms')), body);
  if (first) enter([...side.children].slice(1), { step: 12, limit: 24, x: -8, y: 0 });
}

let width = 0, watcher; // the charts of rounds and gear are as wide as the page
function draw(first) {
  width = main.clientWidth;
  root.classList.toggle('with-sheet', view !== 'ammo' && view !== 'gear');
  if (view === 'ammo') drawAmmo(main, data, caliber, { first, again: () => draw(false), gun, showGun });
  else if (view === 'bosses') drawBoss(main, sheet, data, boss, { show: id => show('bosses', id), toRound: r => { seekRound(r.id); show('ammo', r.caliber); }, showGun, toGear, first });
  else if (view === 'gear') drawGear(main, data, sort, { first, again: () => draw(false) });
  else {
    drawBuild(main, sheet, orders.get(order), answers.get(slot()), { now, setNow: v => { now = v; draw(false); drawSide(); }, first });
    if (!answers.has(slot())) solve();
  }
}

async function solve() {
  const asked = slot(), mine = turn;
  try {
    const answer = await get(`/api/build?order=${order}&now=${now ? 1 : 0}`);
    if (mine !== turn) return; // something changed meanwhile, so the prices are not these any more
    Object.assign(game.items, answer.items); answers.set(asked, answer);
    if (view === 'gunsmith' && asked === slot()) { draw(false); drawSide(); }
  } catch (error) { tell('error', error.message); }
}

async function open_(first) {
  const mine = ++turn;
  try {
    if (view === 'gunsmith') {
      const found = await get('/api/builds'); if (mine !== turn) return;
      Object.assign(game.items, found.items);
      orders = new Map(found.orders.filter(o => you.quests[o.quest].status !== 'other').map(o => [o.id, o]));
      if (!orders.has(order)) order = ([...orders.values()].find(o => statusOf(o.quest) === 'open') || [...orders.values()].sort((a, b) => quest(a.quest).opens_at - quest(b.quest).opens_at).find(o => statusOf(o.quest) !== 'done') || orders.values().next().value).id;
    } else {
      const found = await get('/api/arms'); if (mine !== turn) return;
      data = found; Object.assign(game.items, found.items);
      if (!data.bosses.some(b => b.id === boss)) boss = data.bosses[0].id;
      if (gun) { if (data.guns[gun]) caliber = data.guns[gun].caliber; else gun = null; }
      if (worn) { const r = data.gear.find(g => g.id === worn); worn = null; if (r) { sort = r.sort; seekGear(r.id); } }
      if (shot) { const r = data.ammo.find(a => a.id === shot); shot = null; if (r) { caliber = r.caliber; seekRound(r.id); } }
    }
    drawSide(first); draw(first);
    if (first) side.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' });
  } catch (error) { tell('error', error.message); }
}

function aim(params) {
  if (params.boss) { view = 'bosses'; boss = params.boss; }
  if (params.order) { view = 'gunsmith'; order = params.order; }
  if (params.gun) { view = 'ammo'; gun = params.gun; }
  if (params.gear) { view = 'gear'; worn = params.gear; }
  if (params.round) { view = 'ammo'; gun = null; shot = params.round; }
  return params.boss || params.order || params.gun || params.gear || params.round;
}

export default {
  mount(node, params) {
    root = node; side = h('div.side.scroll'); main = h('div.main.scroll'); sheet = h('aside.plate.sheet.scroll');
    root.append(side, main, sheet); answers.clear(); aim(params); open_(true);
    const page = main, fit = () => { if (page === main && page.isConnected && data && width && (view === 'ammo' || view === 'gear') && Math.abs(main.clientWidth - width) > 2) draw(false); };
    watcher = new ResizeObserver(() => requestAnimationFrame(fit));
    watcher.observe(main);
  },
  arrive(params) { if (aim(params)) open_(true); },
  update() { answers.clear(); open_(false); },
  prices() { answers.clear(); open_(false); },
  leave() { turn++; watcher?.disconnect(); },
};
