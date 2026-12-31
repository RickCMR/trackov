import { h, s, redraw, glyph, plural, number, roubles } from './dom.js';
import { move, roll, calm, LEAVE, SPRING } from './motion.js';
import { game, you, boot, change, undo, watch, tell, listen, get, post, quest, trader, lineOf } from './data.js';
import { icon, photo, pick, stepper } from './parts.js';
import { bullet, mark } from './marks.js';
import { badge } from './faces.js';
import { pass } from './mural.js';
import { closeOver, overlay } from './over.js';
import { openItem } from './item.js';
import { keepLine } from './keep.js';
import { counting, openCount, pasted } from './count.js';
import raid from './raid.js';
import quests from './quests.js';
import hideout from './hideout.js';
import stash from './stash.js';
import market from './market.js';
import arms from './arms.js';
import traders from './traders.js';
import journal from './journal.js';
import wall, { grow, shrink } from './wall.js';
import { menu, NAMES } from './menu.js';
import { sweep } from './sweep.js';
import './type.js';

const PAGES = { raid, quests, hideout, stash, market, arms, traders, journal, wall };
const stage = document.querySelector('#stage'), strip = document.querySelector('#strip');
let here = null, page = null, root = null, turn = 0, wanted = {}; // `page` is empty while the wedge is still passing

// The menu -----------------------------------------------------------------
const levelText = h('button.figure', { title: 'Click to type it', onclick: () => typeLevel() });
const levelStep = (sign, name) => h('button.step', { 'aria-label': `${name} level`, title: `${name} it by one, with Shift by ten`, onclick: e => level(sign * (e.shiftKey ? 10 : 1)) }, glyph(sign < 0 ? 'minus' : 'plus'));
const lower = levelStep(-1, 'Lower'), raise = levelStep(1, 'Raise');
const setLevel = n => ({ op: 'profile', level: Math.max(1, Math.min(game.maxLevel, n)) });
const level = by => change(() => setLevel(you.profile.level + by));
function typeLevel() {
  const input = h('input', { type: 'text', inputmode: 'numeric', maxlength: 2, value: you.profile.level, 'aria-label': 'Level' });
  let over = false;
  const done = keep => { if (over) return; over = true; const n = parseInt(input.value, 10); input.replaceWith(levelText); if (keep && n && n !== you.profile.level) change(setLevel(n)); };
  input.addEventListener('keydown', e => { if (e.key === 'Enter') done(true); if (e.key === 'Escape') { e.stopPropagation(); done(false); } });
  input.addEventListener('blur', () => done(true));
  levelText.replaceWith(input); input.focus(); input.select();
}
const person = () => s('svg', { viewBox: '0 0 12 12', width: 12, height: 12, 'aria-hidden': 'true' }, s('path', { d: 'M6 .5A2.700 2.700 0 1 0 6 5.900A2.700 2.700 0 1 0 6 .5ZM1 11.500L2.500 7H9.500L11 11.500Z', fill: 'currentColor' }));

const lamp = h('button.tool.lamp', { role: 'switch', 'aria-label': 'Lights', onclick: () => turnLights() }, s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' },
  s('path', { d: 'M11 0H13V4H15.500L21 11.500H3L8.500 4H11Z', fill: 'currentColor' }), s('path', { class: 'bulb', d: 'M9 12.800H15A3 3 0 0 1 9 12.800Z', fill: 'currentColor' }),
  s('path', { class: 'ray', d: 'M11.100 18H12.900V23.500H11.100ZM6 15.800L7.500 16.800L4.500 21.500L3 20.500ZM18 15.800L16.500 16.800L19.500 21.500L21 20.500Z', fill: 'currentColor' })), h('span', 'Lights'));

function drawStrip() {
  menu.draw(strip, { go, desk: h('div.desk',
    h('div.level', h('span', 'Level'), lower, levelText, raise),
    lamp,
    h('div.pair', h('button.tool', { onclick: openSearch, title: 'Press / to search' }, glyph('search'), h('span', 'Search')), h('button.tool', { onclick: openProfile }, person(), h('span', 'Profile')))) });
}

function counts() {
  if (!you.profile) return;
  roll(levelText, you.profile.level);
  lower.disabled = you.profile.level <= 1;
  raise.disabled = you.profile.level >= game.maxLevel;
  if (you.profile.ready) menu.counts();
}

export function go(name, params = {}) {
  if (name === here) { if (page) page.arrive?.(params); else Object.assign(wanted, params); return; }
  const was = here, old = root, way = was ? Math.sign(NAMES.indexOf(name) - NAMES.indexOf(was)) || 1 : 0, mine = ++turn;
  page?.leave?.();
  if (old) { old.inert = true; old.classList.add('leaving'); }
  here = name; page = root = null; wanted = { ...params };
  try { sessionStorage.setItem('page', name); } catch { /* private mode */ }
  menu.mark(name, !!was); pass(Math.max(0, NAMES.indexOf(name)), name === 'raid' || name === 'wall');
  const swap = from => {
    if (mine !== turn) return h('div');
    stage.querySelectorAll('.page').forEach(n => { if (n !== old) n.remove(); });
    root = h(`section.page.${name}`); if (from) root.dataset.from = from;
    stage.append(root); PAGES[name].mount(root, wanted); page = PAGES[name]; return root;
  };
  if (was === 'wall' && old) grow(old, name, swap); else if (name === 'wall' && old) shrink(old, was, swap); else sweep(old, way, swap);
}


// News --------------------------------------------------------------------
const newsroom = document.querySelector('#news');
const shown = {}; // at most one of a kind: what just happened, and an invitation that waits for you
function note(content, { kind = 'news', stay = 6500, undoes = false } = {}) {
  shown[kind]?.close(true);
  const box = h('div.plate.note', content);
  newsroom[kind === 'news' ? 'append' : 'prepend'](box);
  move(box, { opacity: [0, 1], transform: ['translateY(26px) rotate(-.6deg)', 'none'] }, { duration: 520, easing: SPRING });
  let timer;
  const close = quick => {
    if (shown[kind]?.box === box) delete shown[kind];
    clearTimeout(timer); box.inert = true;
    move(box, { opacity: [1, 0], transform: ['none', 'translateY(12px)'] }, { duration: quick ? 140 : 200, easing: LEAVE, fill: 'forwards' }).finished.catch(() => {}).then(() => box.remove());
  };
  const wait = () => { clearTimeout(timer); timer = setTimeout(close, stay); };
  box.addEventListener('click', e => { if (e.target.closest('[data-shut]')) close(); });
  box.addEventListener('pointerenter', () => clearTimeout(timer));
  box.addEventListener('pointerleave', wait);
  shown[kind] = { box, close, undoes };
  wait();
}
// Some news waits for you: you may be looking at another screen.
let returned = 0; // when you came back from the last raid
const invite = (mode, title, text, waiting) => {
  if (counting() || !you.profile?.ready) return;
  note([h('span', h('b', title), ' ', text), h('button.act', { 'data-shut': true, onclick: () => openCount(mode, waiting) }, 'Count it'), h('button.step', { 'data-shut': true, 'aria-label': 'Not now' }, glyph('cross'))], { kind: 'invitation', stay: 180000 });
};
const undoing = () => h('button.link', { onclick: undo }, 'Undo');

function announce({ moved, op, quiet }) {
  // Undo takes back the last thing you did, so an older offer to undo has to go.
  if (shown.news?.undoes) shown.news.close(true);
  if (!moved || quiet || !you.profile?.ready) return;
  if (op === 'undo') { note(h('span', moved.undone ? h('b', `Undone: ${moved.undone}`) : 'Nothing left to undo.')); return; }
  const parts = [];
  if (moved.done?.length > 1) parts.push(`${plural(moved.done.length, 'quest')} finished.`);
  if (moved.opened?.length === 1) parts.push(`${quest(moved.opened[0]).name} is open.`);
  else if (moved.opened?.length) parts.push(`${plural(moved.opened.length, 'quest')} opened.`);
  if (moved.failed?.length === 1 && moved.done?.length) parts.push(`${quest(moved.failed[0]).name} failed.`);
  else if (moved.failed?.length && op !== 'quest' || moved.failed?.length > 1) parts.push(`${plural(moved.failed.length, 'quest')} failed.`);
  if (!moved.label && !parts.length) return;
  note([h('span', moved.label && h('b', `${moved.label}. `), parts.join(' ')), !moved.many && undoing()], { undoes: !moved.many });
}

// Overlays ------------------------------------------------------------------
function openSearch() {
  if (!game.ready || !you.profile.ready) return;
  let chosen = 0, hits = [], turn = 0;
  const sells = r => (r.sell.to ? [roubles(r.sell.net), h('span.soft', r.sell.to === 'flea' ? 'flea market' : trader(r.sell.to).name)] : 'Nobody buys it');
  const input = h('input', { type: 'text', placeholder: 'Quest, item, weapon, map or boss', 'aria-label': 'Search', spellcheck: 'false', autocomplete: 'off' });
  const results = h('div.hits.scroll', { role: 'listbox' });
  const paint = () => results.querySelectorAll('.hit').forEach((n, i) => { n.setAttribute('aria-selected', String(i === chosen)); if (i === chosen) n.scrollIntoView({ block: 'nearest' }); });
  const open = hit => { if (!hit) return; closeOver?.(true); hit.go(); };
  const draw = () => {
    results.replaceChildren(...hits.map((hit, i) => h('button.hit', { role: 'option', onclick: () => open(hit), onpointermove: () => { if (chosen !== i) { chosen = i; paint(); } } }, hit.mark, h('span', hit.name, hit.says), h('span.where', hit.where))));
    if (!hits.length && input.value.trim()) results.replaceChildren(h('p.soft', { style: { padding: '14px' } }, 'Nothing by that name. Try fewer letters.'));
    paint();
  };
  async function look() {
    const text = input.value.trim().toLowerCase(), mine = ++turn;
    chosen = 0;
    if (!text) { hits = []; draw(); return; }
    const match = name => name.toLowerCase().includes(text);
    const rank = (a, b) => a.name.toLowerCase().indexOf(text) - b.name.toLowerCase().indexOf(text) || a.name.length - b.name.length || a.name.localeCompare(b.name, 'en', { numeric: true });
    const maps = Object.values(game.maps).filter(m => match(m.name)).map(m => ({ name: m.name, where: 'Map', mark: h('span.slot', mark(m.id, 28)), go: () => go('raid', { place: m.id }) }));
    const found = Object.values(game.tasks).filter(q => match(q.name) && you.quests[q.id].status !== 'other').sort(rank).slice(0, 12)
      .map(q => ({ name: q.name, where: trader(q.trader).name, mark: h('span.slot', { 'data-line': lineOf(q.id) }, bullet(lineOf(q.id), 28)), go: () => go('quests', { quest: q.id }) }));
    const bosses = Object.entries(game.bosses).filter(([, name]) => match(name)).map(([id, name]) => ({ name, where: 'Boss', mark: badge(id, 38), go: () => go('arms', { boss: id }) }));
    // A weapon called that comes before quests; one that only mentions it in the long name comes after.
    // Nobody remembers where the dashes go, so AK74, AK 74 and AK-74 are the same.
    const bare = t => t.toLowerCase().replace(/[\s-]+/g, ''), wanted = bare(text);
    const guns = wanted.length < 2 ? [] : Object.entries(game.guns).filter(([, g]) => bare(g.name).includes(wanted) || bare(g.short).includes(wanted))
      .map(([id, g]) => ({ name: g.name, short: g.short, where: 'Weapon', mark: photo(g), go: () => go('arms', { gun: id }) })).sort((a, b) => a.short.length - b.short.length || a.name.localeCompare(b.name, 'en', { numeric: true }));
    const called = g => g.short.split(/[\s-]+/).some((_, i, words) => bare(words.slice(i).join('')).startsWith(wanted));
    found.unshift(...bosses, ...guns.filter(called).slice(0, 5)); found.push(...guns.filter(g => !called(g)).slice(0, 5));
    hits = [...maps, ...found]; draw();
    if (text.length < 2) return;
    const more = await get(`/api/items?q=${encodeURIComponent(text)}`).catch(() => null);
    if (!more || mine !== turn) return;
    Object.assign(game.items, more.items);
    hits = [...maps, ...found, ...more.rows.slice(0, 14).map(r => ({ name: game.items[r.id].name, says: keepLine(r) || h('span.keep', h('span.soft', 'Nobody needs it')), where: sells(r), mark: icon(r.id, { small: true }), go: () => openItem(r.id) }))];
    draw();
  }
  input.addEventListener('input', look);
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); chosen = (chosen + (e.key === 'ArrowDown' ? 1 : -1) + hits.length) % (hits.length || 1); paint(); }
    if (e.key === 'Enter') open(hits[chosen]);
  });
  overlay(() => h('div.plate.search', { role: 'dialog', 'aria-label': 'Search' }, h('label.field', glyph('search'), input), results));
  input.focus();
}

// Which maps you can pick in game. Opening one opens all that come before it.
const mapsOpen = after => h('div.editions', Object.values(game.maps).filter(m => m.min <= game.maxLevel).sort((a, b) => a.turn - b.turn).map(m =>
  h('button', { 'aria-pressed': String(you.profile.maps[m.id]), 'data-k': `map-${m.id}`, title: you.profile.maps[m.id] ? '' : m.opens, onclick: async () => { await change({ op: 'map', id: m.id, open: !you.profile.maps[m.id] }, { quiet: true }); after?.(); } }, m.name)));

function openProfile() {
  if (!game.ready || !you.profile.ready) return;
  const box = h('div.plate.drawer.scroll', { role: 'dialog', 'aria-label': 'Profile' });
  const draw = () => {
    const p = you.profile, at = game.sync?.at, day = (t, o) => new Date(t * 1000).toLocaleString('en-US', { ...o, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
    const prestige = p.prestige < game.maxPrestige && h('section', h('h3', p.prestige ? `Prestige ${p.prestige}` : 'Prestige'), h('p.soft', { style: { 'margin-bottom': '10px' } },
      p.prestiged && [h('b', `The game says you reached prestige ${p.prestige + 1} on ${day(p.prestiged, { day: 'numeric', month: 'long' })}.`), h('br')],
      `Clears quests, items, hideout, level, traders and maps, as the game does. ${p.prestiged ? 'What you did after that still counts, and your' : 'Your'} raids stay in the journal.`), sure(`I reached prestige ${p.prestige + 1}`, 'Click again to start over', 'prestige'));
    redraw(box,
      h('h2', 'Profile'),
      p.prestiged && prestige,
      h('section', h('h3', 'Level'), stepper(p.level, { min: 1, max: game.maxLevel, label: 'level', k: 'level', set: n => change(setLevel(n), { quiet: true }) }), h('span.soft.beside', 'Shift for ten')),
      p.prestige > 0 && h('section', h('h3', 'Prestige you are at'), stepper(p.prestige, { max: game.maxPrestige, label: 'prestige', k: 'pr', set: n => change({ op: 'profile', prestige: n }, { quiet: true }) }), h('span.soft.beside', 'Only the number')),
      h('section', h('h3', 'Side'), pick([['USEC', 'USEC'], ['BEAR', 'BEAR']], p.faction, faction => change({ op: 'profile', faction }, { quiet: true }), 'side')),
      h('section', h('h3', 'Game edition'), h('div.editions', game.editions.map(name => h('button', { 'aria-pressed': String(name === p.edition), 'data-k': `ed-${name}`, onclick: () => change({ op: 'profile', edition: name }, { quiet: true }) }, name)))),
      h('section', h('h3', 'Trader loyalty'), h('div.rows', Object.values(game.traders).filter(t => t.levels.length > 1 && t.slug !== 'fence' || Object.values(game.tasks).some(q => q.trader === t.id)).map(t => {
        const now = p.loyalty[t.id];
        return h('div.row', { 'data-line': t.slug }, bullet(t.slug, 26), t.name,
          stepper(now, { max: t.levels.length, text: now ? String(now) : 'Not met', label: `${t.name} loyalty`, k: `ll-${t.slug}`, set: level => change({ op: 'trader', id: t.id, level }) }));
      }))),
      h('section', h('h3', 'Maps you can go to'), mapsOpen(), h('p.soft', { style: { 'margin-top': '10px' } }, game.logs ? 'They also open by themselves when you play there or meet the trader who comes with them.' : 'Opening one opens those before it.')),
      h('section', h('h3', 'Lights'), pick([[true, 'On'], [false, 'Off, for during a raid']], p.lights, turnLights, 'lights')),
      h('section', h('h3', 'Game data'),
        h('p.soft', { style: { 'margin-bottom': '10px' } }, game.sync?.busy ? 'Updating…' : game.sync?.error || (at ? `Updated ${day(at, { day: 'numeric', month: 'short' })}. Source: tarkov.dev` : 'Not downloaded yet.'),
          h('br'), game.logs ? 'Following the game logs for raids and quests.' : 'The game was not found, so everything is by hand.'),
        !game.logs && [findGame(), ' '],
        h('button.act.quiet', { 'data-k': 'sync', disabled: game.sync?.busy, onclick: () => post('/api/sync') }, 'Update now')),
      !p.prestiged && prestige,
      h('section', h('h3', 'New wipe'), h('p.soft', { style: { 'margin-bottom': '10px' } }, p.begun && [h('b', `The game says you started a new character on ${day(p.begun, { day: 'numeric', month: 'long' })}.`), ' What you did after that still counts.', h('br')], 'Clears quests, items, hideout, level, traders and maps. Your raids stay in the journal.'), sure('Start over', 'Click again to start over', 'reset')));
  };
  const sure = (label, again, op) => { let ready = false; const b = h('button.act.quiet', { 'data-k': op, onclick: () => { if (!ready) { ready = true; b.textContent = again; setTimeout(() => { ready = false; b.textContent = label; }, 4000); } else { closeOver?.(); change({ op }); } } }, label); return b; };
  const stop = watch(kind => { if (kind === 'state' || kind === 'sync') draw(); });
  draw();
  overlay(() => box, { from: 'translateX(40px)', onclose: stop });
}

// When neither the launcher nor Steam know about the game, you can point at its folder.
const findGame = () => window.pywebview?.api?.folder && h('button.act.quiet', { 'data-k': 'find', onclick: async () => { const folder = await window.pywebview.api.folder(); if (folder) post('/api/game', { folder }).catch(error => tell('error', error.message)); } }, 'Show me the game folder');

// First visit ---------------------------------------------------------------
const answer = { faction: null, edition: null }; // and the level and the prestige, once you touch them: the logs may know
function welcome() {
  const box = h('div.plate.welcome');
  const draw = () => redraw(box,
    h('h1', 'Before your first shift'),
    h('section', h('h3', 'Which side are you on?'), h('div.sides', ['USEC', 'BEAR'].map(f => h('button', { 'aria-pressed': String(answer.faction === f), 'data-k': f, onclick: () => { answer.faction = f; draw(); } }, f)))),
    h('section', h('h3', 'Which edition do you own?'), h('div.editions', game.editions.map(name => h('button', { 'aria-pressed': String(answer.edition === name), 'data-k': name, onclick: () => { answer.edition = name; draw(); } }, name)))),
    h('div.two', h('section', h('h3', 'Your PMC level'), stepper(answer.level ?? you.profile.level, { min: 1, max: game.maxLevel, label: 'level', k: 'lv', set: n => { answer.level = n; draw(); } })),
      game.maxPrestige > 0 && h('section', h('h3', 'Your prestige'), stepper(answer.prestige ?? you.profile.prestige, { min: 0, max: game.maxPrestige, label: 'prestige', k: 'pr', set: n => { answer.prestige = n; draw(); } }))),
    h('section', h('h3', 'Which maps can you choose in game?'), mapsOpen(draw)),
    !game.logs && h('section', h('h3', 'Where is the game?'), h('p.soft', { style: { 'margin-bottom': '10px' } }, 'It was not found on this PC. Trackov reads its logs to follow your raids and quests. Without them, you mark everything by hand.'), findGame()),
    h('button.act', { 'data-k': 'start', disabled: !(answer.faction && answer.edition), onclick: async () => {
      await change({ op: 'profile', ...answer }, { quiet: true });
      await move(box, { opacity: [1, 0], transform: ['none', 'translateX(-60px)'] }, { duration: 200, easing: LEAVE, fill: 'forwards' }).finished.catch(() => {});
      stage.replaceChildren(); start();
    } }, 'Start'));
  draw();
  // The logs may be telling meanwhile. A button must not change under your finger, so only when there is something to show.
  const about = () => JSON.stringify([you.profile.level, you.profile.prestige, you.profile.maps]);
  let shown = about();
  const stop = watch(kind => { if (!box.isConnected) stop(); else if (kind === 'state' && shown !== (shown = about())) draw(); });
  stage.replaceChildren(h('div.welcoming.scroll', box));
  move(box, { opacity: [0, 1], transform: ['translateY(30px)', 'none'] }, { duration: 600 });
}

function loading() {
  document.body.classList.add('fresh');
  const bar = h('i'), saying = 'Downloading quests, items and maps for PvE.', text = h('p.soft', saying);
  stage.replaceChildren(h('div.loading', h('h1', 'Printing the posters'), h('div.track', bar), text));
  const show = x => {
    if (!x) return;
    bar.style.transform = `scaleX(${x.total ? x.done / x.total : 0})`;
    if (!x.error) text.textContent = saying;
    else { redraw(text, x.error, ' Trying again shortly. ', h('button.link', { onclick: () => post('/api/sync') }, 'Try now')); }
  };
  show(game.sync);
  const stop = watch((kind, x) => { if (kind === 'sync') show(x); if (kind === 'catalog') stop(); });
}

// The room goes dark for a moment and comes back in the other colours.
let dusk = null;
async function lights() {
  if (!you.profile) return;
  const doc = document.documentElement, now = () => (you.profile.lights ? 'on' : 'off'), was = doc.dataset.lights;
  if (was === now() || dusk) return;
  if (was && !calm.matches) {
    dusk = h('i.dusk'); document.body.append(dusk);
    await fade(dusk, [0, 1], 120, 'steps(3)');
  }
  const on = now() === 'on';
  doc.dataset.lights = now();
  lamp.setAttribute('aria-checked', String(on)); lamp.title = on ? 'Turn the lights out for a raid. Press L' : 'Turn the lights back on. Press L';
  window.pywebview?.api?.lights?.(on); // the title bar follows
  if (!dusk) return;
  page?.dusk?.();
  await fade(dusk, [1, 0], 460, 'steps(8)');
  dusk.remove(); dusk = null; lights(); // in case it was pressed again meanwhile
}
const fade = (node, opacity, duration, easing) => Promise.race([node.animate({ opacity }, { duration, easing, fill: 'forwards' }).finished, new Promise(r => setTimeout(r, duration + 200))]);
function turnLights(on = !you.profile.lights) {
  you.profile.lights = on; lights();
  change({ op: 'profile', lights: on }, { quiet: true });
}

function start() {
  document.body.classList.toggle('fresh', !you.profile.ready);
  lights(); counts();
  if (!you.profile.ready) { welcome(); return; }
  let last; try { last = sessionStorage.getItem('page'); } catch { /* private mode */ }
  here = null; page = null; root = null;
  go(PAGES[last] ? last : 'wall'); // the wall when you open the app, the page you were on when the data changes
}

function again() { closeOver?.(true); page?.leave?.(); stage.replaceChildren(); here = page = root = null; start(); }

watch((kind, detail) => {
  if (kind === 'state') {
    lights(); counts();
    if (you.profile.ready && page) page.update?.(detail);
    else if (page) again(); // undone back to before the first shift
  }
  else if (kind === 'moved') announce(detail);
  else if (kind === 'prices') { if (you.profile?.ready) { counts(); page?.prices?.(); } }
  else if (kind === 'raid') { raid.raid(detail); if (page !== raid) page?.raid?.(detail); } // the map has to know even from another page
  else if (kind === 'where') { raid.where(detail); if (page !== raid && !closeOver && you.profile?.ready) go('raid'); } // a screenshot in raid asks where you are
  else if (kind === 'back' && detail.fate === 'died') returned = 0; // what you found stayed there
  else if (kind === 'back') { returned = Date.now(); invite('raid', `Back from ${game.maps[detail.map]?.name || 'the raid'}.`, 'Press Print Screen on your inventory and I add what you found.', false); }
  else if (kind === 'picture') invite(Date.now() - returned < 1200000 ? 'raid' : 'stash', detail.waiting > 1 ? `${detail.waiting} new screenshots.` : 'New screenshot.', '', true);
  else if (kind === 'error') note([h('b', 'That did not work.'), h('span', detail)]);
  else if (kind === 'note') note(detail);
  else if (kind === 'counting') shown.invitation?.close(true); // it has been taken up
  else if (kind === 'catalog') again();
});

addEventListener('keydown', e => {
  if (e.key === 'Escape') { if (closeOver) closeOver(); else page?.escape?.(); return; }
  const typing = e.target.closest?.('input, textarea');
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !typing && you.profile?.ready) { e.preventDefault(); undo(); return; }
  if (typing || e.ctrlKey || e.altKey || e.metaKey || !you.profile?.ready) return;
  if (e.key === '/' && !counting()) { e.preventDefault(); openSearch(); }
  if (e.key.toLowerCase() === 'l' && !e.repeat) turnLights();
  const n = Number(e.key);
  if (n >= 1 && n <= NAMES.length && !closeOver) go(NAMES[n - 1]);
  if (e.key === '0' && !closeOver) go('wall');
  if (!closeOver) page?.key?.(e);
});
addEventListener('paste', e => {
  const pictures = [...(e.clipboardData?.files || [])].filter(f => f.type.startsWith('image/'));
  if (pictures.length && you.profile?.ready) { e.preventDefault(); pasted(pictures); }
});
addEventListener('resize', () => { if (here) menu.mark(here, false); });
document.addEventListener('go', e => go(e.detail.page, e.detail));
document.addEventListener('contextmenu', e => { if (!e.target.closest('input, textarea')) e.preventDefault(); });

drawStrip();
listen();
boot().then(ready => ready ? start() : loading()).catch(error => { stage.replaceChildren(h('div.loading', h('h1', 'Could not start'), h('p', error.message))); });
addEventListener('pywebviewready', () => you.profile && window.pywebview.api.lights(!!you.profile.lights));
