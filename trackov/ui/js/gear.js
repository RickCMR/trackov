// What to wear: each kind of gear along the lines of its armor class, or by how much it carries.
import { h, s, redraw, number, plural, list } from './dom.js';
import { enter, move, travel, calm } from './motion.js';
import { game } from './data.js';
import { cost, icon, pick, empty, seller } from './parts.js';
import { labels } from './ammo.js';
import { mark } from './marks.js';
import { badge } from './faces.js';

const TORSO = ['Chest', 'Back', 'Sides', 'Neck', 'Arms', 'Groin'], SKULL = ['Top', 'Nape', 'Ears', 'Eyes', 'Jaw'];
export const SORTS = {
  armor: { name: 'Body armor', zones: TORSO, by: 'speed' }, vests: { name: 'Armored rigs', zones: TORSO, by: 'speed' },
  helmets: { name: 'Helmets', zones: SKULL, by: 'ergo' }, masks: { name: 'Face masks', zones: SKULL, by: 'ergo' },
  plates: { name: 'Plates', zones: ['Class'], by: 'speed' }, rigs: { name: 'Chest rigs', by: 'speed' }, packs: { name: 'Backpacks', by: 'speed' },
};
const LOSS = { speed: 'Slower by', ergo: 'Handling loss' };
const HEARING = { None: 'Clear', Low: 'Dulled', High: 'Poor' };
const loss = n => (n ? `${(-n * 100).toFixed(1).replace(/\.0$/, '')}%` : '0%');
const LEFT = 74, RIGHT = 158, ROW = 54, TOP = 40;

// The chart -------------------------------------------------------------------
function chart(rows, sort, width, bosses, toRow) {
  const name = r => game.items[r.id].short;
  const { by, zones } = SORTS[sort], armor = !!zones, far = Math.max(.02, ...rows.map(r => -r[by])) * 1.06;
  const end = width - (armor ? RIGHT : 70), x = n => LEFT + 14 + Math.max(0, -n) / far * (end - LEFT - 30);
  const classes = armor ? [...new Set(rows.map(r => r.class))].filter(Boolean).sort((a, b) => b - a) : [];
  const most = Math.max(...rows.map(r => r.cells || 0)), floor = armor ? TOP + classes.length * ROW : TOP + 210;
  const y = r => (armor ? TOP + 14 + classes.indexOf(r.class) * ROW : floor - 20 - (r.cells / most) * (floor - TOP - 20));
  const step = most > 40 ? 10 : 5, ticks = armor ? [] : Array.from({ length: Math.floor(most / step) + 1 }, (_, i) => i * step);
  const lineY = n => floor - 20 - n / most * (floor - TOP - 20);
  // Things that would lie on top of each other share a stop.
  const marks = [];
  for (const r of [...rows].filter(r => !armor || r.class).sort((a, b) => !!b.now - !!a.now)) {
    const at = [x(r[by]), y(r)], same = marks.find(m => Math.abs(m.x - at[0]) < 13 && Math.abs(m.y - at[1]) < 13);
    if (same) same.all.push(r); else marks.push({ x: at[0], y: at[1], all: [r] });
  }
  for (const m of marks) m.text = `${name(m.all[0])}${m.all.length > 1 ? ` +${m.all.length - 1}` : ''}`;
  labels(marks, end + 8, [], { left: LEFT - 10, floor: floor + 6, line: armor });
  const hint = h('div.plate.sign', { hidden: true });
  const say = (left, top, ...content) => {
    hint.replaceChildren(...content); hint.hidden = false;
    hint.style.transform = `translate(${Math.min(left + 16, width - hint.offsetWidth)}px, ${top + 16 + hint.offsetHeight > floor + 60 ? Math.max(0, top - 14 - hint.offsetHeight) : top + 16}px)`;
  };
  const hide = () => { hint.hidden = true; };
  const share = far > .1 ? .04 : far > .05 ? .02 : far > .025 ? .01 : .005, feet = Array.from({ length: Math.floor(far / share) + 1 }, (_, i) => i * share);
  const held = k => bosses.filter(b => b.pierce && b.pierce[k - 1] < .5), known = bosses.filter(b => b.pierce);
  const box = h('figure.yard.wear', { style: { height: `${floor + 34}px` }, 'aria-label': `${SORTS[sort].name} by ${armor ? 'armor class' : 'room'} and weight on you` },
    s('svg', { width, height: floor + 34, 'aria-hidden': 'true' },
      feet.map(n => s('path', { d: `M${x(-n)} ${TOP - 8}V${floor}`, class: 'tie' })),
      ticks.map(n => s('path', { d: `M${LEFT} ${lineY(n)}H${end}`, class: 'tie' })),
      armor ? classes.map((k, i) => s('path', { d: `M${LEFT} ${TOP + 14 + i * ROW}H${end}`, class: 'track-line' })) : s('path', { d: `M${LEFT} ${floor}H${end}`, class: 'axis' })),
    armor && classes.map((k, i) => h('span.line-name', { style: { top: `${TOP + 14 + i * ROW}px` } }, `Class ${k}`)),
    ticks.map(n => h('span.tick-text', { style: { top: `${lineY(n)}px`, width: `${LEFT - 14}px` } }, n)),
    h('span.axis-name', { style: { left: `${LEFT}px` } }, armor ? '' : 'Cells inside'),
    feet.map(n => h('span.foot', { style: { left: `${x(-n)}px`, top: `${floor + 6}px` } }, loss(-n))),
    h('span.foot-name', { style: { top: `${floor + 6}px`, right: `${width - end}px` } }, LOSS[by]),
    armor && known.length > 0 && [h('span.axis-name', { style: { left: `${end + 16}px`, width: `${RIGHT - 16}px` } }, 'Stops most shots of'), classes.map((k, i) => {
      const some = held(k), top = TOP + 14 + i * ROW, tellAll = () => say(end - 130, top, h('b', some.length ? `New class ${k} stops most shots of` : `Class ${k} stops most shots of no boss`), some.length > 0 && h('div.crew', some.map(b => badge(b.id, 34))), some.length > 0 && h('p', list(some.map(b => b.name))));
      return h('button.holds', { style: { left: `${end + 16}px`, top: `${top}px` }, 'data-none': !some.length, onpointerenter: tellAll, onfocus: tellAll, onpointerleave: hide, onblur: hide }, h('b', some.length), ` of ${known.length} bosses`);
    })],
    marks.map(m => { const r = m.all[0], show = () => say(m.x, m.y, ...m.all.slice(0, 7).map(q => h('p', h('b', q.name), h('span.soft', ` ${q.now ? cost(q.now) : q.next ? 'not yet' : 'only found in raid'}`))), m.all.length > 7 && h('p.soft', `And ${m.all.length - 7} more`));
      return h('button.shell', { 'data-gear': r.id, 'data-now': m.all.some(q => q.now), 'data-quiet': m.quiet, 'data-many': m.all.length > 1, 'aria-label': m.all.map(q => q.name).join(', '), style: { left: `${m.x}px`, top: `${m.y}px` },
        onclick: () => toRow(r.id), onpointerenter: show, onfocus: show, onpointerleave: hide, onblur: hide }, h('span.bead'), h('span.label', { style: { left: `${m.spot[0] - m.x}px`, top: `${m.spot[1] - m.y}px` } }, m.text)); }),
    hint);
  box.arrive = () => {
    if (calm.matches) return;
    box.querySelectorAll('.track-line').forEach((n, i) => move(n, { strokeDasharray: [`0 ${width}`, `${width} 0`] }, { duration: 620, delay: i * 40 }));
    marks.forEach(m => {
      const node = box.querySelector(`[data-gear="${m.all[0].id}"]`), late = 60 + (m.x - LEFT) / width * 460;
      move(node, { transform: [`translateX(${LEFT - m.x}px)`, 'none'] }, { duration: 620, delay: late * .5 });
      move(node.lastChild, { opacity: [0, 1] }, { duration: 260, delay: 420 + late });
    });
  };
  return box;
}

// The pockets, as they look when you open it.
function pockets(grids) {
  const cell = 7, gap = 3, wide = 92;
  let x = 0, y = 0, tall = 0, right = 0;
  const boxes = grids.map(([w, t]) => {
    if (x && x + w * cell > wide) { x = 0; y += tall + gap; tall = 0; }
    const at = [x, y, w, t]; x += w * cell + gap; tall = Math.max(tall, t * cell); right = Math.max(right, x - gap);
    return at;
  });
  return s('svg', { class: 'pockets', width: right + 1, height: y + tall + 1, 'aria-hidden': 'true' }, boxes.map(([a, b, w, t]) =>
    s('path', { d: [`M${a + .5} ${b + .5}h${w * cell}v${t * cell}h${-w * cell}z`, ...Array.from({ length: w - 1 }, (_, i) => `M${a + .5 + (i + 1) * cell} ${b + .5}v${t * cell}`), ...Array.from({ length: t - 1 }, (_, i) => `M${a + .5} ${b + .5 + (i + 1) * cell}h${w * cell}`)].join('') })));
}

// The page ---------------------------------------------------------------------
const TINT = [0, 14, 26, 42, 62, 80, 100];
const zone = (n, name) => h('i', { style: { '--p': `${TINT[n] || 0}%` }, 'data-strong': n > 3, title: n ? `${name}: class ${n}` : `${name}: nothing` }, n || '');
let mine = true, asked = null;
export const seekGear = id => { asked = id; mine = false; };

export function drawGear(main, data, sort, { first, again }) {
  const { zones, by } = SORTS[sort], all = data.gear.filter(r => r.sort === sort), near = all.filter(r => r.now), rows = mine ? near : all, head = zones && zones.length === 5;
  const toRow = id => {
    if (!all.some(r => r.id === id)) return;
    if (!rows.some(r => r.id === id)) { mine = false; asked = id; again(); return; }
    const row = main.querySelector(`.wearable[data-id="${id}"]`);
    row?.scrollIntoView({ block: 'center', behavior: calm.matches ? 'auto' : 'smooth' });
    if (row) move(row, { backgroundColor: ['var(--lift)', 'var(--lift)', 'transparent'] }, { duration: 1400, easing: 'ease' });
  };
  const notes = r => [r.finishes.length > 1 && plural(r.finishes.length, 'finish', 'finishes'), r.usual.length > 0 && `with ${list([...new Set(r.usual)].map(i => game.items[i].short))}`, sort === 'vests' && r.cells && plural(r.cells, 'cell'), r.headset === false && 'no headset under it'];
  const without = r => (r.plated ? 'Without plates' : 'Without the extras');
  const get = r => (r.now
    ? [h('span.sellers', seller(r.now)), r.now.bare && h('span.soft', `${without(r)}${r.cloth ? `, so class ${r.cloth}` : ''}`)]
    : r.next ? [h('span.sellers', seller(r.next)), r.next.bare && h('span.soft', without(r))] : h('span.soft', 'Only found in raid'));
  const row = r => h('div.round.wearable', { 'data-id': r.id, 'data-off': !r.now, 'data-kind': zones ? 'armor' : 'bag' },
    h('span.makes', h('i.sort', { 'data-now': !!r.now, title: r.now ? 'You can get it now' : 'Not yet' }), icon(r.id), h('span', h('b', r.name), h('span.soft', notes(r).filter(Boolean).join(', ')))),
    zones ? [h('span.n', number(r.durability || 0)), h('span.cells', { style: { '--n': zones.length } }, zones.map(name => zone(zones.length === 1 ? r.class : r.covers.find(([part]) => part === name)?.[1] || 0, name)))]
      : [h('span', pockets(r.grids)), h('span.n', number(r.cells || 0), h('span.soft', `takes ${r.w * r.h}`))],
    h('span.n', loss(r[by])), h('span.n', head ? HEARING[r.hearing] || 'Clear' : `${r.weight} kg`), h('span.get', get(r)));
  let picture;
  const fill = () => {
    picture = all.length ? chart(all, sort, Math.max(480, main.clientWidth - 72), data.bosses.filter(b => b.group === 'boss'), toRow) : null;
    redraw(main,
      h('header.bar', h('h1.marked', mark(sort, 34), SORTS[sort].name), pick([[true, 'You can get now', near.length], [false, 'All', all.length]], mine, v => { mine = v; again(); }, 'reach')),
      h('p.soft.cash', !zones ? 'The higher, the more it carries; the further right, the more it slows you down.' : sort === 'plates' ? 'Plates go into the pockets of a carrier. Most fit the front and the back; the small ones go on the sides.'
        : head ? 'The further right, the more it gets in the way of your aim.' : 'The further right, the more it slows you down. Plates only cover the middle of the chest and the back; around them there is softer cloth.'),
      picture,
      rows.length ? [
        h('div.round.wearable.heads', { 'data-kind': zones ? 'armor' : 'bag' }, h('span', 'Name'),
          zones ? [h('span.n', 'Durability'), h('span.cells', { style: { '--n': zones.length }, title: 'Armor class on each part of the body' }, zones.map(z => h('i', z)))] : [h('span', 'Pockets'), h('span.n', 'Cells')],
          h('span.n', LOSS[by]), h('span.n', head ? 'Hearing' : 'Weight'), h('span', 'Price')),
        rows.map(row),
        zones && h('p.soft.source', 'A boss counts as stopped when new armor of that class holds more than half of the shots from their usual weapons. It is an estimate, with the same formula as the rounds; worn armor lets more through.'),
      ] : empty('None within reach yet', 'Raise trader loyalty or wait for the flea market. You can still compare them all.', h('button.act.wall-act', { onclick: () => { mine = false; again(); } }, 'Show all of them'), sort));
  };
  if (first) { fill(); picture?.arrive(); enter(main.querySelectorAll('.wearable'), { step: 14, limit: 22, delay: 160 }); } else travel(main, fill);
  if (asked) { const id = asked; asked = null; toRow(id); }
}
