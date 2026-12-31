// The wall of posters: one per section, each with what it has to say today.
import { h, plural } from './dom.js';
import { move, calm } from './motion.js';
import { game, you, get } from './data.js';
import { section } from './icons.js';
import { word, compose } from './type.js';
import { mark, bullet } from './marks.js';
import { cover, uncover } from './sweep.js';
import { people, yard } from './people.js';
import { glow } from './faces.js';
import { NAMES, news, title } from './menu.js';

const RAILS = 'cubic-bezier(.7, 0, .13, 1)', stage = document.querySelector('#stage');
const picture = markup => { const n = h('div.art'); n.innerHTML = markup; return n; };
const svg = (box, inner, fit = 'xMidYMid slice') => `<svg viewBox="${box}" preserveAspectRatio="${fit}" aria-hidden="true">${inner}</svg>`;
const ART = {
  raid: () => { const n = picture(svg('0 0 480 430', `<g transform="translate(-84 0)"><ellipse cx="330" cy="215" rx="204" ry="236" fill="var(--p)"/><path class="rays" d="${glow()}" fill="var(--p)"/></g><g class="rise"></g><g class="slow">${yard('bossTagilla')}</g>`)); const m = mark(you.plan.trips[0].id, 250); m.setAttribute('x', 122); m.setAttribute('y', 78); m.style.color = 'var(--k)'; n.querySelector('.rise').append(m); return n; },
  quests: () => picture(svg('0 0 468 264', '<g class="slow" fill="none" stroke="var(--k)" stroke-width="14"><path d="M-30 118H118L176 60H234M118 118L160 160H520"/><path d="M234 40V80"/></g><g class="rise">' + [[58, 118], [200, 60], [212, 160], [300, 160], [388, 160]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="16" fill="var(--p)"/><circle cx="${x}" cy="${y}" r="7" fill="var(--k)"/>`).join('') + '</g>', 'xMinYMid slice')),
  arms: () => picture(svg('70 6 330 520', `<g class="rise">${people.bossKilla.art()}</g>`, 'xMidYMin slice')),
  hideout: () => picture(svg('0 0 300 200', '<path class="slow" fill="var(--p)" d="M0 200V120L60 76V120L120 76V120L180 76V120L200 106V20H232V200Z"/><path fill="var(--k)" d="M20 140H46V164H20ZM66 140H92V164H66ZM112 140H138V164H112Z"/><path class="rise" fill="var(--r)" d="M158 140H184V200H158Z"/>', 'xMinYMax slice')),
  stash: () => picture(svg('0 0 200 200', '<path class="slow" d="M60 200V70H190V200" fill="var(--k)"/><g class="rise"><path d="M84 94H166V176H84Z" fill="var(--p)"/><path d="M84 160L150 94H166V110L100 176H84Z" fill="var(--r)"/></g>', 'xMaxYMax slice')),
  market: () => picture(svg('0 0 240 200', '<path class="rise" fill="var(--p)" d="M130 14L168 62H146V128H114V62H92Z"/><path class="drop" fill="var(--k)" d="M196 128L158 80H180V14H212V80H234Z"/>', 'xMaxYMin meet')),
  traders: () => { const n = h('div.art.crowd'); n.append(...Object.values(game.traders).filter(t => t.levels.length > 1).slice(0, 8).map(t => h('span', { 'data-line': t.slug }, bullet(t.slug, 52)))); return n; },
  journal: () => picture(svg('0 0 300 200', [...Array(9)].map((_, i) => `<path class="slat" fill="var(--p)" d="M${40 + (i * 53) % 90} ${22 + i * 20}L320 ${17 + i * 20}V${27 + i * 20}Z"/>`).join(''), 'xMaxYMid slice')),
};

let root;
export default {
  mount(node) {
    root = node; const all = news();
    const tile = (n, i) => h('button.bill-of', { 'data-page': n, onclick: () => document.dispatchEvent(new CustomEvent('go', { detail: { page: n } })) },
      ART[n](), h('span.words', word(title(n)), n === 'raid' ? h('b', all.raid[0]) : null, h('span.says', n === 'hideout' && all.hideout[0] ? `${all.hideout[0]} to build` : all[n][1])), n === 'quests' ? word(String(all.quests[0]), 'huge') : null, h('span.no', i + 1));
    root.append(h('div.wall-grid', NAMES.map(tile)));
    get('/api/raids').then(({ raids }) => { const n = root.querySelector('[data-page="journal"] .says'); const all = raids.filter(r => r.outcome !== 'cut'); if (n && all.length) n.textContent = `${plural(all.length, 'raid')} played`; }).catch(() => {});
    if (root.dataset.from || calm.matches) return;
    const ways = ['-104%, 0', '0, -104%', '0, 104%', '0, 104%', '-104%, 0', '104%, 0', '0, 104%', '104%, 0'];
    root.querySelectorAll('.bill-of').forEach((n, i) => {
      move(n, { clipPath: ['inset(0 0 100% 0)', 'inset(0 0 0% 0)'] }, { duration: 10 });
      move(n, { transform: [`translate(${ways[i]})`, 'none'] }, { duration: 620, delay: i * 48, easing: RAILS });
      compose(n, { delay: 360 + i * 48, step: 18 });
    });
  },
  update() { const from = root; from.replaceChildren(); from.dataset.from = 'same'; this.mount(from); },
};

const inset = (n, box) => { const a = n.getBoundingClientRect(), b = box.getBoundingClientRect(); return `inset(${a.top - b.top}px ${b.right - a.right}px ${b.bottom - a.bottom}px ${a.left - b.left}px)`; };
const done = a => a.finished.catch(() => {});
// A whole wall of cream would dazzle at night, so those posters turn red on the way.
const ink = tile => ['stash', 'arms', 'traders'].includes(tile.dataset.page) ? 'var(--band)' : getComputedStyle(tile).backgroundColor;
// Into a section: its poster fills the wall and lifts.
export async function grow(old, name, swap) {
  const tile = old?.querySelector(`[data-page="${name}"]`);
  if (!tile || calm.matches) { old?.remove(); swap(); return; }
  const fill = h('i.fill', { style: { background: ink(tile) } }), start = inset(tile, stage);
  tile.querySelectorAll('.words, .no, .huge').forEach(n => move(n, { opacity: [1, 0] }, { duration: 120, fill: 'forwards' }));
  stage.append(fill);
  await done(fill.animate({ clipPath: [start, 'inset(0px 0px 0px 0px)'] }, { duration: 420, easing: RAILS, fill: 'both' }));
  old.remove(); swap(); const away = uncover(1, null, ink(tile)); fill.remove();
  await away;
}
// And back: the page folds into its poster.
export async function shrink(old, name, swap) {
  if (!old || calm.matches) { old?.remove(); swap(); return; }
  const fill = h('i.fill'), fresh = swap('same'), tile = fresh.querySelector(`[data-page="${name}"]`);
  fill.style.background = ink(tile); old.classList.add('covering'); stage.append(old);
  const box = await cover(-1, ink(tile)); stage.append(fill); box.remove();
  old.remove();
  compose(tile, { delay: 260 });
  await done(fill.animate({ clipPath: ['inset(0px 0px 0px 0px)', inset(tile, stage)] }, { duration: 460, easing: RAILS, fill: 'both' }));
  await done(fill.animate({ opacity: [1, 0] }, { duration: 160, fill: 'both' })); fill.remove();
}
