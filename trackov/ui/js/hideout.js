import { h, redraw, glyph, duration, plural, list, number } from './dom.js';
import { enter, travel, move, SPRING } from './motion.js';
import { game, you, change, haveOf, hold, reason } from './data.js';
import { icon, stepper } from './parts.js';

let root, main, sheet, chosen = null;
const ORDER = { ready: 0, gather: 1, blocked: 2, finished: 3 };
const MONEY = { '5449016a4bdc2d6f028b456f': '₽', '5696686a4bdc2da3298b456a': '$', '569668774bdc2da2298b4568': '€' };

function says(id) {
  const now = you.stations[id];
  if (now.status === 'finished') return 'Finished';
  if (now.status === 'ready') return `Ready for level ${now.level + 1}`;
  if (now.status === 'gather') return `${plural(now.missing, 'item')} to find`;
  return `Needs ${reason(now.why[0])}${now.why.length > 1 ? ` and ${now.why.length - 1} more` : ''}`;
}

function draw(first) {
  const all = Object.values(game.hideout).sort((a, b) => ORDER[you.stations[a.id].status] - ORDER[you.stations[b.id].status] || a.name.localeCompare(b.name));
  const built = all.reduce((n, x) => n + you.stations[x.id].level, 0), total = all.reduce((n, x) => n + x.levels.length, 0);
  const fill = () => redraw(main,
    h('header.bar', h('h1', 'Hideout'), h('span.soft', `${built} of ${total} levels built`)),
    h('div.stations', all.map(x => {
      const now = you.stations[x.id];
      return h('button.station', { 'data-id': x.id, 'data-status': now.status, 'data-k': x.id, 'aria-current': chosen === x.id ? 'true' : null, onclick: () => open(x.id) },
        h('img', { src: `/img/station-${x.slug}.png`, alt: '', draggable: 'false', onerror: e => { e.currentTarget.style.visibility = 'hidden'; } }),
        h('span.name', x.name), h('span.say', { title: says(x.id) }, says(x.id)),
        h('span.stops', { style: { '--n': x.levels.length } }, x.levels.map((l, i) => h('i', { 'data-on': i < now.level, 'data-next': i === now.level }))));
    })));
  if (first) { fill(); enter(main.querySelectorAll('.station'), { step: 16, limit: 26 }); } else travel(main, fill);
}

function drawSheet() {
  if (!chosen) return;
  const x = game.hideout[chosen], now = you.stations[chosen], step = x.levels[now.level];
  const have = n => haveOf(n.item, n.fir);
  redraw(sheet,
    h('header.sheet-head', h('p', 'Hideout', h('button.step', { 'aria-label': 'Close', onclick: shut }, glyph('cross'))),
      h('h2', x.name), h('p.verdict', now.level ? `Level ${now.level} of ${x.levels.length}` : 'Not built')),
    step ? [
      step.text && h('p.soft', step.text),
      now.why.length > 0 && h('section', h('h3', `Before level ${step.level}`), h('ul.why', now.why.map(w => h('li', w.kind === 'station' ? h('button.link', { onclick: () => open(w.station) }, reason(w)) : reason(w))))),
      step.skills.length > 0 && h('p.soft.aside', `Also needs ${list(step.skills.map(k => `${k.name} ${k.level}`))}.`),
      step.items.length > 0 && h('section', h('h3', `For level ${step.level}`), h('ul.things', step.items.map(n => h('li', { 'data-full': MONEY[n.item] || have(n) >= n.count },
        icon(n.item, { small: true }), h('span', game.items[n.item].name, n.fir && h('span.soft', ', found in raid')),
        MONEY[n.item] ? h('b', `${MONEY[n.item]}${number(n.count)}`)
          : stepper(have(n), { text: `${have(n)}/${n.count}`, label: game.items[n.item].name, k: `i-${n.item}`, min: n.fir ? 0 : haveOf(n.item, true), set: count => hold(n.item, n.fir, count) }))))),
      h('p.soft.aside', step.seconds ? `Takes ${duration(step.seconds)} to build.` : 'Builds at once.'),
    ] : h('p.soft', 'Every level is built.'),
    h('div.acts',
      step && h(`button.act${now.status === 'ready' ? '' : '.quiet'}`, { 'data-k': 'build', title: now.status === 'ready' ? '' : 'Marks it as built anyway', onclick: () => change({ op: 'hideout', id: chosen, level: now.level + 1 }) }, `${now.status === 'ready' ? 'Build' : 'Mark as built:'} level ${step.level}`),
      now.level > now.least && h('button.link', { 'data-k': 'lower', title: 'What it took to build comes back', onclick: () => change({ op: 'hideout', id: chosen, level: now.level - 1 }) }, 'One level back')));
}

function open(id) {
  const hidden = !chosen; chosen = id;
  main.querySelectorAll('.station').forEach(n => n.dataset.id === id ? n.setAttribute('aria-current', 'true') : n.removeAttribute('aria-current'));
  drawSheet(); sheet.scrollTop = 0; root.classList.add('with-sheet');
  if (hidden) move(sheet, { opacity: [0, 1], transform: ['translateX(36px)', 'none'] }, { duration: 420 }); else enter(sheet.children, { y: 8, step: 26 });
}
function shut() { chosen = null; root.classList.remove('with-sheet'); main.querySelector('[aria-current]')?.removeAttribute('aria-current'); }

export default {
  mount(node, params) {
    root = node; main = h('div.main.scroll'); sheet = h('aside.plate.sheet.scroll', { 'aria-label': 'Station' });
    root.append(main, sheet);
    const again = params.station || chosen || Object.keys(game.hideout).sort((a, b) => ORDER[you.stations[a].status] - ORDER[you.stations[b].status])[0];
    chosen = null; draw(true); open(again);
  },
  arrive(params) { if (params.station) open(params.station); },
  update({ op }) {
    const levels = new Map([...main.querySelectorAll('.station')].map(n => [n.dataset.id, n.querySelectorAll('[data-on="true"]').length]));
    draw(false);
    if (op === 'hideout') for (const n of main.querySelectorAll('.station')) {
      const on = n.querySelectorAll('[data-on="true"]');
      if (on.length > levels.get(n.dataset.id)) move(on[on.length - 1], { transform: ['scale(0)', 'none'] }, { duration: 560, delay: 160, easing: SPRING });
    }
    drawSheet();
  },
  escape: shut,
  leave() {},
};
