// Counting from screenshots: the pictures on the red side, what they show on the sheet, and nothing written until you say so.
import { h, s, redraw, glyph, number, plural, roubles, short } from './dom.js';
import { enter, travel } from './motion.js';
import { game, you, change, get, post, tell, watch } from './data.js';
import { icon, pick, stepper } from './parts.js';
import { overlay } from './over.js';
import { opens, who, known } from './keep.js';
import { word } from './type.js';

const CASH = new Set(['5449016a4bdc2d6f028b456f', '5696686a4bdc2da3298b456a', '569668774bdc2da2298b4568']);
let live = null; // the desk that is open, if any
// What a thing is, how many there are, the totals changed by hand and the ones read wrong.
// They outlive the desk, because you may leave it halfway to look something up.
const answers = new Map(), numbers = new Map(), edits = new Map(), wrong = new Set();
const forgetAll = () => { for (const x of [answers, numbers, edits, wrong]) x.clear(); };

export const counting = () => !!live;

// A stash seen through a viewfinder that goes down it one screen at a time.
function finder() {
  const C = 22, things = [[0, 0, 2, 2, 'p'], [2, 0, 1, 1, 'r'], [3, 0, 4, 2, 'd'], [7, 0, 1, 3, 'p'], [8, 0, 2, 2, 'r'], [2, 1, 1, 2, 'p'], [0, 2, 2, 1, 'd'], [3, 2, 2, 2, 'p'], [5, 2, 2, 1, 'r'], [8, 2, 1, 1, 'd'], [9, 2, 1, 2, 'p'],
    [0, 3, 3, 2, 'r'], [5, 3, 3, 1, 'd'], [8, 3, 1, 2, 'p'], [3, 4, 1, 1, 'd'], [4, 4, 4, 2, 'p'], [0, 5, 1, 2, 'p'], [1, 5, 2, 2, 'd'], [3, 5, 1, 3, 'r'], [8, 5, 2, 2, 'd'], [4, 6, 2, 2, 'r'], [6, 6, 2, 1, 'p'],
    [0, 7, 3, 1, 'p'], [6, 7, 4, 2, 'd'], [0, 8, 2, 2, 'd'], [2, 8, 1, 1, 'r'], [3, 8, 3, 2, 'p'], [6, 9, 1, 1, 'r'], [7, 9, 3, 1, 'p'], [2, 9, 1, 1, 'p']];
  const corner = (x, y, a, b) => `M${x + a * 20} ${y}H${x}V${y + b * 20}`, w = 10 * C + 1, tall = 5 * C + 1;
  return s('svg', { class: 'finder', viewBox: `-12 -12 ${w + 24} ${10 * C + 25}`, 'aria-hidden': 'true' },
    s('g', { fill: 'none', stroke: 'currentColor', 'stroke-opacity': .22 }, Array.from({ length: 11 }, (_, i) => s('path', { d: `M${i * C + .5} 0V${10 * C + 1}M0 ${i * C + .5}H${w}` }))),
    things.map(([x, y, a, b, ink]) => s('rect', { class: ink, x: x * C + 2.5, y: y * C + 2.5, width: a * C - 4, height: b * C - 4 })),
    s('g', { class: 'sight' }, s('rect', { class: 'lit', x: 0, y: 0, width: w, height: tall }), s('path', { d: [corner(-6, -6, 1, 1), corner(w + 6, -6, -1, 1), corner(-6, tall + 6, 1, -1), corner(w + 6, tall + 6, -1, -1)].join('') })));
}

const key = text => h('kbd', text);

export function openCount(mode = 'stash', waiting = false) {
  if (!game.ready || !you.profile.ready) return;
  if (live) { live.turn(mode); return; } // `waiting`: there are new screenshots, and they are the reason to come
  let state = null, all = false, clear = true, weighed = null, more = false, asking = null, ticket = 0, seen = 0, drawn = false;
  let typed = '', found = []; // the name being written for a thing nobody recognised, and what goes by it
  const side = h('aside.tin.scroll'), main = h('div.count-main.scroll'), foot = h('footer.count-foot'), files = h('input', { type: 'file', accept: 'image/*', multiple: true, hidden: true, onchange: () => { send([...files.files]); files.value = ''; } });
  const box = h('div.recount', { role: 'dialog', 'aria-label': 'Count from screenshots' }, side, h('div.plate.count-sheet', main, foot), files);

  // What the pictures say, with your corrections on top.
  const mine = () => (state?.things || []).filter(t => mode === 'stash' || !t.stash && (all || t.fir));
  const what = t => (answers.has(t.id) ? answers.get(t.id) : wrong.has(t.id) ? null : t.item);
  function rows() {
    const out = new Map();
    for (const t of mine()) {
      const item = what(t);
      if (!item || CASH.has(item)) continue;
      const k = `${item}:${t.fir ? 1 : 0}`, r = out.get(k) || out.set(k, { k, item, fir: t.fir, count: 0 }).get(k);
      r.count += numbers.get(t.id) ?? t.count;
    }
    for (const r of out.values()) if (edits.has(r.k)) r.count = edits.get(r.k);
    return [...out.values()];
  }
  const unknown = t => (!t.sure || wrong.has(t.id)) && !answers.has(t.id), uncounted = t => !t.counted && !numbers.has(t.id) && what(t) && !CASH.has(what(t));
  const doubts = () => mine().filter(t => unknown(t) || uncounted(t));
  const matters = t => wrong.has(t.id) || (unknown(t) ? [t.item, ...t.others] : [what(t)]).some(i => i && known(i).needs.length);
  const reading = () => state?.shots.some(x => x.state === 'waiting' || x.state === 'reading');

  async function weigh() {
    const ask = ++ticket, list_ = rows().filter(r => r.count);
    const answer = list_.length ? await post('/api/stock/weigh', { mode, clear, rows: list_ }).catch(error => (tell('error', error.message), null)) : { rows: [], missing: 0 };
    if (ask !== ticket || live !== desk || !answer) return;
    weighed = answer; draw();
  }
  async function load() {
    const fresh = await get('/api/stock').catch(() => null);
    if (!fresh || live !== desk) return;
    Object.assign(game.items, fresh.items); state = fresh;
    if (!state.shots.length) forgetAll();
    await weigh();
  }
  const ask = body => post('/api/stock', body).then(fresh => { if (live !== desk) return; Object.assign(game.items, fresh.items); state = fresh; return weigh(); }).catch(error => tell('error', error.message));
  async function send(pictures) {
    for (const p of pictures) {
      if (!p.type.startsWith('image/')) continue;
      const answer = await fetch(`/api/stock/picture?name=${encodeURIComponent(p.name && p.name !== 'image.png' ? p.name : 'Pasted picture')}`, { method: 'POST', body: p });
      if (!answer.ok) tell('error', (await answer.json().catch(() => ({}))).error || 'The picture did not arrive.');
    }
    load();
  }

  // The red side ------------------------------------------------------------------------
  const TOLD = { waiting: 'Waiting', reading: 'Reading', empty: 'No stash in it', bad: 'Not a picture I can read', offline: 'The item pictures did not download. Check the connection and add it again' };
  function drawSide() {
    const shots = state?.shots || [], step = state?.step;
    redraw(side,
      h('h1', { 'aria-label': 'Count' }, word('Count')),
      pick([['stash', 'The whole stash'], ['raid', 'Back from a raid']], mode, v => turn(v), 'count-mode'),
      shots.length > 0 && h('ol.shots', shots.map((x, i) => h('li', { 'data-state': x.state }, h('b', String(i + 1)),
        h('span', x.state === 'read' ? plural(x.things, 'thing') : TOLD[x.state], h('span.soft', x.name)),
        h('button.step', { 'aria-label': `Remove picture ${i + 1}`, 'data-k': `drop-${x.id}`, onclick: () => ask({ op: 'drop', id: x.id }) }, glyph('cross')), x.state === 'reading' && h('i')))),
      step?.what === 'icons' && step.total > 0 && h('p.learning', `Learning ${step.total > 1000 ? 'what everything looks like, only this once' : 'what the new things in the game look like'}: ${number(step.done)} of ${number(step.total)}.`),
      state?.waiting > 0 && h('button.act.tin-act', { 'data-k': 'recent', onclick: () => ask({ op: 'recent' }) }, `Read ${plural(state.waiting, 'recent screenshot')}`),
      h('button.act.quiet', { 'data-k': 'files', onclick: () => files.click() }, 'Choose pictures'),
      h('p.soft', 'You can also paste them or drop them here.'),
      mode === 'stash' && state?.parts > 1 && !shots.some(x => x.state === 'waiting' || x.state === 'reading') && h('p.learning', `The pictures of the stash do not join up: they make ${state.parts} parts. If some rows are in two of them, they count twice. Take one more that shows the rows in between.`),
      shots.length > 1 && h('button.link', { 'data-k': 'again', onclick: () => { forgetAll(); ask({ op: 'clear' }); } }, 'Start again'),
      state && !state.letters && h('p.soft', 'The game was not found on this computer, so names, numbers and the found in raid mark cannot be read.'));
  }

  // The sheet ----------------------------------------------------------------------------
  function how() {
    const steps = mode === 'stash'
      ? [['Open your stash in the game', 'Start at the top. Open the cases you want counted too.'], ['Press ', key('Print Screen')], ['Scroll down and press it again', 'Leave three rows of the last picture in sight, down to the end.']]
      : [['Stay on your inventory after the raid', 'Do it before you move anything to the stash.'], ['Press ', key('Print Screen')], ['Scroll your gear if it does not fit', 'What is already in the stash is not counted.']];
    return h('div.how', h('div', h('h2', mode === 'stash' ? 'Show me the stash' : 'What did you bring?'),
      h('ol', steps.map(([a, b]) => h('li', h('div', b instanceof Node ? h('p', a, b) : h('p', a), !(b instanceof Node) && h('p.soft', b))))),
      h('p.soft', state?.watching ? 'The pictures show up here by themselves as you take them.' : 'Then choose the pictures, or paste them here.')), finder());
  }

  const look = t => h('img', { alt: 'As it looks in your picture', src: `/cut/${t.id}.webp`, style: { width: `${Math.min(t.w, 3) * 62}px` } });
  function candidate(t, id) {
    return h('button.guess', { 'aria-pressed': String(what(t) === id && answers.has(t.id)), 'data-k': `g-${t.id}-${id}`, onclick: () => { answers.set(t.id, id); asking = null; weigh(); } }, icon(id, { small: true }), h('span', game.items[id].name));
  }
  function doubt(t) {
    if (!unknown(t)) {
      const say = n => { numbers.set(t.id, n); weigh(); };
      return h('li.doubt', { 'data-t': t.id }, look(t), h('div', h('p', `How many ${game.items[what(t)].name}?`),
        h('div.guesses', stepper(t.count, { min: 1, label: game.items[what(t)].name, k: `m-${t.id}`, set: n => { t.count = n; draw(); } }), h('button.act.quiet', { 'data-k': `ok-${t.id}`, onclick: () => say(t.count) }, 'That many'))));
    }
    const some = [!wrong.has(t.id) && t.item, ...t.others].filter(Boolean).slice(0, 5);
    const names = h('div.guesses', found.map(id => candidate(t, id)));
    const search = async e => {
      typed = e.target.value; const text = typed.trim();
      const answer = text.length < 2 ? { items: {}, rows: [] } : await get(`/api/items?q=${encodeURIComponent(text)}`).catch(() => null);
      if (!answer || text !== typed.trim()) return;
      Object.assign(game.items, answer.items); found = answer.rows.slice(0, 5).map(r => r.id);
      (main.querySelector(`[data-t="${t.id}"] .names`) || names).replaceChildren(...found.map(id => candidate(t, id)));
    };
    names.classList.add('names');
    return h('li.doubt', { 'data-t': t.id }, look(t),
      h('div', h('p', some.length ? some.length > 1 ? 'Which one is it?' : 'Is it this?' : 'What is this?', t.count > 1 && h('span.soft', ` ${number(t.count)} of them`)), h('div.guesses', some.map(id => candidate(t, id))),
        asking === t.id ? [h('label.field', glyph('search'), h('input', { type: 'text', placeholder: 'Its name', value: typed, 'data-k': `q-${t.id}`, 'aria-label': 'Name of the thing', oninput: search })), names]
          : h('p.other', h('button.link', { 'data-k': `s-${t.id}`, onclick: () => { asking = t.id; typed = ''; found = []; draw(); main.querySelector(`[data-k="q-${t.id}"]`)?.focus(); } }, some.length ? 'Something else' : 'Say what it is'), h('button.link', { 'data-k': `x-${t.id}`, onclick: () => { answers.set(t.id, null); weigh(); } }, 'Leave it out'))));
  }

  const amount = (r, some) => {
    const parts = some.filter(x => x.item === r.item);
    return parts.map(p => h('span.amount', stepper(p.count, { label: `${game.items[r.item].name}${p.fir ? ', found in raid' : ''}`, k: `n-${p.k}`, set: n => { edits.set(p.k, n); weigh(); } }), p.fir && h('span.tick-of', { title: 'Found in raid' }, glyph('check'))));
  };
  // The reader can be sure of something and still be wrong.
  const amiss = r => h('button.link.amiss', { 'data-k': `no-${r.item}`, title: 'Look at the picture and say what it is', onclick: () => {
    for (const t of mine().filter(x => what(x) === r.item)) { answers.delete(t.id); wrong.add(t.id); }
    for (const fir of [0, 1]) edits.delete(`${r.item}:${fir}`);
    weigh().then(() => main.scrollTo({ top: 0, behavior: 'smooth' }));
  } }, 'Not this');
  function owner(r) {
    const f = r.for[0], a = r.asked[0], x = f ? who(f) : a && { name: game.tasks[a.quest].name, more: opens(a.quest), line: game.traders[game.tasks[a.quest].trader].slug };
    if (!x) return null;
    const rest = r.for.length + r.asked.length - 1;
    return h('span.whom', { 'data-line': x.line }, h('i.ring'), h('span', x.name, h('span.soft', `, ${x.more}`), rest > 0 && h('span.soft', `, and ${rest} more`)));
  }
  function results() {
    const some = rows(), none = some.filter(r => !r.count && !some.some(x => x.item === r.item && x.count)).filter((r, i, all) => all.findIndex(x => x.item === r.item) === i), unsure = doubts(), first = unsure.filter(matters), rest = unsure.filter(t => !matters(t));
    const keep = (weighed?.rows || []).filter(r => r.keep > 0), sell = (weighed?.rows || []).filter(r => r.keep < r.count).map(r => ({ ...r, left: r.count - r.keep })).sort((a, b) => b.sell.net * b.left - a.sell.net * a.left);
    const total = some.reduce((n, r) => n + r.count, 0), kept = keep.reduce((n, r) => n + r.keep, 0), worth = sell.reduce((n, r) => n + r.sell.net * r.left, 0);
    const soon = r => Math.min(9, ...r.for.map(f => f.when), ...(r.asked.length ? [2] : []));
    return [
      h('header.totals', h('div', h('b', number(total)), h('span', total === 1 ? 'thing' : 'things')), h('div', h('b', number(kept)), h('span', 'to keep')), h('div', h('b', number(total - kept)), h('span', worth ? `nobody needs, worth ${short(worth)}` : 'nobody needs'))),
      unsure.length > 0 && h('section.doubts', h('h2', first.length ? `Have a look at ${first.length === 1 ? 'this one' : `these ${first.length}`}` : 'Hard to tell'),
        first.length > 0 && h('ul', first.map(doubt)),
        rest.length > 0 && (more ? h('ul', rest.map(doubt)) : h('p.soft', `${first.length ? `${number(rest.length)} more` : plural(rest.length, 'thing')} ${rest.length === 1 ? 'is' : 'are'} hard to tell, but no quest wants what ${rest.length === 1 ? 'it looks' : 'they look'} like. `, h('button.link', { 'data-k': 'rest', onclick: () => { more = true; draw(); } }, 'Look at them anyway')))),
      keep.length > 0 && h('section', h('h2', 'Keep'), h('ul.lot', keep.sort((a, b) => soon(a) - soon(b)).map(r => h('li', { 'data-id': `k-${r.item}` }, icon(r.item), h('div', h('span.named', h('b', game.items[r.item].name), amiss(r)), owner(r)),
        h('span.verdict', r.keep < r.count ? h('b', `Keep ${number(r.keep)}`) : r.count > 1 ? h('b', 'Keep all') : h('b', 'Keep it')), h('span.amounts', amount(r, some)))))),
      sell.length > 0 && h('section', h('h2', mode === 'raid' ? 'Free to sell' : 'Nobody needs these'), h('p.soft', 'No quest or upgrade asks for them, but crafts and barters may.'),
        h('ul.lot.sell', sell.map(r => h('li', { 'data-id': `s-${r.item}` }, icon(r.item, { small: true }), h('div', h('span.named', h('b', game.items[r.item].name), amiss(r)), h('span.soft', r.sell.to ? `${roubles(r.sell.net)}${r.left > 1 ? ' each' : ''}, ${r.sell.to === 'flea' ? 'flea market' : game.traders[r.sell.to].name}` : 'Nobody buys it', r.raid && '. Quests want it found in raid')),
          r.keep ? h('span.amounts', h('b', `${number(r.left)} spare`)) : h('span.amounts', amount(r, some)))))),
      none.length > 0 && h('section', h('h2', 'Left out'), h('ul.lot.sell', none.map(r => h('li', { 'data-id': `n-${r.k}` }, icon(r.item, { small: true }), h('div', h('b', game.items[r.item].name)), h('span.amounts', amount(r, some)))))),
    ];
  }
  function drawFoot() {
    const some = rows(), n = some.reduce((sum, r) => sum + r.count, 0);
    foot.hidden = !some.length;
    if (!some.length) return;
    const left = doubts().filter(matters).length;
    redraw(foot,
      h('div', mode === 'raid' ? pick([[false, 'Found in raid only'], [true, 'Everything I carry']], all, v => { all = v; weigh(); }, 'count-all')
        : weighed?.missing > 0 ? [h('p', `${plural(weighed.missing, 'thing')} you had counted ${weighed.missing === 1 ? 'is' : 'are'} not in the pictures`), pick([[true, 'Take off'], [false, 'Leave as it was']], clear, v => { clear = v; weigh(); }, 'count-clear')]
          : h('p.soft', 'These become your counts. You can undo it.')),
      left > 0 && h('span.soft', `${number(left)} still to look at`),
      h('button.act', { 'data-k': 'apply', disabled: reading() || !n, onclick: apply }, reading() ? 'Reading' : mode === 'raid' ? `Add ${plural(n, 'thing')}` : `Set ${plural(n, 'thing')}`));
  }
  function draw() {
    if (live !== desk) return;
    drawSide(); drawFoot();
    const has = mine().length > 0, first = has && !drawn;
    const fill = () => redraw(main, has ? results() : state?.shots.length && !reading() ? [h('div.none', h('h2', mode === 'raid' && state.things.length ? 'Nothing found in raid' : 'I see no stash here'), h('p', mode === 'raid' && state.things.length ? 'These pictures show nothing you carry with the found in raid mark.' : 'Take the picture with the stash open and nothing on top of it.'),
      mode === 'raid' && state.things.some(t => !t.stash) && !all && h('button.act', { 'data-k': 'all', onclick: () => { all = true; weigh(); } }, 'Count everything I carry')), how()] : how());
    if (first) { fill(); enter(main.querySelectorAll('.totals > div, .doubt, .lot > li'), { step: 18, limit: 30 }); } else if (seen && has) travel(main, fill); else fill();
    drawn = has; seen = mine().length;
  }
  async function apply(e) {
    const button = e.currentTarget; button.disabled = true;
    const moved = await change({ op: 'stock', mode, clear: mode === 'stash' && clear, rows: rows().filter(r => r.count) });
    if (moved) { forgetAll(); close(); } else button.disabled = false;
  }
  function turn(v) { if (v === mode) return; mode = v; drawn = false; weighed = null; weigh(); }

  // Coming and going -----------------------------------------------------------------------
  let close = () => {};
  const drop = e => { e.preventDefault(); box.classList.remove('over'); if (e.type === 'drop') send([...e.dataTransfer.files]); else if (e.type === 'dragover') box.classList.add('over'); };
  for (const kind of ['dragover', 'dragleave', 'drop']) box.addEventListener(kind, drop);
  const desk = { turn, send };
  live = desk; tell('counting');
  const stop = watch(kind => { if (kind === 'stock') load(); });
  overlay(shut => { close = shut; return box; }, { from: 'translateY(40px)', onclose: () => { live = null; stop(); post('/api/stock', { op: 'close' }).catch(() => {}); } });
  draw();
  ask({ op: 'open' }).then(() => waiting && state?.waiting && ask({ op: 'recent' }));
}

// A picture pasted anywhere goes to the desk.
export function pasted(pictures) {
  if (!live) openCount();
  live?.send(pictures);
}
