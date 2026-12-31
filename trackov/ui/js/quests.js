import { h, s, redraw, number, plural, list } from './dom.js';
import { enter, move, travel, SPRING, calm } from './motion.js';
import { game, you, change, quest, trader, lineOf, statusOf, doneCount, reason, taken, locked } from './data.js';
import { pick, stepper, questSheet, empty } from './parts.js';
import { layout, STEP_X, STEP_Y, TOP } from './lines.js';
import { bullet } from './marks.js';
import { forkLine } from './keep.js';

let root, side, main, sheet, view = 'open', filter = 'open', chosen = null, drawn = null;
const shown = new Set(); // the traders whose quests that may be open are listed too

const byTrader = () => Object.values(game.traders).map(t => ({ ...t, quests: Object.values(game.tasks).filter(q => q.trader === t.id && statusOf(q.id) !== 'other') })).filter(t => t.quests.length);
const finished = quests => quests.filter(q => statusOf(q.id) === 'done').length;

function drawSide() {
  const all = byTrader(), total = all.flatMap(t => t.quests), done = finished(total), lost = total.filter(q => statusOf(q.id) === 'failed').length;
  const row = (id, name, quests, line) => {
    const n = finished(quests), open = quests.filter(q => taken(q.id)).length, met = !line || you.profile.loyalty[id];
    return h('button.track-row.marked', { 'data-line': line, 'aria-current': view === id ? 'true' : null, 'data-k': `line-${id}`, onclick: () => see(id) },
      h('span.art', bullet(line || 'all', 28)), h('span.name', name), h('span.n', open || (met ? `${n}/${quests.length}` : 'Not met'), open > 0 && h('span.word', ' open')),
      h('span.track', h('i', { style: { transform: `scaleX(${quests.length ? n / quests.length : 0})` } })));
  };
  redraw(side,
    h('p.total', h('b', number(done)), ` of ${number(total.length)} quests finished`, lost > 0 && h('span.soft', `, ${lost} failed`)),
    row('open', 'All traders', total),
    all.map(t => row(t.id, t.name, t.quests, t.slug)));
}

// The plain list ------------------------------------------------------------
function drawList(first) {
  const wants = { open: q => ['open'].includes(statusOf(q.id)) || you.quests[q.id].likely, later: q => ['locked', 'hidden'].includes(statusOf(q.id)) && !you.quests[q.id].likely, done: q => ['done', 'failed'].includes(statusOf(q.id)) }, want = wants[filter];
  const groups = byTrader().map(t => ({ ...t, quests: t.quests.filter(want).sort((a, b) => (statusOf(a.id) === 'hidden') - (statusOf(b.id) === 'hidden') || taken(b.id) - taken(a.id) || a.opens_at - b.opens_at || b.reach - a.reach) })).filter(t => t.quests.length);
  const count = f => Object.values(game.tasks).filter(q => wants[f](q) && (f !== 'open' || taken(q.id))).length;
  const maybe = t => {
    const some = filter === 'open' ? t.quests.filter(q => statusOf(q.id) === 'hidden') : [], all = shown.has(t.id);
    return some.length > 0 && h('button.link.maybe', { 'data-k': `maybe-${t.id}`, 'aria-expanded': String(all), title: 'The game keeps the counters that open them to itself, so check with the trader', onclick: () => { all ? shown.delete(t.id) : shown.add(t.id); drawList(false); } },
      all ? 'Hide the ones that may be open' : `${number(some.length)} more may be open: see which`);
  };
  const row = q => {
    const state = you.quests[q.id], places = [...new Set(q.objectives.flatMap(o => o.raid && o.places.length < 5 ? o.places : []))], shut = state.status === 'open' && places.length > 0 && places.every(locked);
    const left = q.objectives.filter(o => !o.optional), have = left.filter(o => doneCount(o) >= o.count).length;
    const choice = state.status === 'open' && forkLine(q.id), why = state.why.filter(w => w.kind !== 'meet'); // the title says so for all of them
    const all = why.slice(0, 2).map((w, i) => (i ? reason(w).replace(/^(Reach|Finish|Fail|Accept) /, v => v.toLowerCase()) : reason(w)));
    return h('button.quest-row', { 'data-id': q.id, 'data-status': state.status, 'data-offer': state.offer, 'data-k': `q-${q.id}`, 'aria-current': chosen === q.id ? 'true' : null, onclick: () => open(q.id) },
      h('span.ring'), h('span.name', q.name),
      choice ? h('span.soft.fork-line', choice) : h('span.soft', state.status === 'hidden' ? 'Might be open, check in game' : why.length ? list(all) : state.offer ? 'Not accepted yet' : places.length ? `${list(places.slice(0, 3).map(p => game.maps[p].name))}${shut ? ', still locked' : ''}` : q.objectives.some(o => o.raid) ? 'Any map' : 'No raid needed'),
      h('span.n', filter === 'open' ? left.length > 1 ? `${have}/${left.length}` : '' : q.opens_at > 1 ? `Level ${q.opens_at}` : ''),
      h('span.n.soft', q.reach ? `leads to ${q.reach}` : ''));
  };
  const fill = () => redraw(main,
    h('header.bar', h('h1', { open: 'Open now', later: 'Not open yet', done: 'Finished' }[filter]),
      pick([['open', 'Open', count('open')], ['later', 'Later', count('later')], ['done', 'Finished', count('done')]], filter, f => { filter = f; main.scrollTop = 0; drawList(true); }, 'quests')),
    groups.length ? groups.map(t => h('section.group', { 'data-line': t.slug, 'data-id': `g-${t.id}` }, h('h2', bullet(t.slug, 26), t.name, !you.profile.loyalty[t.id] && filter === 'later' && h('span.soft', `Not met. ${t.opens}`)), t.quests.filter(q => filter !== 'open' || statusOf(q.id) === 'open' || shown.has(t.id)).map(row), maybe(t)))
      : filter === 'done' ? empty('No quests finished yet', 'Hand one in and it will be kept here.', null, 'other') : !count('later') ? empty('Every quest is finished', 'Nothing left to do for anybody.', null, 'other') : empty('Nothing open right now', 'Raise your level or a trader’s loyalty to open more.', null, 'other'));
  main.classList.remove('diagram');
  if (first) { fill(); enter(main.querySelectorAll('.quest-row'), { step: 14, limit: 26 }); } else travel(main, fill);
  drawn = null;
}

// The line diagram ----------------------------------------------------------
function drawDiagram(first) {
  const t = trader(view), quests = byTrader().find(x => x.id === view)?.quests || [];
  const rows = Math.max(4, Math.floor((main.clientHeight - TOP - 90) / STEP_Y));
  const plan = layout(quests, rows);
  const w = plan.columns * STEP_X + 140, height = TOP + plan.lanes * STEP_Y + 20;
  const map = h('div.map', { style: { width: `${w}px`, height: `${height}px` } });
  const lines = s('svg', { width: w, height, 'aria-hidden': 'true' });
  for (const band of plan.bands) {
    const x = band.from * STEP_X;
    lines.append(s('path', { d: `M${x + 8.5} 34V${height}`, class: 'tie' }));
    map.append(h('span.band', { style: { left: `${x + 8}px` } }, `Level ${band.level}`));
  }
  const links = [];
  for (const e of plan.edges) {
    const path = s('path', { d: e.d, class: 'link-line', pathLength: 1 });
    links.push({ ...e, node: path }); lines.append(path);
  }
  const stops = new Map();
  map.append(lines);
  for (const n of plan.nodes) {
    const other = n.quest.after.map(a => a.task).filter(id => quest(id).trader !== view);
    const node = h('button.station-stop', { 'data-id': n.quest.id, 'data-k': `s-${n.quest.id}`, style: { left: `${n.x}px`, top: `${n.y}px` }, onclick: () => open(n.quest.id), title: n.quest.name },
      h('span.bead'), h('span.label', n.quest.name),
      other.map(id => h('i.change', { 'data-line': lineOf(id), title: `Change here from ${trader(quest(id).trader).name}: ${quest(id).name}` })));
    stops.set(n.quest.id, node); map.append(node);
  }
  const you_ = h('div.you-are', h('span', 'You'));
  map.append(you_);
  const scroller = h('div.map-scroll.scroll', map);
  scroller.addEventListener('wheel', e => { if (!e.shiftKey && Math.abs(e.deltaY) > Math.abs(e.deltaX) && scroller.scrollHeight <= scroller.clientHeight + 2) { e.preventDefault(); scroller.scrollLeft += e.deltaY; } }, { passive: false });
  drag(scroller);
  const head = h('header.bar');
  main.classList.add('diagram'); main.dataset.line = t.slug;
  main.replaceChildren(head, scroller);
  drawn = { plan, links, stops, head, scroller, you: you_, trader: t, quests };
  dress(null, first);
  const front = plan.nodes.filter(n => statusOf(n.quest.id) === 'open').map(n => n.x);
  scroller.scrollLeft = Math.max(0, (front.length ? Math.min(...front) : 0) - 60);
  if (first && !calm.matches) {
    links.forEach(l => move(l.node, { strokeDasharray: ['0 1', '1 0'] }, { duration: 620, delay: 60 + l.column * 55, easing: 'cubic-bezier(.4,0,.2,1)' }));
    for (const n of plan.nodes) move(stops.get(n.quest.id).firstChild, { transform: ['scale(0)', 'none'] }, { duration: 420, delay: 40 + n.column * 55, easing: SPRING });
    for (const n of plan.nodes) move(stops.get(n.quest.id).children[1], { opacity: [0, 1] }, { duration: 300, delay: 160 + n.column * 55 });
  }
}

// Paint statuses on the diagram; when something just finished, let it run down the line.
function dress(moved) {
  const { plan, links, stops, head, you: flag, trader: t, quests } = drawn;
  const fresh = new Set(moved?.done || []), opened = new Set(moved?.opened || []);
  redraw(head, h('h1', t.name), h('span.soft', `${finished(quests)} of ${plural(quests.length, 'quest')}`),
    t.levels.length > 1 && h('span.loyal', 'Loyalty', stepper(you.profile.loyalty[t.id], { max: t.levels.length, text: you.profile.loyalty[t.id] || 'Not met', label: `${t.name} loyalty`, k: 'loyal', set: level => change({ op: 'trader', id: t.id, level }) })), !you.profile.loyalty[t.id] && h('span.soft', t.opens));
  for (const [id, node] of stops) {
    node.dataset.status = statusOf(id); node.classList.toggle('likely', !!you.quests[id].likely);
    if (id === chosen) node.setAttribute('aria-current', 'true'); else node.removeAttribute('aria-current');
    if (fresh.has(id)) move(node.firstChild, { transform: ['scale(1)', 'scale(1.7)', 'scale(1)'] }, { duration: 620 });
    if (opened.has(id)) move(node.firstChild, { transform: ['scale(.4)', 'none'] }, { duration: 620, delay: 420, easing: SPRING });
  }
  for (const l of links) {
    const lit = statusOf(l.from) === 'done';
    if (lit && l.node.dataset.lit !== 'true' && fresh.has(l.from)) move(l.node, { strokeDasharray: ['0 1', '1 0'] }, { duration: 560, easing: 'cubic-bezier(.5,0,.2,1)' });
    l.node.dataset.lit = lit;
  }
  const level = you.profile.level, next = plan.bands.findIndex(b => b.level > level);
  const x = next < 0 ? plan.columns * STEP_X + 40 : plan.bands[next].from * STEP_X;
  flag.style.transform = `translateX(${x - 2}px)`;
}

function drag(node) {
  let from = null;
  node.addEventListener('pointerdown', e => { if (e.button === 0 && !e.target.closest('button')) { from = [e.clientX, e.clientY, node.scrollLeft, node.scrollTop]; node.setPointerCapture(e.pointerId); node.classList.add('dragging'); } });
  node.addEventListener('pointermove', e => { if (from) { node.scrollLeft = from[2] - e.clientX + from[0]; node.scrollTop = from[3] - e.clientY + from[1]; } });
  for (const kind of ['pointerup', 'pointercancel']) node.addEventListener(kind, () => { from = null; node.classList.remove('dragging'); });
}

function see(id, first = true) {
  const old = view; view = id;
  drawSide();
  if (id === 'open') { delete main.dataset.line; drawList(first); } else drawDiagram(first);
  if (old !== id) main.scrollTop = 0;
}

function drawSheet() {
  if (!chosen) return;
  redraw(sheet, questSheet(chosen, { show: open, close: shut }));
}

function open(id) {
  const was = chosen, hidden = !root.classList.contains('with-sheet');
  chosen = id;
  if (view !== 'open' && quest(id).trader !== view) see(quest(id).trader);
  mark(was); mark(id);
  drawSheet(); sheet.scrollTop = 0;
  root.classList.add('with-sheet');
  if (hidden) move(sheet, { opacity: [0, 1], transform: ['translateX(36px)', 'none'] }, { duration: 420 });
  else if (was !== id) enter(sheet.children, { y: 8, step: 26 });
  const node = drawn?.stops.get(id);
  if (node) {
    const box = drawn.scroller, x = node.offsetLeft, y = node.offsetTop;
    if (x < box.scrollLeft + 40 || x > box.scrollLeft + box.clientWidth - 220 || y < box.scrollTop + 40 || y > box.scrollTop + box.clientHeight - 70)
      box.scrollTo({ left: x - box.clientWidth / 2 + 80, top: y - box.clientHeight / 2, behavior: calm.matches ? 'auto' : 'smooth' });
  }
}
function mark(id) { const n = id && main.querySelector(`[data-id="${id}"]`); if (n) { if (id === chosen) n.setAttribute('aria-current', 'true'); else n.removeAttribute('aria-current'); } }
function shut() { const was = chosen; chosen = null; root.classList.remove('with-sheet'); mark(was); }

export default {
  mount(node, params) {
    root = node;
    side = h('nav.side.scroll', { 'aria-label': 'Traders' }); main = h('div.main.scroll'); sheet = h('aside.plate.sheet.scroll', { 'aria-label': 'Quest' });
    root.append(side, main, sheet);
    if (params.quest) { view = quest(params.quest).trader; chosen = null; }
    see(view);
    enter(side.children, { y: 0, x: -14, step: 22 });
    if (params.quest || chosen) open(params.quest || chosen);
  },
  arrive(params) { if (params.quest) { if (view !== quest(params.quest).trader) see(quest(params.quest).trader); open(params.quest); } },
  update({ moved }) {
    drawSide();
    if (view === 'open') drawList(false);
    else if (drawn && moved?.undone === undefined && !factionChanged()) dress(moved);
    else drawDiagram(false);
    drawSheet();
  },
  escape() { shut(); },
  leave() { drawn = null; },
};
function factionChanged() { return byTrader().find(t => t.id === view)?.quests.length !== drawn.quests.length; }
