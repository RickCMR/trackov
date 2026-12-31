import { h, redraw, released, glyph, duration, plural, list } from './dom.js';
import { enter, travel, move } from './motion.js';
import { game, get, post, tell } from './data.js';
import { pick, empty } from './parts.js';
import { mark } from './marks.js';

let root, main, raids = [], history = [], clock, who = 'all', live = null; // what the raid under way looks like, before the logs are sure
// Accepted this and that, and completed the other.
function told(labels) {
  const by = new Map();
  for (const l of [...labels].reverse()) { const [, verb, what] = l.match(/^(Accepted|Completed|Failed|Met) (.+)$/) || [null, '', l]; by.set(verb, [...(by.get(verb) || []), what]); }
  return [...by].map(([verb, what]) => `${verb ? `${verb} ` : ''}${verb ? list(what) : what.join('. ')}.`).join(' ');
}
const SIDES = { pmc: 'PMC', scav: 'Scav' };
const mine = () => (who === 'all' ? raids : raids.filter(r => r.side === who));
// The game closed halfway through, and for it that raid never was.
const counts = r => r.outcome !== 'cut';
const amended = new Set();
const day = t => new Date(t * 1000).toLocaleDateString('en-US', { weekday: 'long', day: 'numeric', month: 'long' });
const time = t => new Date(t * 1000).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const adrift = r => !r.ended && Date.now() / 1000 - r.started > 5400; // no raid lasts that long: its log went away before it ended
const length = r => (adrift(r) ? 0 : (r.ended || Date.now() / 1000) - r.started);
const mapName = r => game.maps[r.map]?.name || (r.map === 'ground-zero-tutorial' ? 'Tutorial' : r.map ? r.map.replaceAll('-', ' ') : 'Unknown map');

const place = r => (r.map === 'ground-zero-tutorial' ? 'ground-zero' : r.map);

async function save(r, change) {
  Object.assign(r, change);
  try { raids = (await post('/api/raid', { id: r.id, outcome: r.outcome, note: r.note, side: r.side })).raids; await released(); if (root?.isConnected) { drawSide(); drawList(false); } } catch (error) { tell('error', error.message); }
}

// Out of the journal, with a way back for a while.
async function remove(r, gone = true) {
  try { raids = (await post('/api/raid', { id: r.id, gone })).raids; } catch (error) { tell('error', error.message); return; }
  if (root?.isConnected) { drawSide(); drawList(false); }
  if (gone) tell('note', [h('span', h('b', `${mapName(r)}, ${time(r.started)}. `), 'Out of the journal.'), h('button.link', { 'data-shut': true, onclick: () => remove(r, false) }, 'Put it back')]);
}

let side;
function drawSide() {
  const some = mine().filter(counts), total = some.reduce((n, r) => n + length(r), 0), maps = new Map();
  // A Scav has nothing to lose, so each side has its own figure.
  const lived = (Object.keys(SIDES).some(s => some.some(r => r.side === s && r.outcome)) ? Object.keys(SIDES) : [null]).map(s => {
    const rated = some.filter(r => r.outcome && (!s || r.side === s)), n = rated.filter(r => r.outcome === 'survived').length;
    return rated.length > 0 && h('p.lived', h('b', `${n} of ${rated.length}`), ` survived${s && who === 'all' ? ` as a ${SIDES[s]}` : ''}`);
  });
  for (const r of some) { const m = maps.get(mapName(r)) || { name: mapName(r), id: place(r), time: 0, raids: 0 }; m.time += length(r); m.raids++; maps.set(m.name, m); }
  const rows = [...maps.values()].sort((a, b) => b.time - a.time), most = rows[0]?.time || 1;
  redraw(side,
    h('h1', plural(some.length, 'raid')),
    raids.length > 0 && pick([['all', 'All', raids.filter(counts).length], ...Object.entries(SIDES).map(([s, name]) => [s, name, raids.filter(r => r.side === s && counts(r)).length])], who, s => { who = s; drawSide(); main.scrollTop = 0; drawList(true); }, 'side'),
    h('div', h('p.soft', `${duration(total)} on the ground.`), lived),
    rows.length > 0 && h('figure.bars', h('figcaption', 'Time on each map'), rows.map(m => h('div.bar-row', { title: `${m.name}: ${duration(m.time)} in ${plural(m.raids, 'raid')}` },
      h('span.marked', mark(m.id, 20), m.name), h('span.track', h('i', { style: { width: `${Math.max(1.5, m.time / most * 100)}%` } }), h('b', duration(m.time)))))));
}

function drawList(first) {
  const note = document.activeElement; // not :focus, which stops matching when you go back to the game with a note half written
  if (!first && note?.matches('.trip-row input') && main.contains(note)) { // you are writing: the list waits
    if (!note.dataset.waits) { note.dataset.waits = '1'; note.addEventListener('blur', () => { delete note.dataset.waits; setTimeout(() => released().then(() => root?.isConnected && drawList(false))); }, { once: true }); }
    return;
  }
  if (!raids.length) { main.replaceChildren(empty('No raids yet', game.logs ? 'Play one. The journal reads the game’s own logs and fills itself in.' : 'The journal fills itself in from the game’s logs, and the game was not found. You can show me its folder in Profile.', null, 'end-of-the-line')); return; }
  if (!mine().length) { main.replaceChildren(empty(`No raids as a ${SIDES[who]}`, 'If one of them was, click on its side in the list to change it.', null, 'end-of-the-line')); return; }
  const days = [];
  for (const r of mine()) { const d = day(r.started); if (days.at(-1)?.d !== d) days.push({ d, rows: [] }); days.at(-1).rows.push(r); }
  const fill = () => redraw(main, days.map(({ d, rows }) => {
    const from = rows.at(-1).started, turnedIn = who === 'scav' ? [] : history.filter(c => c.source === 'game' && day(c.at) === d);
    return h('section.day', h('h2', d), rows.map(r => {
      const note = h('input', { type: 'text', value: r.note, placeholder: 'Add a note', 'aria-label': `Note for ${mapName(r)} at ${time(r.started)}`, maxlength: 500, 'data-k': `note-${r.id}`, onchange: e => save(r, { note: e.target.value }), onkeydown: e => { if (e.key === 'Enter') e.target.blur(); } });
      const other = r.side === 'pmc' ? 'scav' : 'pmc';
      const cut = !counts(r);
      return h('div.trip-row', { 'data-id': r.id, 'data-side': r.side, 'data-cut': cut || null }, h('span.when', time(r.started)), h('span.bead'), h('span.name.marked', mark(place(r), 26), mapName(r)),
        h('button.which-side', { 'data-k': `side-${r.id}`, title: r.side ? `Change to ${SIDES[other]}` : 'The logs do not say. Click to choose', 'aria-label': `Side: ${SIDES[r.side] || 'unknown'}. Change it`, onclick: () => save(r, { side: other }) }, SIDES[r.side] || 'Side?'),
        h('span.n', r.ended ? duration(length(r)) : adrift(r) ? h('span', { title: 'The logs do not say when it ended' }, '?') : h('b.now', 'In raid')),
        h('span.ended', cut && !amended.has(r.id) ? h('button.cut', { 'data-k': `cut-${r.id}`, title: 'The game closed before the raid was over, so it kept nothing of it. Not counted here either. Click if it did end', onclick: () => { amended.add(r.id); drawList(false); } }, 'Cut short') : (r.ended || adrift(r)) && pick([['survived', 'Survived'], ['ran', 'Ran'], ['died', 'Died']], r.outcome, outcome => save(r, { outcome: r.outcome === outcome ? null : outcome }), `end-${r.id}`)), note,
        (r.ended || adrift(r)) && h('button.step.away', { 'data-k': `gone-${r.id}`, 'aria-label': `Remove ${mapName(r)}, ${time(r.started)}`, title: 'Remove this raid', onclick: () => remove(r) }, glyph('cross')));
    }), turnedIn.length > 0 && h('p.soft.turned', told(turnedIn.map(c => c.label))));
  }));
  if (first) { fill(); enter(main.querySelectorAll('.trip-row'), { step: 24 }); } else travel(main, fill);
}

async function load(first) {
  try {
    [{ raids }, history] = await Promise.all([get('/api/raids'), get('/api/history')]);
    await released();
    if (!root?.isConnected) return;
    for (const r of raids) if (!r.side && live?.id === r.id) r.side = live.side;
    drawSide(); drawList(first);
    if (first) side.querySelectorAll('.bar-row i').forEach((n, i) => move(n, { transform: ['scaleX(0)', 'none'] }, { duration: 620, delay: 120 + i * 60 }));
  } catch (error) { tell('error', error.message); }
}

export default {
  mount(node) { root = node; side = h('aside.side.scroll'); main = h('div.main.scroll'); root.append(side, main); load(true); clock = setInterval(() => { if (raids[0] && !raids[0].ended) drawSide(); }, 30000); },
  update() { load(false); },
  raid(raid) { live = raid; load(false); },
  leave() { clearInterval(clock); },
};
