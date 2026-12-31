import { h, redraw, glyph, number, plural, list, roubles, short } from './dom.js';
import { enter, travel, move, SPRING } from './motion.js';
import { game, you, get, holdRow as set, quest, lineOf } from './data.js';
import { pick, stepper, empty, nameless } from './parts.js';
import { openItem } from './item.js';
import { keep, who } from './keep.js';
import { openCount } from './count.js';

const CELL = 60;
const TITLES = ['Needed now', 'Needed soon', 'Needed later'];
const CASH = { '5449016a4bdc2d6f028b456f': '₽', '5696686a4bdc2da3298b456a': '$', '569668774bdc2da2298b4568': '€' };
let root, main, sheet, reach = 0, fir = false, chosen = null, watcher, columns = 0, spare = [];

const go = (page, detail) => document.dispatchEvent(new CustomEvent('go', { detail: { page, ...detail } }));
const rows = () => you.needs.rows;
const size = r => { const i = game.items[r.items[0]]; return r.of > 1 ? [1, 1] : [i.w, i.h]; };
const enough = r => r.have >= r.need;

// First fit, row by row: the same way you would pack them yourself.
function pack(items, width) {
  const taken = [];
  const free = (x, y, w, t) => { for (let j = y; j < y + t; j++) for (let i = x; i < x + w; i++) if (taken[j]?.[i]) return false; return true; };
  let height = 0;
  const out = items.map(r => {
    const [w, t] = size(r), wide = Math.min(w, width);
    for (let y = 0; ; y++) for (let x = 0; x + wide <= width; x++) if (free(x, y, wide, t)) {
      for (let j = y; j < y + t; j++) { taken[j] ??= []; for (let i = x; i < x + wide; i++) taken[j][i] = true; }
      height = Math.max(height, y + t);
      return { r, x, y, w: wide, t };
    }
  });
  return { out, height };
}

function tile({ r, x, y, w, t }) {
  const item = game.items[r.items[0]], full = enough(r);
  const img = h('img', { alt: '', draggable: 'false', loading: 'lazy', onload: () => img.classList.add('in'), onerror: () => nameless(img, item) });
  img.src = `/img/${item.id}-grid-image.webp`;
  if (img.complete && img.naturalWidth) img.classList.add('in');
  const next = keep({ needs: [r] })?.for[0], owner = next && who(next), level = next?.kind === 'quest' && quest(next.id).opens_at > you.profile.level && quest(next.id).opens_at;
  const title = (r.of > 1 ? `Any of ${r.of}: ${list(r.items.slice(0, 4).map(i => game.items[i].name))}` : item.name) + (owner ? `, for ${owner.name}: ${owner.more}` : '');
  let have = r.have; // quick clicks add up before the page is drawn again
  const turn = (e, by) => { have = Math.max(r.extra, have + by * (e.shiftKey ? 10 : 1)); set(r, have); };
  return h('div.tile', { 'data-id': r.key, 'data-full': full, 'data-any': r.of > 1, 'aria-current': chosen === r.key ? 'true' : null, style: { left: `${x * CELL}px`, top: `${y * CELL}px`, width: `${w * CELL}px`, height: `${t * CELL}px` } },
    h('button.face', { title, 'aria-label': title, 'data-k': `f-${r.key}`, onclick: () => open(r.key) }, img, r.fir && h('span.fir', { title: 'Must be found in raid' }, glyph('check')), owner && h('span.whose', { 'data-line': owner.line, 'data-narrow': !!level && w < 2 }, level && h('b', `Lv ${level}`))),
    h('span.n', full ? number(r.need) : `${number(r.have)}/${number(r.need)}`),
    h('span.turn',
      h('button', { 'aria-label': `One less ${title}`, 'data-k': `l-${r.key}`, disabled: r.have <= r.extra, onclick: e => turn(e, -1) }, glyph('minus')),
      h('button', { 'aria-label': `One more ${title}`, 'data-k': `m-${r.key}`, onclick: e => turn(e, 1) }, glyph('plus'))));
}

// What you have and nobody asks for: a thing, how many, and what they bring.
const left = ({ r, x, y, w, t }) => {
  const item = game.items[r.items[0]], img = h('img', { alt: '', draggable: 'false', loading: 'lazy', onload: () => img.classList.add('in'), onerror: () => nameless(img, item) });
  img.src = `/img/${item.id}-grid-image.webp`;
  if (img.complete && img.naturalWidth) img.classList.add('in');
  const title = `${item.name}: ${r.to ? `${roubles(r.net)}${r.count > 1 ? ' each' : ''}, ${r.to === 'flea' ? 'flea market' : game.traders[r.to].name}` : 'nobody buys it'}${r.raid ? '. Quests want it found in raid' : ''}`;
  return h('div.tile.left', { 'data-id': `spare-${item.id}`, style: { left: `${x * CELL}px`, top: `${y * CELL}px`, width: `${w * CELL}px`, height: `${t * CELL}px` } },
    h('button.face', { title, 'aria-label': title, 'data-k': `s-${item.id}`, onclick: () => openItem(item.id) }, img), r.count > 1 && h('span.n', number(r.count)));
};
async function loadSpare() {
  const answer = await get('/api/spare').catch(() => null);
  if (!answer || !root?.isConnected) return;
  Object.assign(game.items, answer.items);
  const next = answer.rows.map(r => ({ ...r, items: [r.item], of: 1, key: `spare-${r.item}` }));
  if (JSON.stringify(next) === JSON.stringify(spare)) return;
  spare = next; draw(false);
}

function draw(first) {
  columns = Math.max(6, Math.floor((main.clientWidth - 72) / CELL));
  const wanted = rows().filter(r => r.when <= reach && (!fir || r.fir));
  const cells = list_ => list_.reduce((n, r) => n + size(r)[0] * size(r)[1], 0);
  const groups = TITLES.map((title, when) => ({ title, items: wanted.filter(r => r.when === when && !enough(r)) }));
  groups.push({ title: 'You have these', items: wanted.filter(enough), have: true });
  const cash = Object.entries(you.needs.cash).map(([id, n]) => `${CASH[id]}${number(n)}`);
  const count = when => rows().filter(r => r.when <= when && !enough(r)).length;
  const fill = () => redraw(main,
    h('header.bar', h('h1', 'Keep these'),
      pick([[0, 'Now', count(0)], [1, 'And soon', count(1)], [2, 'Everything', count(2)]], reach, v => { reach = v; draw(false); }, 'reach'),
      pick([[false, 'Any origin'], [true, 'Found in raid only']], fir, v => { fir = v; draw(false); }, 'origin'),
      h('button.act.wall-act.push', { 'data-k': 'count', onclick: () => openCount() }, 'Count from screenshots')),
    cash.length > 0 && h('p.soft.cash', `Open quests also ask for ${list(cash)} in cash.`),
    groups.filter(g => g.items.length).map(g => {
      const { out, height } = pack(g.items, columns);
      return h('section.shelf', h('h2', g.title, h('span.soft', `${plural(g.items.length, 'item')}, ${plural(cells(g.items), 'cell')}`)),
        h('div.grid', { style: { width: `${columns * CELL + 1}px`, height: `${height * CELL + 1}px` } }, out.map(tile)));
    }),
    spare.length > 0 && (() => {
      const { out, height } = pack(spare, columns);
      return h('section.shelf', h('h2', 'Nobody needs these', h('span.soft', `Free to sell for about ${short(spare.reduce((n, r) => n + r.net * r.count, 0))}. No quest or upgrade asks for them, but crafts and barters may.`)),
        h('div.grid', { style: { width: `${columns * CELL + 1}px`, height: `${height * CELL + 1}px` } }, out.map(left)));
    })(),
    !wanted.length && empty('Nothing to keep', fir ? 'No open quest wants found in raid items.' : 'Sell what you like: no open quest or upgrade needs an item.', null, 'stash'));
  if (first) { fill(); enter(main.querySelectorAll('.tile'), { step: 9, limit: 60, y: 14 }); } else travel(main, fill, { stagger: 1.5 });
}

function drawSheet() {
  const r = rows().find(x => x.key === chosen);
  if (!r) { shut(); return; }
  const item = game.items[r.items[0]], ways = [...r.for].sort((a, b) => a.when - b.when), names = [...new Set(r.items.map(i => game.items[i].short))];
  redraw(sheet,
    h('header.sheet-head', h('p', r.of > 1 ? `Any of ${r.of} items` : `${item.w} × ${item.h} cells`, h('button.step', { 'aria-label': 'Close', onclick: shut }, glyph('cross'))),
      h('h2', r.of > 1 ? quest(r.for[0].id).objectives.find(o => o.id === r.for[0].ref).text : item.name),
      h('p.verdict', r.fir ? 'Must be found in raid' : 'Bought or found, either works')),
    h('div.tally', stepper(r.have, { min: r.extra, text: `${number(r.have)} of ${number(r.need)}`, label: item.name, k: 'tally', set: n => set(r, n) }),
      !enough(r) && h('button.link', { 'data-k': 'all', onclick: () => set(r, r.need) }, 'I have them all')),
    names.length > 1 && h('p.soft', names.length > 12 ? `${names.slice(0, 12).join(', ')} and ${names.length - 12} more` : list(names)),
    h('section', h('h3', 'Who needs it'), h('ul.why.owners', ways.map(f => h('li',
      f.kind === 'quest'
        ? h('button.jump', { 'data-line': lineOf(f.id), onclick: () => go('quests', { quest: f.id }) }, h('span.ring'), h('span', quest(f.id).name, h('span.soft', who(f).more)))
        : h('span.jump', h('span.ring'), h('span', who(f).name, h('span.soft', who(f).more))),
      h('b', `× ${number(f.count)}`))))),
    r.of === 1 && h('button.link', { 'data-k': 'card', onclick: () => openItem(item.id) }, 'What it is worth and where to find it'));
}

function open(key) {
  const hidden = !chosen; chosen = key;
  main.querySelectorAll('.tile').forEach(n => n.dataset.id === key ? n.setAttribute('aria-current', 'true') : n.removeAttribute('aria-current'));
  drawSheet(); sheet.scrollTop = 0;
  root.classList.add('with-sheet');
  if (hidden) move(sheet, { opacity: [0, 1], transform: ['translateX(36px)', 'none'] }, { duration: 420 }); else enter(sheet.children, { y: 8, step: 26 });
}
function shut() { chosen = null; root.classList.remove('with-sheet'); main.querySelector('[aria-current]')?.removeAttribute('aria-current'); }

export default {
  mount(node) {
    root = node; main = h('div.main.scroll'); sheet = h('aside.plate.sheet.scroll', { 'aria-label': 'Item' });
    root.append(main, sheet); chosen = null; spare = []; draw(true); loadSpare();
    watcher = new ResizeObserver(() => { if (Math.max(6, Math.floor((main.clientWidth - 72) / CELL)) !== columns) draw(false); });
    watcher.observe(main);
  },
  update() {
    const had = new Set([...main.querySelectorAll('.tile[data-full="true"]')].map(n => n.dataset.id));
    draw(false);
    for (const n of main.querySelectorAll('.tile[data-full="true"]')) if (!had.has(n.dataset.id)) move(n.querySelector('.n'), { transform: ['scale(2)', 'none'] }, { duration: 520, delay: 240, easing: SPRING });
    if (chosen) drawSheet();
    loadSpare();
  },
  prices: loadSpare,
  escape: shut,
  leave() { watcher?.disconnect(); },
};
