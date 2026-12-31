// The pictures of people.js, put to use: the big bill of a boss and the small face for lists and maps.
import { h } from './dom.js';
import { people, guards, yard } from './people.js';
import { stack } from './letters.js';

// Which kind of guard each one is. Everybody else has a drawing of their own.
const GUARD = {
  followerBully: 'bare', followerSanitar: 'medic', followerKojaniy: 'hooded', followerGluharAssault: 'helmet', followerGluharScout: 'bare', followerGluharSecurity: 'heavy',
  followerBoar: 'helmet', followerBoarClose1: 'beard', followerBoarClose2: 'dome', bossBoarSniper: 'hooded', followerKolontayAssault: 'bare', followerKolontaySecurity: 'visor',
  followerPovadyr: 'gas', followerPovadyrPhantom: 'ghost', followerBullyBlackDiv: 'heavy', followerWedgeLab: 'heavy',
};
const who = id => people[id] || guards[GUARD[id]] || guards.bare;
const svg = (kind, box, inner, fit) => `<svg class="${kind}" viewBox="${box}" preserveAspectRatio="${fit}" aria-hidden="true">${inner}</svg>`;

// Drawn once and kept, because lists show dozens of them.
const kept = new Map();
export function badge(id, size = 34) {
  const p = who(id);
  if (!kept.has(p)) kept.set(p, p.face ? svg('', '-74 -86 148 148', p.face, 'xMidYMid') : svg('', p.crop, p.art(), 'xMidYMid'));
  const n = h('span.badge', { style: { width: `${size}px`, height: `${size}px` } });
  n.innerHTML = kept.get(p);
  return n;
}

// The glow of the old bills: a disc whose edge is ruled into tapering lines.
export const glow = () => {
  let d = '';
  for (let i = 0; i < 46; i++) {
    const y = 8 + i * 9.4, e = Math.sqrt(Math.max(0, 1 - ((y - 215) / 235) ** 2)), long = 60 + ((i * 37) % 11) * 16, t = 3.4 * Math.max(.35, e);
    for (const side of [-1, 1]) { const x = 330 + side * 204 * e; d += `M${x - side * 30} ${y - t}L${x + side * long} ${y}L${x - side * 30} ${y + t}Z`; }
  }
  return d;
};
const moon = `<g transform="translate(-84 0)"><ellipse cx="330" cy="215" rx="204" ry="236" fill="var(--p)"/><path d="${glow()}" fill="var(--p)"/></g>`;

export function poster(id, name, ...words) {
  const p = who(id), scene = h('div.scene'), title = h('h1', { 'aria-label': name });
  scene.innerHTML = svg('back', '0 0 480 430', moon + yard(id), 'xMidYMid slice') + svg('who', p.bill, p.art(), 'xMidYMin slice')
    + '<svg class="frame" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d="M7 0H100L93 100H0Z" vector-effect="non-scaling-stroke"/></svg>';
  title.innerHTML = stack(name, 300, 92);
  return h('header.poster', scene, h('div.words', title, words));
}
