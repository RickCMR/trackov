// A boss: where they are, what they wear, and what to bring.
import { h, s, redraw, number, plural, list } from './dom.js';
import { enter, move, calm, SPRING } from './motion.js';
import { game } from './data.js';
import { cost, icon, photo, empty, seller } from './parts.js';
import { near } from './ammo.js';
import { mark } from './marks.js';
import { badge, poster } from './faces.js';
import { compose } from './type.js';

const go = (page, detail) => document.dispatchEvent(new CustomEvent('go', { detail: { page, ...detail } }));
const percent = p => `${Math.round(p * 100)}%`;

// The figure from a door sign, cut where the game cuts it.
const BODY = [
  ['Head', 'M130 12H170L181 26V58L166 75H134L119 58V26Z', [181, 43], [226, 43]],
  ['RightArm', 'M97 84H78L60 104V216L70 228H80L88 216V124H97Z', [60, 160], [36, 160]],
  ['LeftArm', 'M203 84H222L240 104V216L230 228H220L212 216V124H203Z', [240, 190], [264, 190]],
  ['Chest', 'M101 84H199V166H101Z', [199, 110], [264, 110]],
  ['Stomach', 'M101 170H199V228H101Z', [101, 206], [36, 206]],
  ['RightLeg', 'M101 232H148V408H107Z', [106, 330], [36, 330]],
  ['LeftLeg', 'M152 232H199L193 408H152Z', [195, 330], [264, 330]],
];
const NAMES = { Head: 'Head', Chest: 'Chest', Stomach: 'Stomach', LeftArm: 'Left arm', RightArm: 'Right arm', LeftLeg: 'Left leg', RightLeg: 'Right leg' };


function figure(b) {
  const plate = (x, y, w, tall, n) => [s('rect', { x: x - w / 2, y: y - tall / 2, width: w, height: tall, rx: 0, class: 'plate-mark' }), s('text', { x, y: y + 9, class: 'plate-text' }, n)];
  return h('figure.body', s('svg', { viewBox: '0 0 300 420', 'aria-hidden': 'true' },
    BODY.map(([part, d, [ax, ay], [bx, by]]) => [s('path', { d, class: 'limb' }), s('path', { d: `M${ax} ${ay}H${bx}`, class: 'lead' })]),
    b.wall > 0 && plate(150, 124, 50, 56, b.wall), b.cover > 0 && plate(150, 43, 32, 32, b.cover)),
    BODY.map(([part, , , [x, y]]) => h('span.hp', { 'data-side': x < 150 ? 'left' : 'right', style: { left: `${x / 3}%`, top: `${y / 4.2}%` } }, h('b', b.health[part]), h('span.soft', NAMES[part]))));
}

// What one sees from above, to scale, with a Scav's over it.
const EYE = [125, 122], REACH = 104;
function wedge(far, wide) {
  const half = wide / 2 * Math.PI / 180, x = far * Math.sin(half), y = EYE[1] - far * Math.cos(half);
  return `M${EYE[0]} ${EYE[1]}L${(EYE[0] - x).toFixed(1)} ${y.toFixed(1)}A${far} ${far} 0 ${wide > 180 ? 1 : 0} 1 ${(EYE[0] + x).toFixed(1)} ${y.toFixed(1)}Z`;
}
function sight(b, { people, scav, sounds }) {
  const own = people[b.id];
  if (!own || !scav) return null;
  const [far, wide, ears] = own, scale = REACH / Math.max(far, scav[0]), same = far === scav[0] && wide === scav[1], keen = ears / scav[2];
  const [r, near_] = [far * scale, scav[0] * scale], roomy = r - near_ > 24;
  const says = (at, text, kind) => s('text', { x: EYE[0], y: EYE[1] - at, class: kind }, text);
  return h('section.senses', h('h3', 'Sees and hears'),
    h('figure', s('svg', { viewBox: '0 0 250 134', role: 'img', 'aria-label': `Sees up to ${far} m, ${wide} degrees wide. A Scav sees up to ${scav[0]} m, ${scav[1]} degrees wide.` },
      s('path', { d: wedge(r, wide), class: 'view' }), !same && s('path', { d: wedge(near_, scav[1]), class: 'scav-view' }),
      s('circle', { cx: EYE[0], cy: EYE[1], r: 6, class: 'eye' }),
      says(r + 5, `${far} m`, 'far'), !same && says(roomy ? near_ + 6 : near_ - 17, `Scav ${scav[0]} m`, 'near'))),
    h('dl.wears', h('dt', 'Sees'), h('dd', `up to ${far} m, ${wide}° wide`),
      h('dt', 'Hears'), h('dd', Math.abs(keen - 1) < .05 ? 'like a Scav' : `${Math.round(keen * 10) / 10} times as well as a Scav`),
      sounds.shot && [h('dt', 'Noise'), h('dd', `a shot carries ${number(sounds.shot)} m, a silenced one ${number(sounds.silenced)} m, a door ${number(sounds.door)} m, kicking it in ${number(sounds.breach)} m`)]),
    h('p.soft', 'From the game files, for PvE at normal difficulty. The server may use other values.'));
}

const grade = shares => shares.map(([n, p]) => `${n ? `class ${n}` : 'none'}${p < 1 ? ` ${percent(p)}` : ''}`).slice(0, 3).join(', ');

function facts(b, data, { show, showGun, toRound }) {
  const all = data.bosses, max = 1, person = id => all.find(p => p.id === id);
  const things = (title, rows, open) => rows.length > 0 && h('section', h('h3', title), h('ul.kit', rows.map(([i, p]) => { const to = open?.(i); return h('li', h(to ? 'button' : 'div', { title: game.items[i].name, onclick: to }, data.guns[i] ? photo(data.guns[i], 'chalk') : icon(i, { small: true }), h('span', game.items[i].short), h('span.soft', percent(p)))); })));
  return [
    h('section', h('h3', 'Where'), h('ul.haunts', b.places.map(p => h('li', h('button', { onclick: () => go('raid', { place: p.map }) },
      h('span.name', mark(p.map, 20), game.maps[p.map].name), h('span.n', percent(p.chance)),
      h('span.track', h('i', { style: { transform: `scaleX(${p.chance / max})` } })),
      p.spots.length > 0 && h('span.soft', list(p.spots.length > 5 ? [...p.spots.slice(0, 4).map(x => x[0]), plural(p.spots.length - 4, 'more place')] : p.spots.map(x => x[0])))))))),
    b.guards.length > 0 && h('section', h('h3', 'Comes with'), h('ul.haunts.guards', b.guards.map(g => { const p = person(g.id); return h('li', h('button', { disabled: !p, onclick: () => show(g.id) },
      badge(g.id, 42), h('span.name', g.name), h('span.n', g.least === g.most ? `× ${g.most}` : `× ${g.least} to ${g.most}`), p?.total > 0 && h('span.soft', `${number(p.total)} health, ${p.wall ? `class ${p.wall} on the chest` : 'no armor on the chest'}`))); }))),
    b.total > 0 && h('section', h('h3', 'Armor'), h('dl.wears', [['Chest', b.chest], ['Helmet', b.head], ['Face', b.face]].filter(([, x]) => x.some(([n]) => n)).map(([name, x]) => [h('dt', name), h('dd', grade(x))])),
      b.wall === 0 && b.cover === 0 && h('p.soft', 'None worth the name.')),
    things('Fights with', b.weapons.filter(([, p]) => p >= .06).slice(0, 8), i => data.guns[i] && (() => showGun(i))),
    things('Shoots', b.rounds.slice(0, 6), i => { const r = data.ammo.find(x => x.id === i); return r && (() => toRound(r)); }),
    things('May carry', b.carries.filter(([, p]) => p >= .02).slice(0, 10)),
  ];
}

function clothes(b, data, toGear) {
  const wear = data.wear[b.id];
  if (!wear) return [];
  const row = x => h('li', h('button', { onclick: () => toGear(x.id) }, icon(x.id, { small: true }),
    h('span', h('b', x.name), h('span.soft', `${cost(x)}, class ${x.class}${x.plates.length ? ` with ${list([...new Set(x.plates)].map(i => game.items[i].short))} inside` : ''}${x.find ? ', for things you find' : ''}`)),
    h('span.hits', h('b', `${Math.round(x.stops * 20) * 5}%`), h('span.soft', 'stopped'))));
  const part = (title, rows) => rows.length > 0 && h('section', h('h3', title), h('ul.bring', rows.map(row)));
  return [
    h('header.sheet-head.second', h('h2', 'What to wear'), h('p.verdict', `The share of shots from ${b.name}’s usual weapons that new armor stops.`)),
    part('On your chest now', wear.chest.now), part('On your head now', wear.head.now), part('Worth waiting for', [...wear.chest.next, ...wear.head.next]),
  ];
}

function advice(b, data, toRound) {
  const round = id => data.ammo.find(r => r.id === id);
  const row = (x, way) => { const r = round(x.id); return h('li', h('button', { onclick: () => toRound(r) }, icon(r.id, { small: true }),
    h('span', h('b', r.name), seller(r[way], { link: false })),
    h('span.hits', h('b', plural(x.hits, 'hit')), b.wall > 0 && h('span.soft', `${near(x.chance)}% through`)))); };
  const { now, next } = b.bring;
  return [
    h('header.sheet-head', h('h2', 'What to bring'), h('p.verdict', b.wall
      ? `Hits on the chest to bring down ${b.name}, for rounds that get through class ${b.wall}.`
      : `Hits on the chest to bring down ${b.name}. There is no armor on it, so damage is all that counts.`)),
    now.length > 0 ? h('section', h('h3', 'You can get now'), h('ul.bring', now.map(x => row(x, 'now'))))
      : h('p', `Nothing you can buy today gets through class ${b.wall}. ${b.cover ? 'Aim for the legs with whatever does the most damage' : 'Aim for the head: it has no armor'}.`),
    next.length > 0 && h('section', h('h3', 'Worth waiting for'), h('ul.bring', next.map(x => row(x, 'next')))),
    h('p.soft', `${now.some(x => round(x.id).pellets > 1) ? 'Shotguns count every pellet, so only from close by. ' : ''}${b.wall ? 'Only rounds that get through are counted, at the damage they do without armor. ' : ''}The chance is an estimate for a new plate.`),
  ];
}

// The bill is printed in front of you: the moon opens, its lines run out, the works rise and the figure steps in.
function unveil(sign) {
  const back = sign.querySelector('.back'), moon = back.querySelector('ellipse'), rays = back.querySelector('ellipse + path'), RAILS = 'cubic-bezier(.7, 0, .13, 1)';
  for (const n of [moon, rays]) Object.assign(n.style, { transformBox: 'fill-box', transformOrigin: '50% 50%' });
  move(moon, { transform: ['scale(0)', 'none'] }, { duration: 560, easing: RAILS });
  move(rays, { transform: ['scaleX(.5)', 'none'], opacity: [0, 1, 1] }, { duration: 760, delay: 260, easing: RAILS });
  [...back.children].slice(1).forEach(n => move(n, { transform: ['translateY(70%)', 'none'] }, { duration: 620, delay: 160, easing: RAILS }));
  move(sign.querySelector('.who'), { transform: ['translateY(101%)', 'none'] }, { duration: 680, delay: 240, easing: 'cubic-bezier(.2, .9, .2, 1)' });
  compose(sign.querySelector('h1'), { delay: 260, step: 34 });
  enter(sign.querySelectorAll('.words > p'), { y: 0, x: -22, step: 70, delay: 460 });
}

export function drawBoss(main, sheet, data, id, { show, toRound, showGun, toGear, first }) {
  const b = data.bosses.find(p => p.id === id), to = { show, showGun, toRound };
  const best = [...b.places].sort((x, y) => y.chance - x.chance)[0], sign = poster(id, b.name,
    b.total > 0 && h('p', `${number(b.total)} health in all. It ends when the head or the chest is empty.`),
    best && h('p.best', mark(best.map, 24), `${game.maps[best.map].name}, ${percent(best.chance)}`));
  redraw(main, sign,
    b.total > 0 ? h('div.boss', h('div', figure(b), (b.wall > 0 || b.cover > 0) && h('p.soft.legend', h('i'), 'Armor class in the way'), sight(b, data.senses)), h('div.facts', facts(b, data, to)))
      : h('div.boss', h('div', empty('Nobody has the numbers yet', 'There is no health or gear for this one in the game data.'), sight(b, data.senses)), h('div.facts', facts(b, data, to))));
  sheet.parentElement.classList.toggle('with-sheet', b.total > 0);
  if (b.total) redraw(sheet, advice(b, data, toRound), clothes(b, data, toGear));
  if (!first || calm.matches) return;
  unveil(sign);
  main.querySelectorAll('.limb').forEach((n, i) => move(n, { opacity: [0, 1], transform: ['translateY(10px)', 'none'] }, { duration: 360, delay: i * 40 }));
  main.querySelectorAll('.lead').forEach((n, i) => move(n, { opacity: [0, 1] }, { duration: 260, delay: 260 + i * 40 }));
  main.querySelectorAll('.plate-mark, .plate-text').forEach(n => move(n, { transform: ['scale(0)', 'none'] }, { duration: 520, delay: 380, easing: SPRING }));
  main.querySelectorAll('.senses path').forEach((n, i) => move(n, { transform: ['scale(0)', 'none'] }, { duration: 620, delay: 420 + i * 140, easing: 'cubic-bezier(.7, 0, .13, 1)' }));
  enter(main.querySelectorAll('.hp'), { y: 0, step: 40, delay: 280 });
  enter(main.querySelectorAll('.facts > *'), { step: 45, delay: 80 });
  main.querySelectorAll('.haunts .track i').forEach((n, i) => move(n, { transform: ['scaleX(0)', n.style.transform] }, { duration: 620, delay: 180 + i * 50 }));
  enter(sheet.children, { y: 12, step: 40 });
}
