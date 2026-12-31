// The menu: eight marks down the side, a red block that runs between them and the name of the page standing on end.
import { h, s, plural, number } from './dom.js';
import { move, SPRING } from './motion.js';
import { game, you, taken } from './data.js';
import { section } from './icons.js';
import { word, reset } from './type.js';

export const NAMES = ['raid', 'quests', 'hideout', 'stash', 'market', 'arms', 'traders', 'journal'];
export const title = name => name === 'wall' ? 'Trackov' : name[0].toUpperCase() + name.slice(1);

// What each section has to say right now: a short figure and a sentence.
export function news() {
  const quests = Object.values(you.quests), open = Object.keys(you.quests).filter(taken).length, done = quests.filter(q => q.status === 'done').length;
  const ready = Object.entries(you.stations).filter(([, x]) => x.status === 'ready').map(([id]) => game.hideout[id].name);
  const trip = you.plan.trips[0], goals = trip.quests.reduce((n, q) => n + q.objectives.length, 0), keep = you.needs.rows.filter(r => r.have < r.need).length;
  const met = Object.entries(you.profile.loyalty).filter(([id, n]) => n > 0 && game.traders[id]?.levels.length > 1).length;
  return {
    raid: [game.maps[trip.id].name, trip.quests.length ? `${plural(goals, 'objective')} for ${plural(trip.quests.length, 'quest')}` : you.plan.trips.some(t => t.quests.length) ? 'Your quests are on maps still locked' : 'No open quest needs a raid'],
    quests: [open, `${plural(open, 'quest')} open, ${done} finished`],
    hideout: [ready.length || '', ready.length ? `${ready[0]} can be built${ready.length > 1 ? `, and ${ready.length - 1} more` : ''}` : 'Nothing ready to build'],
    stash: [keep || '', keep ? `${plural(keep, 'item')} to keep` : 'Nothing to keep'],
    market: ['', 'What pays today'],
    arms: [number(Object.keys(game.bosses).length), `Ammo, builds and ${Object.keys(game.bosses).length} bosses`],
    traders: [met, `${plural(met, 'trader')} unlocked`],
    journal: ['', 'Every raid you played'],
  };
}

const logo = (size = 30) => s('svg', { class: 'logo', viewBox: '48 48 160 166', width: size, height: size, 'aria-hidden': 'true' }, s('path', { d: 'M48 48H208V75H141V114A50.500 50.500 0 1 1 115 114V75H48ZM128 139A24 24 0 1 0 128 187A24 24 0 1 0 128 139Z', fill: 'currentColor' }));
const current = (host, name) => host.querySelectorAll('[data-page]').forEach(b => b.dataset.page === name ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current'));

export const menu = {
  draw(host, { go, desk }) {
    host.replaceChildren();
    this.block = h('i.block'); this.upright = h('span.on-end');
    this.list = h('ol', this.block, NAMES.map(n => h('li', h('button.stop', { 'data-page': n, 'aria-label': title(n), onclick: () => go(n) }, section(n, 31), h('span.flag', word(title(n)), h('span.count', { 'data-figure': n }))))));
    this.home = h('button.mark', { 'aria-label': 'Back to the wall', title: 'Press 0', onclick: () => go('wall') }, logo(38));
    host.append(this.home, h('nav.column', { 'aria-label': 'Sections' }, this.list), h('div.upright', this.upright), desk);
  },
  // The red block runs between the marks, and up to the sign when you are at the wall.
  mark(name, animate) {
    const tall = this.list.children[1].offsetHeight || 50, head = this.home.offsetHeight, i = NAMES.indexOf(name), from = Number(this.block.dataset.i ?? i);
    const top = n => n < 0 ? -head : n * tall, end = n => n < 0 ? 0 : (n + 1) * tall, at = (a, b) => `translateY(${a}px) scaleY(${(b - a) / tall})`;
    current(this.list, name); this.home.toggleAttribute('data-on', i < 0); this.block.dataset.i = i; this.block.style.transform = at(top(i), end(i));
    if (animate && from !== i) {
      move(this.block, [{ transform: at(top(from), end(from)), easing: 'cubic-bezier(.5, 0, .4, 1)' }, { transform: at(Math.min(top(from), top(i)), Math.max(end(from), end(i))), offset: .42, easing: 'cubic-bezier(.2, .8, .2, 1)' }, { transform: at(top(i), end(i)) }], { duration: 454 + Math.abs(from - i) * 24, easing: 'linear' });
      move(i < 0 ? this.home.firstChild : this.list.children[i + 1].querySelector('.section-mark'), { transform: ['scale(.6)', 'none'] }, { duration: 560, delay: 160, easing: SPRING });
    }
    reset(this.upright, title(name), { delay: animate ? 80 : 0, step: 34 });
  },
  counts() { const all = news(); for (const n of this.list.querySelectorAll('[data-figure]')) n.textContent = all[n.dataset.figure][0]; },
};
