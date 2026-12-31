// Each trader is a line whose stations are the loyalty levels, and the quests that pay reputation are the stops between.
import { h, glyph, redraw, plural, number, short } from './dom.js';
import { enter, move, calm, SPRING } from './motion.js';
import { game, you, change, get, quest, trader, lineOf, statusOf, tell, karma, signed } from './data.js';
import { icon, photo, stepper } from './parts.js';
import { bullet, mark } from './marks.js';
import { openItem } from './item.js';

const go = (page, detail) => document.dispatchEvent(new CustomEvent('go', { detail: { page, ...detail } }));
const LEFT = 26, RIGHT = 118, RAIL = 62;
const rep = signed;
const called = id => game.items[id].short.replace(/ Default$/, '');
let root, side, main, data = null, chosen = null, step = null, turn = 0, open = new Set(), width = 0, watcher;

const now = () => data.traders.find(t => t.id === chosen);
const target = t => Math.min(t.now + 1, t.steps.length);

function drawSide(first) {
  const row = t => {
    const line = trader(t.id), next = t.steps[t.now], before = t.steps[t.now - 1]?.standing || 0;
    const share = next ? Math.max(0, Math.min(1, next.standing > before ? (t.standing - before) / (next.standing - before) : 0)) : 1;
    return h('button.track-row.marked', { 'data-line': line.slug, 'data-k': `t-${line.slug}`, 'aria-current': chosen === t.id ? 'true' : null, onclick: () => see(t.id) },
      h('span.art', bullet(line.slug, 28)), h('span.name', line.name), h('span.n', t.now ? `${t.now}/${t.steps.length}` : 'Not met'), h('span.track', h('i', { style: { transform: `scaleX(${share})` } })));
  };
  redraw(side, h('p.total', h('b', data.traders.reduce((n, t) => n + t.now, 0)), ` of ${data.traders.reduce((n, t) => n + t.steps.length, 0)} loyalty levels`), data.traders.map(row),
    h('button.track-row.marked.after', { 'data-line': 'fence', 'data-k': 't-fence', 'aria-current': chosen === data.fence.id ? 'true' : null, onclick: () => see(data.fence.id) },
      h('span.art', bullet('fence', 28)), h('span.name', trader(data.fence.id).name), h('span.n', rep(data.fence.standing)), h('span.track', h('i', { style: { transform: `scaleX(${share(data.fence.standing)})` } }))),
    h('p.soft.aside-note', 'Fence goes by what you do as a Scav. The rest have a single level.'));
  if (first) enter(side.children, { step: 24, x: -10, y: 0 });
}

// The line --------------------------------------------------------------------
function ladder(t) {
  const line = trader(t.id), n = t.steps.length, gap = (width - LEFT - RIGHT) / (n - 1), at = i => LEFT + i * gap;
  const x = standing => {
    const i = t.steps.findIndex((p, k) => k && standing < p.standing);
    if (i < 0) return at(n - 1);
    const a = t.steps[i - 1].standing, b = t.steps[i].standing;
    return at(i - 1) + Math.max(0, standing - a) / (b - a) * gap;
  };
  const here = x(t.standing), path = t.steps[n - 1].path?.rows || [];
  const hint = h('div.plate.sign', { hidden: true });
  const tellAll = (q, left) => {
    hint.replaceChildren(h('b', quest(q.quest).name), h('p', `+${rep(q.gain)}, which takes you to ${rep(q.total)}`), h('p.soft', when(q))); hint.hidden = false;
    hint.style.transform = `translate(${Math.min(left + 10, width - hint.offsetWidth)}px, ${RAIL + 18}px)`;
  };
  const hide = () => { hint.hidden = true; };
  const box = h('div.ladder', { 'data-line': line.slug },
    h('span.rail', { style: { left: `${LEFT}px`, width: `${at(n - 1) - LEFT}px` } }, h('i', { style: { transform: `scaleX(${(here - LEFT) / (at(n - 1) - LEFT)})` } })),
    path.map(q => { const left = x(q.total); return left < at(n - 1) - 12 && h('button.pay', { style: { left: `${left}px` }, 'data-status': statusOf(q.quest), 'data-k': `pay-${q.quest}`, 'aria-label': `${quest(q.quest).name}, +${rep(q.gain)}`, onclick: () => go('quests', { quest: q.quest }),
      onpointerenter: () => tellAll(q, left), onfocus: () => tellAll(q, left), onpointerleave: hide, onblur: hide }); }),
    t.steps.map((p, i) => h('button.stage', { style: { left: `${at(i)}px` }, 'data-on': p.level <= t.now, 'aria-pressed': String(step === p.level), 'data-k': `stage-${p.level}`, onclick: () => { step = p.level; draw(false, true); } },
      h('span.bead'), h('b', `Loyalty ${p.level}`), h('span.soft', p.player > 1 || p.standing > 0 ? `Level ${p.player}, ${rep(p.standing)}` : 'From the start'))),
    h('span.here', { style: { transform: `translateX(${here}px)` } }, h('span', { 'data-side': here > width - 150 ? 'left' : 'right' }, `You, ${rep(t.standing)}`)),
    hint);
  box.arrive = () => {
    if (calm.matches) return;
    move(box.querySelector('.rail i'), { transform: ['scaleX(0)', box.querySelector('.rail i').style.transform] }, { duration: 760 });
    move(box.querySelector('.here'), { transform: [`translateX(${LEFT}px)`, `translateX(${here}px)`] }, { duration: 760 });
    box.querySelectorAll('.stage .bead').forEach((b, i) => move(b, { transform: ['scale(0)', 'none'] }, { duration: 480, delay: 90 + i * 110, easing: SPRING }));
    box.querySelectorAll('.pay').forEach((b, i) => move(b, { opacity: [0, 1], transform: ['scale(0)', 'none'] }, { duration: 300, delay: 240 + i * 16 }));
  };
  return box;
}

const when = q => {
  const status = statusOf(q.quest), level = quest(q.quest).opens_at;
  if (status === 'open') return 'Open now';
  if (status === 'hidden') return 'Check in game';
  return [level > you.profile.level && `from level ${level}`, q.waits > 0 && `after ${plural(q.waits, 'more quest')}`].filter(Boolean).join(', ').replace(/^./, c => c.toUpperCase()) || 'Next in line';
};

// What it takes -----------------------------------------------------------------
function climb(t, p) {
  const name = trader(t.id).name, level = you.profile.level, left = p.standing - t.standing;
  const mark = (good, what, more) => h('li', { 'data-good': good }, h('span.mark-off', good && glyph('check')), h('span', h('b', what), h('span.soft', more)));
  const head = h('h2', p.level <= t.now ? `You have loyalty ${p.level}` : `To reach loyalty ${p.level}`);
  if (!t.now && p.level === 1) {
    const by = Object.values(game.tasks).filter(q => q.rewards.traders.includes(t.id) && statusOf(q.id) !== 'other');
    return [head, h('p', `You have not met ${name} yet. ${by.length ? '' : trader(t.id).opens}`), h('button.act.wall-act', { 'data-k': 'met', onclick: () => change({ op: 'trader', id: t.id, level: 1 }) }, 'We have met'), by.length > 0 && h('ul.pays', by.slice(0, 3).map(q => h('li', jump(q.id, 'introduces you'))))];
  }
  const rows = p.path?.rows || [], some = open.has('path') ? rows : rows.slice(0, 9);
  return [head,
    p.level > t.now && h('ul.marks', mark(level >= p.player, `Level ${p.player}`, level >= p.player ? `You are ${level}` : `${plural(p.player - level, 'level')} to go`), mark(left <= 1e-9, `Reputation ${rep(p.standing)}`, left <= 1e-9 ? `You have ${rep(t.standing)}` : `${rep(left)} to go`)),
    p.met && p.level === t.now + 1 && h('div.ready', h('p', `That should do. Visit ${name} in game to see it.`), h('button.act.wall-act', { 'data-k': 'raise', onclick: () => change({ op: 'trader', id: t.id, level: p.level }) }, `I have loyalty ${p.level}`)),
    rows.length > 0 && h('section', h('h3', p.path.reached ? `${plural(rows.length, 'quest')} would bring the reputation` : 'Quests that bring reputation'), h('ul.pays', some.map(q => h('li', jump(q.quest, when(q)), h('b', `+${rep(q.gain)}`)))),
      rows.length > some.length && h('button.link', { 'data-k': 'more-path', onclick: () => { open.add('path'); draw(false); } }, `Show ${rows.length - some.length} more`)),
    p.path && !p.path.reached && h('p.soft', `All of them together take you to ${rep(p.path.ends)}. The rest has to come from something else in game.`),
    (p.quests.length > 0 || p.stations.length > 0) && h('section', h('h3', 'Waiting for it'), h('ul.pays', p.quests.map(q => h('li', jump(q))), p.stations.map(([id, n]) => h('li', h('button.jump', { onclick: () => go('hideout', { station: id }) }, h('span.ring'), h('span', `${game.hideout[id].name} ${n}`, h('span.soft', ', hideout')))))))];
}
const jump = (id, extra) => h('button.jump', { 'data-line': lineOf(id), 'data-status': statusOf(id), onclick: () => go('quests', { quest: id }) }, h('span.ring'), h('span', quest(id).name, extra && h('span.soft', extra)));

// What it opens -------------------------------------------------------------------
function shelf(t, p, g) {
  const key = `${t.id}-${p.level}-${g.id}`, fresh = g.rows.filter(r => r.new).length, most = g.id === 'parts' ? 6 : 12, some = open.has(key) ? g.rows : g.rows.slice(0, most);
  return h('section.shelf-of', h('h3.marked', mark(g.id, 22), g.title, h('span.soft', p.level > t.now && fresh ? fresh === g.rows.length ? `${fresh}, none of them within reach today` : `${g.rows.length}, ${fresh} not within reach today` : number(g.rows.length))),
    h('div.goods', { 'data-of': g.id }, some.map(r => h('button.good', { 'data-new': r.new, title: `${game.items[r.id].name}${r.how === 'barter' ? ', by barter' : ''}${r.task ? `, after ${quest(r.task)?.name}` : ''}`, 'data-k': `g-${key}-${r.id}`, onclick: () => openItem(r.id) },
      g.id === 'weapons' ? photo({ photo: r.id, label: called(r.id) }, 'chalk') : icon(r.id, { small: true }), h('span', h('span.name', called(r.id)), h('span.soft', r.how === 'barter' ? 'Barter' : short(r.price), r.task && ', after a quest'))))),
    g.rows.length > some.length && h('button.link', { 'data-k': `more-${key}`, onclick: () => { open.add(key); draw(false); } }, `Show ${g.rows.length - some.length} more`));
}

// The reputation as the game shows it, written by hand.
const figure = (id, value) => h('input', { type: 'text', inputmode: 'decimal', value: rep(value), 'aria-label': `${trader(id).name} reputation`, 'data-k': 'rep', spellcheck: 'false',
  onkeydown: e => { if (e.key === 'Enter') e.target.blur(); if (e.key === 'Escape') { e.target.value = rep(value); e.target.blur(); } },
  onblur: e => { const n = Number(e.target.value.trim().replace(',', '.').replace('−', '-')); if (e.target.value.trim() && Math.abs(n) <= 20) { if (Math.abs(n - value) > .004) change({ op: 'standing', id, value: Math.round(n * 100) / 100 }); } else e.target.value = rep(value); } });

// Fence: one line with zero near the middle ----------------------------------------
const LOW = -7, HIGH = 6;
const share = n => Math.max(0, Math.min(1, (n - LOW) / (HIGH - LOW)));
const band = n => Math.max(LOW, Math.min(HIGH, Math.floor(n + 1e-9)));
function drawFence(first, step_) {
  const f = data.fence, gap = (width - LEFT - 40) / (HIGH - LOW), at = n => LEFT + (Math.max(LOW, Math.min(HIGH, n)) - LOW) * gap, here = at(f.standing), zero = at(0);
  const b = f.bands.find(x => x.from === step) || f.bands.find(x => x.from === 0), wants = n => f.quests.filter(q => q.value === n && !['done', 'failed', 'other'].includes(statusOf(q.quest)));
  const line = h('div.ladder.both', { 'data-line': 'fence' },
    h('span.rail', { style: { left: `${LEFT}px`, width: `${at(HIGH) - LEFT}px` } }, h('i.span', { style: { left: `${Math.min(zero, here) - LEFT}px`, width: `${Math.abs(here - zero)}px` } })),
    f.bands.map(x => h('button.stage', { style: { left: `${at(x.from)}px` }, 'data-on': x.from === 0 || (x.from > 0 ? f.standing >= x.from : f.standing <= x.from), 'data-asks': wants(x.from).length > 0, 'aria-pressed': String(step === x.from), 'data-k': `stage-${x.from}`, onclick: () => { step = x.from; draw(false, true); } },
      h('span.bead'), h('b', rep(x.from)), wants(x.from).length > 0 && h('span.soft', plural(wants(x.from).length, 'quest')))),
    h('span.here', { style: { transform: `translateX(${here}px)` } }, h('span', { 'data-side': here > width - 150 ? 'left' : 'right' }, `You, ${rep(f.standing)}`)));
  const off = n => (n === 1 ? 'As usual' : n < 1 ? `${Math.round((1 - n) * 100)}% less` : `${Math.round((n - 1) * 100)}% more`);
  const open = f.quests.filter(q => statusOf(q.quest) !== 'other'), effect = (name, value) => [h('dt', name), h('dd', value)];
  redraw(main, h('header.bar', { 'data-line': 'fence' }, h('h1.marked', bullet('fence', 46), trader(f.id).name), h('label.loyal.rep', 'Reputation', figure(f.id, f.standing))),
    h('p.soft.cash', f.told ? 'Reputation starts from the figure you wrote and grows with the quests you finish.' : 'The game logs do not tell this one. Copy the figure you see next to Fence in game, and again when it moves.'),
    line,
    h('div.climb', h('div.take', h('h2', 'Quests that go by it'), h('ul.pays', open.map(q => h('li', jump(q.quest, ['done', 'failed'].includes(statusOf(q.quest)) ? 'finished' : karma({ ...q, trader: f.id }).replace(/^\S+ reputation /, '').replace(/^./, c => c.toUpperCase())), statusOf(q.quest) === 'open' && h('b', 'Open')))),
        h('p.soft', 'Those below zero are Fence’s way back for whoever crossed him. You never need them otherwise.')),
      h('div.gives', h('h2', `Life at ${rep(b.from)}`), h('dl.prices.life',
        effect('Wait between Scav runs', off(b.cooldown)), effect('What Fence charges', off(b.price)), effect('Price of paid exits', off(b.extract)), effect('Exits open to your Scav', b.exits),
        effect('Scavs', b.scavs ? 'Shoot you on sight' : 'Leave your Scav alone'), effect('Bosses', b.bosses ? 'Shoot your Scav' : 'Leave your Scav alone'), effect('BTR', b.btr ? 'Takes you' : 'Will not take you')))));
  if (first) {
    if (!calm.matches) { move(line.querySelector('.here'), { transform: [`translateX(${zero}px)`, `translateX(${here}px)`] }, { duration: 760 }); line.querySelectorAll('.bead').forEach((n, i) => move(n, { transform: ['scale(0)', 'none'] }, { duration: 460, delay: 60 + Math.abs(i + LOW) * 45, easing: SPRING })); }
    enter(main.querySelectorAll('.take > *, .life > *'), { step: 26, delay: 160 });
  } else if (step_) enter(main.querySelectorAll('.life > *'), { step: 14 });
}

function draw(first, step_) {
  width = Math.max(520, main.clientWidth - 72);
  if (chosen === data.fence.id) { drawFence(first, step_); return; }
  const t = now(), line = trader(t.id), p = t.steps.find(x => x.level === step) || t.steps[0];
  const picture = ladder(t);
  redraw(main, h('header.bar', { 'data-line': line.slug }, h('h1.marked', bullet(line.slug, 46), line.name),
      h('span.loyal', 'Loyalty', stepper(t.now, { max: t.steps.length, text: t.now || 'Not met', label: `${line.name} loyalty`, k: 'loyal', set: level => change({ op: 'trader', id: t.id, level }) })),
      h('label.loyal.rep', 'Reputation', figure(t.id, t.standing))),
    h('p.soft.cash', t.told ? 'Reputation starts from the figure you wrote and grows with the quests you finish.' : 'Reputation is added up from the quests you finished. If the game shows something else, write it here.'),
    picture,
    h('div.climb', h('div.take', climb(t, p)), h('div.gives', h('h2', `What loyalty ${p.level} opens`), p.goods.length ? p.goods.map(g => shelf(t, p, g)) : h('p.soft', 'Nothing new on the shelves.'))));
  if (first) { picture.arrive(); enter(main.querySelectorAll('.take > *'), { step: 40, delay: 160 }); enter(main.querySelectorAll('.good'), { step: 9, limit: 40, delay: 200 }); }
  else if (step_) { enter(main.querySelectorAll('.take > *'), { step: 30 }); enter(main.querySelectorAll('.good'), { step: 7, limit: 40 }); }
}

const begin = () => (chosen === data.fence.id ? band(data.fence.standing) : target(now()));
function see(id) { chosen = id; step = begin(); open.clear(); main.scrollTop = 0; drawSide(); draw(true); }

async function load(first) {
  const mine = ++turn, was = data && chosen && now()?.now;
  try {
    const found = await get('/api/traders'); if (mine !== turn) return;
    data = found; Object.assign(game.items, found.items);
    chosen = chosen === data.fence.id || data.traders.some(t => t.id === chosen) ? chosen : data.traders[0].id;
    if (first || now()?.now !== was || !now()) step = begin();
    drawSide(first);
    const writing = main.contains(document.activeElement) && document.activeElement.closest('.rep');
    if (writing) writing.querySelector('input').addEventListener('blur', () => setTimeout(() => root.isConnected && draw(false)), { once: true }); else draw(first);
    if (!first && was != null && now()?.now > was) move(main.querySelectorAll('.stage .bead')[now().now - 1], { transform: ['scale(1)', 'scale(1.6)', 'none'] }, { duration: 620 });
  } catch (error) { tell('error', error.message); }
}

export default {
  mount(node, params) {
    root = node; side = h('div.side.scroll'); main = h('div.main.scroll'); root.append(side, main);
    chosen = params.trader || chosen; load(true);
    watcher = new ResizeObserver(() => { if (data && Math.abs(Math.max(520, main.clientWidth - 72) - width) > 2) draw(false); });
    watcher.observe(main);
  },
  arrive(params) { if (params.trader && data) see(params.trader); },
  update() { load(false); },
  prices() { load(false); },
  leave() { turn++; watcher?.disconnect(); },
};
