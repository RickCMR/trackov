// Rounds of a caliber or of one weapon, laid out along a line whose stops are the armour classes.
import { h, s, redraw, glyph, number, list } from './dom.js';
import { enter, move, travel, calm } from './motion.js';
import { game } from './data.js';
import { icon, photo, pick, empty, seller } from './parts.js';
import { cartridge } from './cartridge.js';

const TALL = 292, FLOOR = 236, TOP = 22, LEFT = 46, RIGHT = 104;
export const near = p => Math.round(p * 20) * 5;
export const cells = chances => h('span.cells', chances.map((p, i) => h('i', {
  style: { '--p': `${Math.round(p * 100)}%` }, 'data-strong': p > .5, title: `${near(p)}% against a new class ${i + 1} plate`,
}, near(p) || '')));

const traits = r => [
  r.pellets > 1 && `${r.pellets} pellets of ${r.damage}`, r.bits >= .3 && `breaks up ${Math.round(r.bits * 100)}%`,
  r.recoil && Math.abs(r.recoil) >= .02 && `recoil ${r.recoil > 0 ? '+' : '−'}${Math.round(Math.abs(r.recoil) * 100)}%`,
  r.speed && r.speed < 335 && 'subsonic', r.tracer && 'tracer',
];

const strength = r => r.damage * r.pellets;

// Everyone who has a round: the ones open to you first, the rest with an empty emblem.
const who = (r, most = 9, link = true) => (r.ways.length ? h('span.sellers', r.ways.slice(0, most).map(w => seller(w, { link }))) : h('span.soft', 'Only found in raid'));

// The order of the list. Asking for the same one again turns it around.
const order = { by: 'power', up: false };
try { Object.assign(order, JSON.parse(localStorage.getItem('ammo-order'))); } catch { /* first visit */ }
const SORTS = { power: r => r.power, damage: strength };
const hardest = (a, b) => b.power - a.power || strength(b) - strength(a);
function inOrder(rows, calibers) {
  const way = order.up ? -1 : 1, by = SORTS[order.by];
  if (by) return [...rows].sort((a, b) => way * (by(b) - by(a)) || hardest(a, b));
  const name = r => calibers[r.caliber].name;
  return [...rows].sort((a, b) => way * name(a).localeCompare(name(b), 'en', { numeric: true }) || hardest(a, b));
}

// The chart -------------------------------------------------------------------
const pen = document.createElement('canvas').getContext('2d');
export function labels(rounds, width, ticks, { left = LEFT - 30, floor = FLOOR - 4, line } = {}) {
  pen.font = '600 14px Bahnschrift, "Segoe UI", sans-serif';
  const taken = [...rounds.map(r => [r.x - 9, r.y - 9, r.x + 9, r.y + 9]), ...ticks.map(y => [0, y - 9, 37, y + 9])];
  for (const r of rounds) {
    const w = pen.measureText(r.text).width + 6;
    // On a line the text goes above or below it, never across.
    const spots = line ? [[r.x - w / 2, r.y - 29], [r.x - w / 2, r.y + 11], [r.x - 6, r.y - 29], [r.x - 6, r.y + 11], [r.x + 6 - w, r.y - 29], [r.x + 6 - w, r.y + 11]] : [[r.x + 12, r.y - 9], [r.x - 12 - w, r.y - 9], [r.x - w / 2, r.y - 29], [r.x - w / 2, r.y + 11],
      [r.x + 8, r.y - 27], [r.x + 8, r.y + 9], [r.x - 8 - w, r.y - 27], [r.x - 8 - w, r.y + 9]];
    const free = spots.find(([x, y]) => x > left && x + w < width && y > 0 && y + 18 < floor && !taken.some(b => x < b[2] && x + w > b[0] && y < b[3] && y + 18 > b[1]));
    r.spot = free || spots[0]; r.quiet = !free;
    if (free) taken.push([free[0], free[1], free[0] + w, free[1] + 18]);
  }
}

export function chart(rounds, width, everything, toRow) {
  const far = Math.max(66, ...rounds.map(r => r.power + 4)), hard = Math.max(...rounds.map(strength)), soft = Math.min(...rounds.map(strength));
  const x = p => LEFT + p / far * (width - LEFT - RIGHT);
  // Pistol rounds next to shotgun shells only fit on a scale that doubles; within one caliber plain steps do.
  const doubling = hard > soft * 4, bend = doubling ? Math.log2 : d => d, ticks = [];
  const low = doubling ? soft * .75 : Math.max(0, soft - (hard - soft) * .16 - 6), high = doubling ? hard * 1.2 : hard + (hard - soft) * .1 + 6;
  const y = d => FLOOR - 18 - (bend(d) - bend(low)) / (bend(high) - bend(low)) * (FLOOR - 18 - TOP);
  const step = [5, 10, 20, 25, 50, 100, 200, 250, 500].find(n => (high - low) / n <= 4.5) || 1000;
  if (doubling) for (let d = 25; d <= high; d *= 2) { if (d >= low) ticks.push(d); }
  else for (let d = Math.ceil(low / step) * step; d <= high; d += step) ticks.push(d);
  const marks = rounds.map(r => ({ r, x: x(r.power), y: y(strength(r)), text: everything ? r.name : r.label })).sort((a, b) => !!b.r.now - !!a.r.now || b.r.power - a.r.power);
  labels(marks, width, ticks.map(y));
  const hint = h('div.plate.sign', { hidden: true });
  const box = h('figure.yard', { style: { height: `${TALL}px` }, 'aria-label': 'Damage against penetration' },
    s('svg', { width, height: TALL, 'aria-hidden': 'true' },
      ticks.map(d => s('path', { d: `M${LEFT} ${y(d)}H${width}`, class: 'tie' })),
      [1, 2, 3, 4, 5, 6].map(k => s('path', { d: `M${x(k * 10)} ${TOP - 8}V${FLOOR}`, class: 'tie' })),
      s('path', { d: `M${LEFT} ${FLOOR}H${width}`, class: 'axis' })),
    ticks.map(d => h('span.tick-text', { style: { top: `${y(d)}px` } }, number(d))),
    h('span.axis-name', { style: { left: `${LEFT}px` } }, 'Damage'), h('span.axis-name.end', 'Penetration'),
    marks.some(m => !m.r.now) && h('span.axis-name.sorts', h('i.sort', { 'data-now': true }), 'You can get it now', h('i.sort', { 'data-now': false }), 'Not yet'),
    [1, 2, 3, 4, 5, 6].map(k => h('span.class-stop', { style: { left: `${x(k * 10)}px`, top: `${FLOOR}px` } }, h('i'), `Class ${k}`)),
    marks.map(m => h('button.shell', { 'data-round': m.r.id, 'data-now': !!m.r.now, 'data-quiet': m.quiet, 'aria-label': `${m.r.name}, damage ${strength(m.r)}, penetration ${m.r.power}`,
      style: { left: `${m.x}px`, top: `${m.y}px` }, onclick: () => toRow(m.r.id), onpointerenter: () => show(m), onfocus: () => show(m), onpointerleave: hide, onblur: hide },
      h('span.bead'), h('span.label', { style: { left: `${m.spot[0] - m.x}px`, top: `${m.spot[1] - m.y}px` } }, m.text))),
    hint);
  function show({ r, x: left, y: top }) {
    hint.replaceChildren(h('b', r.name), h('p', `Damage ${r.pellets > 1 ? `${r.pellets} × ${r.damage}` : r.damage}, penetration ${r.power}`), who(r, 3, false));
    hint.hidden = false;
    hint.style.transform = `translate(${Math.min(left + 16, width - hint.offsetWidth)}px, ${top + 16 + hint.offsetHeight > TALL + 40 ? top - 14 - hint.offsetHeight : top + 16}px)`;
  }
  function hide() { hint.hidden = true; }
  box.arrive = () => { // each round rides in along the line to its own penetration
    if (calm.matches) return;
    for (const m of marks) {
      const node = box.querySelector(`[data-round="${m.r.id}"]`);
      move(node, { transform: [`translate(${LEFT - m.x}px, ${FLOOR - m.y}px)`, `translate(0, ${FLOOR - m.y}px)`, 'none'], offset: [0, .55, 1] }, { duration: 760, delay: 40 + m.r.power * 3 });
      move(node.lastChild, { opacity: [0, 1] }, { duration: 260, delay: 620 + m.r.power * 3 });
    }
  };
  return box;
}

// The page ---------------------------------------------------------------------
const mine = { family: true, gun: false }; // a weapon shows all it can fire, and marks what you can get
let asked = null;
export function drawAmmo(main, data, caliber, { first, again, gun, showGun }) {
  const family = data.calibers[caliber], g = data.guns[gun], view = g ? 'gun' : 'family', short_ = id => data.guns[id].label;
  const kin = data.ammo.filter(r => !family || r.caliber === caliber), fits = new Set(g?.rounds);
  const all = g ? data.ammo.filter(r => fits.has(r.id)) : kin, near_ = all.filter(r => r.now), single = !!(g || family);
  if (single && order.by === 'caliber') Object.assign(order, { by: 'power', up: false }); // there is only one here
  const rows = inOrder(mine[view] ? near_ : all, data.calibers);
  const toRow = id => {
    if (!all.some(r => r.id === id)) return;
    if (!rows.some(r => r.id === id)) { mine[view] = false; asked = id; again(); return; }
    const row = main.querySelector(`.round[data-id="${id}"]`);
    row?.scrollIntoView({ block: 'center', behavior: calm.matches ? 'auto' : 'smooth' });
    if (row) move(row, { backgroundColor: ['var(--lift)', 'var(--lift)', 'transparent'] }, { duration: 1400, easing: 'ease' });
  };
  const picky = r => !g && family && r.refused.length > 0 && `not for the ${list(r.refused.map(short_))}`;
  const row = r => h('div.round', { 'data-id': r.id, 'data-off': !r.now },
    h('span.makes', h('i.sort', { 'data-now': !!r.now, title: r.now ? 'You can get it now' : 'Not yet' }), icon(r.id), h('span', h('b', family ? r.label : r.name), h('span.soft', [...traits(r), picky(r)].filter(Boolean).join(', ')))),
    h('span.n', strength(r)), h('span.n', r.power), cells(r.through),
    who(r));
  const sortBy = (id, text) => h('button.by', { 'data-k': `sort-${id}`, 'aria-pressed': String(order.by === id), title: `Sort by ${id === 'power' ? 'penetration' : id}`, onclick: () => {
    Object.assign(order, { by: id, up: order.by === id && !order.up });
    try { localStorage.setItem('ammo-order', JSON.stringify(order)); } catch { /* not kept */ }
    again();
  } }, text, h('i', { 'data-up': order.up }, glyph('down')));
  const listed = () => {
    if (order.by !== 'caliber') return rows.map(row);
    return rows.map((r, i) => [r.caliber !== rows[i - 1]?.caliber && h('h2.caliber', { 'data-id': `caliber-${r.caliber}` }, cartridge(r.caliber, 1.5), data.calibers[r.caliber].name), row(r)]);
  };
  let picture;
  const fill = () => {
    const width = Math.max(480, main.clientWidth - 72);
    const shown = (family ? all : rows).filter(r => r.damage > 1);
    picture = shown.length ? chart(shown, width, !family, toRow) : null;
    const reach = pick([[true, 'You can get now', near_.length], [false, 'All', all.length]], mine[view], v => { mine[view] = v; again(); }, 'reach');
    const under = !g && family?.under && game.items[family.under].short;
    redraw(main,
      g ? h('header.held', h('span.plate', photo(g)), h('div',
          h('button.link.back', { 'data-k': 'back', onclick: () => showGun(null) }, glyph('back'), `All ${family.name} weapons`),
          h('h1', game.items[g.id].name), reach))
        : h('header.bar', h('h1', family ? family.name : 'Every caliber'), family && cartridge(caliber, 2.2), reach),
      h('p.soft.cash', g ? all.length === kin.length ? `Fires every ${family.name} round. ` : `Fires ${all.length} of the ${kin.length} ${family.name} rounds. ` : !family ? 'Everything you can buy, barter or craft today. '
        : under ? family.guns.length ? `The ${under}, mounted under a rifle, fires them too. ` : `Fired by the ${under}, mounted under a rifle. ` : family.guns.length > 1 ? 'Pick a weapon to see only what it fires. ' : '',
        'A round to the right of a stop goes through that armor class more often than not.'),
      !g && family?.guns.length > 0 && h('div.plate.rack', { role: 'group', 'aria-label': 'Weapons' }, family.guns.map(id => h('button.gun', { 'data-k': `gun-${id}`, title: game.items[id].name, onclick: () => showGun(id) }, photo(data.guns[id]), h('span', short_(id))))),
      picture,
      rows.length ? [
        h('div.round.heads', single ? h('span', 'Round') : sortBy('caliber', 'Caliber'), sortBy('damage', 'Damage'), sortBy('power', 'Penetration'), h('span.cells', { title: 'Chance to go through a new plate of each class' }, [1, 2, 3, 4, 5, 6].map(k => h('i', k))), h('span', 'Where, and price each')),
        listed(),
        h('p.soft.source', 'Under each class, the chance in % that one round goes through a new plate. It is an estimate: the formula was worked out by players, because the game does not publish its own. Worn plates let more through.'),
      ] : empty('None within reach yet', 'Raise trader loyalty or build up the hideout. You can still see what each round does.',
        h('button.act.wall-act', { onclick: () => { mine[view] = false; again(); } }, 'Show all of them'), 'rounds'));
  };
  if (first) {
    fill(); picture?.arrive();
    enter(main.querySelectorAll('.gun'), { step: 16, limit: 21, x: -14, y: 0 }); enter(main.querySelectorAll('.round'), { step: 14, limit: 22, delay: 160 });
    if (g && !calm.matches) move(main.querySelector('.held .photo'), { opacity: [0, 1], transform: ['translateX(-46px)', 'none'] }, { duration: 620 });
  } else travel(main, fill);
  if (asked) { const id = asked; asked = null; toRow(id); }
}
export const seekRound = id => { asked = id; mine.family = false; };
