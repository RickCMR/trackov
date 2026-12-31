// A Gunsmith order: the weapon as a line, and every part as a stop on it.
import { h, s, redraw, roubles, short, plural, list } from './dom.js';
import { enter, move, calm, SPRING } from './motion.js';
import { game, you, trader, quest, lineOf, statusOf } from './data.js';
import { icon, photo, pick, empty } from './parts.js';
import { bullet } from './marks.js';

const HEAD = 104, ROW = 58, STEP = 28, EDGE = 14;
const WANTS = {
  ergonomics: 'Ergonomics', recoil: 'Recoil, both kinds together', weight: 'Weight', magazineCapacity: 'Magazine', width: 'Cells wide', height: 'Cells high',
  effectiveDistance: 'Sighting range', durability: 'Durability',
};
const unit = (name, n) => name === 'weight' ? `${Number(n.toFixed(2))} kg` : name === 'effectiveDistance' ? `${n} m` : name === 'magazineCapacity' ? `${n} rounds` : String(n);
const go = (page, detail) => document.dispatchEvent(new CustomEvent('go', { detail: { page, ...detail } }));
const lineFor = offer => !offer ? null : offer.from === 'flea' ? 'flea' : trader(offer.from).slug;
const seller = offer => offer.from === 'flea' ? 'Flea market' : trader(offer.from).name;
const closed = offer => offer && !offer.open;

function where(offer) {
  if (offer.from === 'flea') return closed(offer) ? `Flea market, from level ${offer.level}` : 'Flea market';
  if (closed(offer) && !you.profile.loyalty[offer.from]) return `Unlock ${seller(offer)} first`;
  const after = closed(offer) && offer.task && game.tasks[offer.task] ? `, after ${game.tasks[offer.task].name}` : '';
  if (offer.find) return `Barter with ${seller(offer)}, for things you have to find`;
  return `${offer.barter ? 'Barter with ' : ''}${seller(offer)}, loyalty ${offer.level}${after}`;
}

export const verdict = (a, now) => a.none ? 'no build found' : now && a.later.length ? `${a.later.length} out of reach` : short(a.total);

function tree(answer) {
  const rows = answer.parts, x = depth => EDGE + (depth + 1) * STEP, y = i => HEAD + i * ROW + ROW / 2, tall = HEAD + rows.length * ROW + 8;
  const last = []; // the latest part seen at each depth is the one the next deeper part hangs from
  const wires = rows.map((r, i) => {
    const parent = r.depth ? last[r.depth - 1] : -1; last[r.depth] = i;
    const from = parent < 0 ? 46 : y(parent), px = x(r.depth - 1), cx = x(r.depth);
    return s('path', { d: `M${px} ${from}V${y(i) - STEP}L${cx} ${y(i)}`, class: 'wire', pathLength: 1 });
  });
  const start = answer.start, offer = start.offer;
  const box = h('div.rig', { style: { height: `${tall}px` } },
    s('svg', { width: 260, height: tall, 'aria-hidden': 'true' }, wires),
    h('div.weapon', { style: { height: `${HEAD - 12}px` }, 'data-line': lineFor(offer) }, h('span.bead'), photo({ photo: start.item, label: game.items[start.item].short }, 'chalk'),
      h('span', h('b', game.items[start.item].name), offer ? h('span.soft', { 'data-shut': closed(offer) }, where(offer)) : h('span.soft', 'Nobody sells it: you have to find it')), h('span.n', offer ? roubles(offer.price) : '–')),
    rows.map((r, i) => h('div.part', { 'data-line': r.with ? 'with' : lineFor(r.offer), 'data-with': r.with, style: { top: `${HEAD + i * ROW}px`, height: `${ROW}px`, '--x': `${x(r.depth)}px` } },
      h('span.bead'), icon(r.item, { small: true }),
      h('span.what', h('b', game.items[r.item].name), h('span.soft', answer.slots[r.slot])),
      r.with ? h('span.get.soft', 'Already on it') : h('span.get', h('b', r.offer ? roubles(r.offer.price) : '–'), h('span.soft', { 'data-shut': closed(r.offer) || !r.offer }, r.offer ? where(r.offer) : 'Only found in raid')))));
  box.arrive = () => {
    if (calm.matches) return;
    wires.forEach((w, i) => move(w, { strokeDasharray: ['0 1', '1 0'] }, { duration: 420, delay: 60 + i * 45, easing: 'cubic-bezier(.4,0,.2,1)' }));
    box.querySelectorAll('.part').forEach((n, i) => {
      move(n.firstChild, { transform: ['scale(0)', 'none'] }, { duration: 420, delay: 300 + i * 45, easing: SPRING });
      [...n.children].slice(1).forEach(c => move(c, { opacity: [0, 1], transform: ['translateX(-8px)', 'none'] }, { duration: 320, delay: 330 + i * 45 }));
    });
  };
  return box;
}

function ticket(order, answer) {
  const q = quest(order.quest), done = statusOf(q.id) === 'done';
  const head = h('header.sheet-head', { 'data-line': lineOf(q.id) }, h('p', bullet(lineOf(q.id), 26), trader(q.trader).name), h('h2', q.name),
    h('p.verdict', done ? 'Finished' : !answer ? 'Trying parts on' : answer.none ? 'No build found' : answer.later.length ? `${plural(answer.later.length, 'thing')} on the list ${answer.later.length === 1 ? 'is' : 'are'} still out of reach` : 'You can buy all of it now'));
  const met = answer && !answer.none ? 'Has it' : '';
  const wants = [
    ...order.all.map(i => h('li', h('span', game.items[i].name), h('b', met))),
    ...order.kinds.map(k => h('li', h('span', `Any ${k.toLowerCase()}`), h('b', met))),
    ...Object.entries(order.wants).map(([name, [sign, value]]) => h('li',
      h('span', WANTS[name], h('span.soft', ` ${sign === '>=' ? 'at least' : 'at most'} ${unit(name, value)}`)),
      h('b', name === 'durability' ? 'Buy it new' : answer && !answer.none ? unit(name, answer.stats[name]) : ''))),
  ];
  const parts = [head, h('section', h('h3', 'The order'), h('ul.wants', wants))];
  if (answer && !answer.none) {
    const shops = new Map();
    const put = (item, offer) => { if (offer) { const k = offer.from; if (!shops.has(k)) shops.set(k, []); shops.get(k).push({ item, offer }); } };
    put(answer.start.item, answer.start.offer); answer.parts.forEach(p => !p.with && put(p.item, p.offer));
    const flea = shops.has('flea');
    parts.push(
      h('section', h('h3', 'Shopping list'), [...shops].map(([, things]) => h('div.shop', { 'data-line': lineFor(things[0].offer) },
        h('p', bullet(lineFor(things[0].offer), 22), h('b', seller(things[0].offer)), h('span', roubles(things.reduce((n, t) => n + t.offer.price, 0)))),
        h('ul', things.map(t => h('li', { 'data-shut': closed(t.offer) }, h('span', game.items[t.item].name), h('span', roubles(t.offer.price)))))))),
      h('p.sum', h('span', 'In all'), h('b', roubles(answer.total))),
      answer.off.length > 0 && h('section', h('h3', 'Take off first'), h('p', list(answer.off.map(i => game.items[i].name))), h('p.soft', 'They come on the weapon and do not fit this build. Sell them back.')),
      h('p.soft', flea && order.wants.durability ? `On the flea market, look for a weapon above ${order.wants.durability[1]} durability with these parts on it. Prices there are the day’s average.` : flea ? 'Flea market prices are the day’s average.' : 'Trader prices do not move, so this is what you will pay.'),
      !answer.sure && h('p.soft', 'There may be a slightly cheaper build: the search ran out of time.'));
  }
  parts.push(h('button.link.out', { onclick: () => go('quests', { quest: q.id }) }, 'Open the quest'));
  return parts;
}

export function drawBuild(main, sheet, order, answer, { now, setNow, first }) {
  const picture = answer && !answer.none ? tree(answer) : null;
  redraw(main, h('header.bar', h('h1', { title: game.items[order.weapon].name }, game.items[order.weapon].short),
    pick([[true, 'With what you can buy now'], [false, 'With everything unlocked']], now, setNow, 'reach'),
    game.guns[order.weapon] && h('button.link', { 'data-k': 'rounds', onclick: () => go('arms', { gun: order.weapon }) }, 'Rounds it fires')),
    picture || (answer ? empty('No build found', 'No choice of parts on sale meets this order. Prices and offers change, so look again after a restock.')
      : h('div.trying', h('p.soft', 'Trying parts on, one combination after another.'), h('div.track', h('i')))));
  redraw(sheet, ticket(order, answer));
  if (first) enter(sheet.children, { y: 12, step: 40 });
  picture?.arrive();
}
