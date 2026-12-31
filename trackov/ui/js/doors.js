// Doors and their keys: what opens with what, which keys the open quests ask for, and which are at hand.
import { h, glyph, list, plural, short } from './dom.js';
import { game, haveOf, quest, statusOf } from './data.js';
import { icon, owned } from './parts.js';
import { sign } from './signs.js';

export let picked = null;          // the key whose doors are shown on their own
let text = '';
export const pickKey = key => { picked = key; };
export const forgetKey = () => { picked = null; text = ''; };

const got = key => haveOf(key, false) > 0;
export const face = (key, asked) => (asked.has(key) ? 'asked' : got(key) ? 'unlocked' : 'locks');

// Everything that opens with a key: doors, and the containers that are locked (box is their row).
export const locks = data => data.lockRows ??= [
  ...data.locks.map(r => ({ x: r[0], y: r[1], level: r[2], key: r[3], title: r[4] })),
  ...data.containers.filter(r => r[6]).map(r => ({ x: r[0], y: r[1], level: r[2], key: r[6], title: data.titles[r[4]], box: r })),
];

// The doors to show. Those the open quests need are always there.
export const visible = (data, asked, all) => locks(data).filter(l => (picked ? l.key === picked : all || asked.has(l.key)));

const OVER = new Set(['done', 'failed', 'other']);
function reasons(key, place) {
  return Object.values(game.tasks).filter(q => !OVER.has(statusOf(q.id)) && q.keys.some(n => n.keys.includes(key) && (!n.places.length || n.places.includes(place))));
}

const some = (quests, most = 3) => list(quests.length > most ? [...quests.slice(0, most - 1).map(q => q.name), `${quests.length - most + 1} more`] : quests.map(q => q.name));
function cost(data, key) {
  const { price, uses } = data.keys[key];
  return [price ? `About ${short(price)} on the flea market` : 'Not sold on the flea market', uses === 1 ? 'works once' : uses > 0 && `${uses} uses`].filter(Boolean).join(', ');
}

// The lines about a key on the sign next to a door.
export function keyLines(key, data) {
  const why = reasons(key, data.id), now = why.filter(q => statusOf(q.id) === 'open'), later = why.filter(q => !now.includes(q));
  return [
    h('ul.may', h('li', { 'data-need': now.length > 0 && !got(key) }, icon(key, { small: true }), h('span', data.keys[key].name))),
    h('p', got(key) ? 'You have this key' : cost(data, key)),
    now.length > 0 && h('p', `Needed for ${some(now)}`),
    later.length > 0 && h('p.soft', `Later for ${some(later)}`),
  ];
}
export const describeDoor = (p, data, floor) => [h('b', p.title), floor && h('p.soft', floor), ...keyLines(p.key, data)];

const NOUN = { 'Locked door': 'door', 'Keycard door': 'door', 'Locked vehicle': 'vehicle door' };
function what(spots) {
  const count = new Map();
  for (const l of spots) { const n = NOUN[l.title] || l.title.toLowerCase(); count.set(n, (count.get(n) || 0) + 1); }
  return list([...count].map(([n, c]) => plural(c, n)));
}

// The page with every key of the map. show(key) marks its doors, seek(key) looks for the key itself.
export function drawDoors(data, asked, { show, seek, go }) {
  const by = new Map();
  for (const l of locks(data)) by.set(l.key, [...by.get(l.key) || [], l]);
  if (!by.size) return [h('section', h('p.soft', 'Nothing here opens with a key.'))];
  const rows = [...by].map(([key, spots]) => ({ key, spots, name: data.keys[key].name, why: reasons(key, data.id) }));
  rows.sort((a, b) => (b.why.length > 0) - (a.why.length > 0) || (data.keys[b.key].price || 0) - (data.keys[a.key].price || 0) || a.name.localeCompare(b.name));
  const row = ({ key, spots, name, why }) => {
    const open = picked === key, lies = data.goods.some(g => g[0] === key);
    return h('li.opens', { 'data-name': name.toLowerCase(), 'data-open': open },
      h('button.lock-name', { 'aria-pressed': String(open), 'data-k': `lock-${key}`, onclick: () => show(open ? null : key) }, icon(key, { small: true }),
        h('span', h('span.name', name), h('small', what(spots), !open && why.length > 0 && `, for ${some(why, 2)}`))),
      owned(key),
      open && h('div.lock-more',
        h('p.soft', cost(data, key)),
        why.length > 0 && h('p', why.some(q => statusOf(q.id) === 'open') ? 'Needed for ' : 'Later for ', why.slice(0, 6).flatMap((q, i) => [i ? ', ' : '', h('button.link', { 'data-k': `lock-q-${q.id}`, onclick: () => go(q.id) }, quest(q.id).name)])),
        lies && h('button.link', { 'data-k': 'lock-seek', onclick: () => seek(key) }, 'See where the key can lie')));
  };
  const part = (kind, title) => {
    const mine = rows.filter(r => face(r.key, asked) === kind);
    return mine.length > 0 && h('section.locks', h('h3', sign(kind), title), h('ul', mine.map(row)));
  };
  const parts = [part('asked', 'Your open quests need these'), part('unlocked', 'You have these'), part('locks', by.size > 1 ? 'Other keys' : 'The only key')].filter(Boolean);
  const none = h('p.soft', { hidden: true }, 'No key here has that name.');
  const sift = () => {
    const q = text.trim().toLowerCase();
    for (const p of parts) { for (const li of p.querySelectorAll('.opens')) li.hidden = !li.dataset.name.includes(q); p.hidden = !p.querySelector('.opens:not([hidden])'); }
    none.hidden = parts.some(p => !p.hidden);
  };
  sift();
  return [
    by.size > 8 && h('section', h('label.field', glyph('search'), h('input', { type: 'text', placeholder: 'Find a key or a room', 'aria-label': 'Find a key or a room', value: text, 'data-k': 'lock-find', spellcheck: 'false', oninput: e => { text = e.target.value; sift(); } }))),
    ...parts, none,
  ];
}
