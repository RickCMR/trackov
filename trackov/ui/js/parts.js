import { h, s, glyph, number, plural, list, roubles } from './dom.js';
import { settle, move, SPRING } from './motion.js';
import { game, you, change, quest, trader, lineOf, statusOf, doneCount, haveOf, reason, openLink, locked } from './data.js';
import { bullet, mark } from './marks.js';
import { fork, opens } from './keep.js';
import { closeOver } from './over.js';

// A picture that never arrived leaves its name instead of a hole.
export const nameless = (img, item) => img.replaceWith(h('span.noart', item?.short || item?.name || '?'));

export function icon(id, { small, title, big } = {}) {
  const item = game.items[id];
  const img = h('img', { alt: '', loading: 'lazy', decoding: 'async', draggable: 'false', onload: () => img.classList.add('in'), onerror: () => nameless(img, item) });
  img.src = `/img/${id}-${big ? 'grid-image' : 'icon'}.webp`;
  if (img.complete && img.naturalWidth) img.classList.add('in');
  return h(`span.item${small ? '.small' : ''}`, { title: title ?? item?.name ?? '', 'data-item': item ? id : null }, img);
}

// A weapon as it usually looks, printed in the inks of the app: dark for a sign, light for the wall.
export function photo(gun, ink = 'ink') {
  const img = h('img', { alt: '', loading: 'lazy', decoding: 'async', draggable: 'false', src: `/img/${gun.photo}-512.webp`, onload: () => img.classList.add('in'), onerror: () => nameless(img, { name: gun.label || gun.short }) });
  if (img.complete && img.naturalWidth) img.classList.add('in');
  return h(`span.photo.${ink}`, { 'data-item': game.items[gun.photo] ? gun.photo : null }, img);
}

// A row of options with a bar that slides under the chosen one.
export function pick(options, chosen, choose, label) {
  const root = h('div.pick', { role: 'group', 'aria-label': label });
  for (const [value, text, count] of options) {
    root.append(h('button', {
      'aria-pressed': String(value === chosen), 'data-k': `pick-${label}-${value}`,
      onclick: e => {
        root.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === e.currentTarget)));
        settle(root); choose(value);
      },
    }, text, count != null && h('small', number(count))));
  }
  root.append(h('i'));
  requestAnimationFrame(() => settle(root, false));
  return root;
}

export function stepper(value, { min = 0, max = 99999, text, label, k, set }) {
  let now = value; // quick clicks add up before the page is drawn again
  const jump = (e, by) => { now = Math.max(min, Math.min(max, now + by * (e.shiftKey ? 10 : 1))); set(now); };
  return h('span.stepper',
    h('button.step', { 'aria-label': `Less ${label}`, disabled: value <= min, 'data-k': `${k}-less`, onclick: e => jump(e, -1) }, glyph('minus')),
    h('b', text ?? String(value)),
    h('button.step', { 'aria-label': `More ${label}`, disabled: value >= max, 'data-k': `${k}-more`, onclick: e => jump(e, 1) }, glyph('plus')));
}

// What one costs, and where it comes from.
export const cost = way => way.price == null ? 'No price known' : `₽${way.price < 100 ? Math.max(1, Math.round(way.price)) : number(way.price)}`;

export function source(way) {
  if (way.how === 'flea') return `Flea market${way.open ? '' : ` from level ${way.level}`}${way.pack ? `, in packs of ${way.pack}` : ''}`;
  const after = way.task && game.tasks[way.task] ? `, after ${game.tasks[way.task].name}` : '';
  if (way.how === 'craft') return `Craft it at the ${game.hideout[way.from].name.toLowerCase()}, level ${way.level}${after}${way.find ? ', partly from things you find' : ''}`;
  if (!you.profile.loyalty[way.from]) return `Unlock ${trader(way.from).name} first`;
  return `${way.how === 'barter' ? 'Barter with ' : ''}${trader(way.from).name}, loyalty ${way.level}${after}${way.find ? ', for things you find' : ''}`;
}

// The same at a glance: the emblem and name of who has it, the loyalty it takes and the quest that comes first.
// An empty emblem is still locked. The whole sentence is there on hover.
export function seller(way, { price = true, link = true } = {}) {
  const by = way.how === 'flea' ? 'flea' : way.how === 'craft' ? null : trader(way.from).slug, task = way.task && game.tasks[way.task];
  const level = way.how === 'flea' ? !way.open && `Lvl ${way.level}` : way.how === 'craft' ? `Lvl ${way.level}` : `LL${way.level}`;
  const name = way.how === 'flea' ? 'Flea market' : way.how === 'craft' ? game.hideout[way.from].name : trader(way.from).name;
  const what = [way.how === 'barter' && 'Barter', by && by !== 'flea' && !you.profile.loyalty[way.from] && 'Not met yet'].filter(Boolean).join('. ');
  const see = e => { e.stopPropagation(); closeOver?.(true); document.dispatchEvent(new CustomEvent('go', { detail: { page: 'quests', quest: way.task } })); };
  return h('span.seller', { 'data-line': by, 'data-open': !!way.open, title: `${price ? `${cost(way)}. ` : ''}${source(way)}` },
    by ? bullet(by, 22) : mark('crafts', 22), h('span.who', name), h('b.loyal', { 'aria-label': source(way) }, level || ''), price && h('span.cost', way.price == null ? 'No price' : cost(way)),
    (what || task) && h('span.proviso', what, what && task && '. ', task && (link ? h('button', { 'data-k': `after-${way.task}`, onclick: see }, task.name) : task.name)));
}

const say = (questId, o, to) => change(() => ({ op: 'objective', quest: questId, id: o.id, count: Math.max(0, Math.min(o.count, to(doneCount(o)))) }), { quiet: true });

export function goal(questId, o, { still = false } = {}) {
  const done = statusOf(questId) === 'done' ? o.count : doneCount(o), full = done >= o.count;
  const control = o.count > 1
    ? h('span.dial', { 'data-full': full },
        h('button', { 'aria-label': `One less: ${o.text}`, 'data-k': `${o.id}-less`, disabled: still || !done, onclick: e => say(questId, o, n => n - (e.shiftKey ? 10 : 1)) }, glyph('minus')),
        h('button.n', { 'aria-label': `One more: ${o.text}`, title: full ? 'All of them' : 'Click to add one, Shift for ten', 'data-k': `${o.id}-more`, disabled: still || full, onclick: e => say(questId, o, n => n + (e.shiftKey ? 10 : 1)) }, `${number(done)}/${number(o.count)}`))
    : h('button.tick', { role: 'checkbox', 'aria-checked': String(full), 'aria-label': o.text, 'data-k': `${o.id}-tick`, disabled: still, onclick: e => {
        move(e.currentTarget, { transform: ['scale(.7)', 'none'] }, { duration: 360, easing: SPRING });
        say(questId, o, () => (full ? 0 : 1));
      } }, full && glyph('check'));
  return h('li.goal', { 'data-full': full, 'data-goal': o.id }, control,
    h('span.what', o.text, o.optional && h('span.soft', ' Optional.')),
    o.type === 'buildWeapon' && !full && h('button.link.with', { 'data-k': `${o.id}-build`, onclick: () => document.dispatchEvent(new CustomEvent('go', { detail: { page: 'arms', order: o.id } })) }, 'Find the cheapest build'),
    o.items.length > 0 && o.type !== 'findItem' && h('span.with', o.items.slice(0, 3).map(i => icon(i, { small: true })), o.items.length > 3 && h('span.soft', `or ${o.items.length - 3} more`)));
}

const VERDICT = {
  done: 'Finished', failed: 'Failed', open: 'Open now', locked: 'Not open yet', hidden: 'Check in game', other: 'For the other faction',
};

// Quests that shut the door on each other, side by side: what each gives and what it takes away.
function choice(id, jump) {
  const f = fork(id);
  if (!f) return null;
  const option = o => {
    const q = quest(o), paid = [q.xp && `${number(q.xp)} XP`, ...q.rewards.standing.map(([t, n]) => `${trader(t).name} ${n > 0 ? '+' : '−'}${Math.abs(n)}`)].filter(Boolean);
    const loot = q.rewards.items.filter(([i]) => game.items[i]), next = q.leads.filter(l => statusOf(l) !== 'other' && !f.either.includes(l) && !you.quests[l].why.some(w => w.kind === 'quest' && w.quest === o && w.want === 'failed'));
    const lost = [...new Set(q.lost.filter(l => !['done', 'failed', 'other'].includes(statusOf(l))).map(l => quest(l).name))];
    return h('li', { 'data-line': lineOf(o), 'data-this': o === id },
      o === id ? h('p.this', h('span.ring'), h('b', q.name), h('span.soft', 'this one')) : h('div', jump(o), h('p.soft', opens(o).replace(/^./, c => c.toUpperCase()))),
      paid.length > 0 && h('p', list(paid)),
      loot.length > 0 && h('ul.loot', loot.slice(0, 6).map(([i, n]) => h('li', icon(i, { small: true, title: `${game.items[i].name}, ${number(n)}` }), n > 1 && h('span', n >= 1000 ? `${Math.round(n / 1000)}k` : number(n))))),
      next.length > 0 && h('p.soft', `Leads to ${list(next.slice(0, 2).map(l => quest(l).name))}${next.length > 2 ? ` and ${next.length - 2} more` : ''}`),
      lost.length > 0 && h('p.lost', `Rules out ${lost.length > 3 ? `${list(lost.slice(0, 2))} and ${lost.length - 2} more` : list(lost)}`));
  };
  return h('section.fork',
    f.either.length > 0 && [h('h3', 'Finish only one of these'), h('p.soft', `${f.either.some(o => quest(o).after.some(n => n.task === id)) ? 'Accept this one and the choice appears. ' : ''}The first one you hand in fails ${f.either.length > 1 ? 'the others' : 'the other'} for good.`), h('ul.choice', [id, ...f.either].map(option))],
    f.first.length > 0 && [h('h3', 'Finish these first'), h('p.soft', `Handing this one in fails ${f.first.length > 1 ? 'them' : 'it'}.`), h('ul.jumps', f.first.map(o => h('li', jump(o))))],
    f.soon.length > 0 && [h('h3', 'Do it in time'), h('p.soft', `It fails as soon as you finish ${f.soon.length > 1 ? 'any of these' : 'this one'}.`), h('ul.jumps', f.soon.map(o => h('li', jump(o))))]);
}

export function questSheet(id, { show, close }) {
  const q = quest(id), state = you.quests[id], line = trader(q.trader);
  const finished = state.status === 'done', failed = state.status === 'failed', offered = state.status === 'hidden' || state.offer;
  const places = [...new Set(q.objectives.flatMap(o => (o.raid && o.places.length < 5 ? o.places : [])))], shut = state.status === 'open' && !state.offer && places.length && places.every(locked) ? places : [];
  const ready = q.objectives.every(o => o.optional || doneCount(o) >= o.count);
  const jump = other => h('button.jump', { 'data-line': lineOf(other), 'data-status': statusOf(other), 'data-k': `go-${other}`, onclick: () => show(other) },
    h('span.ring'), h('span', quest(other).name, quest(other).trader !== q.trader && h('span.soft', `, ${trader(quest(other).trader).name}`)));
  const loot = q.rewards.items.filter(([i]) => game.items[i]), opened = [...new Set(q.rewards.offers)].filter(i => game.items[i]);
  return [
    h('header.sheet-head', { 'data-line': line.slug },
      h('p', bullet(line.slug, 26), line.name, close && h('button.step', { 'aria-label': 'Close', onclick: close }, glyph('cross'))),
      h('h2', q.name),
      h('p.verdict', { 'data-status': state.status },
        state.offer ? 'Not accepted yet' : VERDICT[state.status], q.kappa && ', needed for Kappa', q.level > 1 && !finished && `, from level ${q.level}`)),
    state.why.length > 0 && h('ul.why', state.why.map(w => h('li', w.kind === 'quest' ? jump(w.quest) : w.kind === 'karma' ? h('button.link', { 'data-k': 'karma', onclick: () => document.dispatchEvent(new CustomEvent('go', { detail: { page: 'traders', trader: w.trader } })) }, reason(w)) : w.kind === 'meet' ? h('span', reason(w), h('span.soft.errand', trader(w.trader).opens)) : reason(w)))),
    state.offer && h('p.soft.aside', 'The game’s logs do not show it accepted. The trader may have it for you, or keep it for later.'),
    shut.length > 0 && h('p.soft.aside', `${list(shut.map(p => game.maps[p].name))} ${shut.length > 1 ? 'are' : 'is'} still locked. ${game.maps[shut.sort((a, b) => game.maps[a].turn - game.maps[b].turn)[0]].opens}`),
    state.status === 'hidden' && h('p.soft.aside', state.likely
      ? 'You have probably done enough. If it shows up in game, accept it here.'
      : 'The game keeps this counter to itself. When the quest shows up, accept it here.'),
    q.talk.length > 0 && !finished && !state.accepted && h('p.soft.aside', `It may start with a talk with ${list(q.talk)}.`),
    choice(id, jump),
    h('ul.goals', q.objectives.map(o => goal(id, o, { still: finished || failed }))),
    h('div.acts',
      finished || failed
        ? h('button.act.quiet', { 'data-k': 'reopen', onclick: () => change({ op: 'quest', id, status: null }) }, 'Reopen')
        : [
            offered && h('button.act', { 'data-k': 'accept', onclick: () => change({ op: 'quest', id, status: 'active' }) }, 'Accept'),
            h(`button.act${offered || !ready && state.status === 'locked' ? '.quiet' : ''}`, {
              'data-k': 'complete', title: state.status === 'locked' ? 'Also finishes the quests that come before it' : '',
              onclick: () => change({ op: 'quest', id, status: 'done' }),
            }, ready ? 'Hand in' : 'Complete'),
            q.can_fail && h('button.link', { 'data-k': 'fail', onclick: () => change({ op: 'quest', id, status: 'failed' }) }, 'Mark as failed'),
          ]),
    opened.length > 0 && h('section', h('h3', 'Lets you buy'), h('ul.loot', opened.map(i => h('li', icon(i, { small: true }))))),
    q.keys.some(k => k.keys.length) && h('section', h('h3', 'Keys'), h('ul.things', q.keys.flatMap(k => k.keys).map(k =>
      h('li', icon(k, { small: true }), h('span', game.items[k].name), owned(k))))),
    q.leads.length > 0 && h('section', h('h3', 'Leads to'), h('ul.jumps', q.leads.filter(o => statusOf(o) !== 'other').map(o => h('li', jump(o))))),
    (loot.length > 0 || q.xp > 0) && h('section', h('h3', 'Reward'),
      h('p', list([q.xp && `${number(q.xp)} XP`, ...q.rewards.standing.map(([t, n]) => `${trader(t).name} ${n > 0 ? '+' : ''}${n}`)].filter(Boolean))),
      h('ul.loot', loot.map(([i, n]) => h('li', icon(i, { small: true, title: `${game.items[i].name}, ${number(n)}` }), n > 1 && h('span', n >= 1000 ? `${Math.round(n / 1000)}k` : number(n)))))),
    q.wiki && h('button.link.out', { onclick: () => openLink(q.wiki) }, 'Open on the wiki'),
  ];
}

export function owned(key) {
  const have = haveOf(key, false) > 0;
  return h('button.own', { 'aria-pressed': String(have), 'data-k': `own-${key}`, onclick: () => change({ op: 'own', id: key, own: !have }, { quiet: true }) },
    have ? 'Got it' : 'Missing');
}

export const empty = (title, text, action, art) => h('div.empty', art && mark(art, 84), h('h2', title), h('p', text), action);
export { s, plural, roubles };
