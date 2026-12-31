// Who wants a thing, in few words: how many to keep, for which quest of which trader, and when that quest opens.
import { h, number, list } from './dom.js';
import { game, you, quest, trader, lineOf, statusOf, haveOf, karma } from './data.js';

// When a quest opens: the level always, and what else is missing once you have it.
export function opens(id) {
  const q = quest(id), { status, why } = you.quests[id];
  if (status === 'open') return 'open now';
  if (status === 'done' || status === 'failed') return status === 'done' ? 'finished' : 'failed';
  const level = q.opens_at > 1 ? `from ${q.about ? 'about ' : ''}level ${q.opens_at}` : '', bad = why.find(w => w.kind === 'karma');
  const more = bad ? `with ${karma(bad)}` : q.opens_at > you.profile.level ? '' : missing(why[0], you.quests[id].likely);
  return [level, more].filter(Boolean).join(', ');
}
function missing(w, likely) {
  if (w?.kind === 'quest') return { failed: `if you fail ${quest(w.quest).name}`, active: `once you accept ${quest(w.quest).name}` }[w.want] || `after ${quest(w.quest).name}`;
  if (w?.kind === 'loyalty') return `at ${trader(w.trader).name} loyalty ${w.level}`;
  if (w?.kind === 'meet') return `once you meet ${trader(w.trader).name}`;
  return likely || !w ? 'maybe open, check in game' : `after more quests for ${trader(w.trader).name}`;
}

export const who = f => (f.kind === 'quest'
  ? { name: quest(f.id).name, line: lineOf(f.id), more: `${trader(quest(f.id).trader).name}, ${opens(f.id)}` }
  : f.kind === 'slot' ? { name: game.hideout[f.id].name, line: null, more: `Hideout, where up to ${number(f.count)} fit` }
  : { name: `${game.hideout[f.id].name} ${f.level}`, line: null, more: `Hideout, ${['ready for it now', 'your next upgrade there', 'later on'][f.when]}` });

// What is still missing once the ones you have went to whoever comes first.
function owed(rows) {
  const out = [];
  for (const r of rows) {
    let have = r.have;
    for (const f of r.for) { const left = f.count - Math.min(have, f.count); have -= f.count - left; if (left) out.push({ ...f, left, fir: r.fir }); }
  }
  return out.sort((a, b) => a.when - b.when || (a.kind === 'quest' ? quest(a.id).opens_at : 0) - (b.kind === 'quest' ? quest(b.id).opens_at : 0));
}

// The verdict on a thing: how many to keep and for whom, or nothing at all.
export function keep({ id, needs, asked = [] }) {
  const mine = owed(needs.filter(r => r.of === 1)), others = owed(needs.filter(r => r.of > 1)), room = game.slots[id];
  const slot = room ? [{ kind: 'slot', id: room.station, count: room.room, left: room.room }] : []; // it goes inside a station
  if (mine.length) {
    const n = mine.reduce((sum, f) => sum + f.left, 0), raid = mine.reduce((sum, f) => sum + (f.fir ? f.left : 0), 0);
    return { text: `Keep ${number(n)}`, more: raid === n ? 'found in raid' : raid ? `${number(raid)} of them found in raid` : '', whole: raid === n, for: [...mine, ...others, ...slot], now: mine[0].when === 0 };
  }
  const use = asked[0];
  if (use) return { text: haveOf(id, false) ? 'Keep yours' : 'Keep one', more: use.why === 'key' ? 'as a key' : '', whole: true, for: asked.map(a => ({ kind: 'quest', id: a.quest, left: 1 })), now: statusOf(use.quest) === 'open' };
  if (others.length) return { text: 'Would do', more: others[0].fir ? 'found in raid' : '', for: [...others, ...slot], now: others[0].when === 0 };
  if (slot.length) return { text: 'Worth keeping', more: '', for: slot, now: false };
  return needs.length ? { text: 'You have enough', more: '', for: [], now: false } : null;
}

// The same in one line, for lists.
export function keepLine(d) {
  const k = keep(d);
  if (!k) return null;
  const first = k.for[0] && who(k.for[0]);
  return h('span.keep', { 'data-now': k.now }, h('b', k.text, k.more && (k.whole ? ` ${k.more}` : `, ${k.more}`)),
    first && h('span.whom', { 'data-line': first.line }, h('i.ring'), h('span', first.name, h('span.soft', `, ${first.more}`), k.for.length > 1 && h('span.soft', `, and ${k.for.length - 1} more`))));
}

// What the page knows by itself, without asking the server: enough for the map.
let index = null, from = null;
export function known(id) {
  if (from !== you.needs) {
    from = you.needs; index = new Map();
    for (const r of from.rows) for (const i of r.items) index.has(i) ? index.get(i).push(r) : index.set(i, [r]);
  }
  return { id, needs: index.get(id) || [] };
}
export const inWords = d => { const k = keep(d); return k?.for.length ? `${k.text}${k.more ? ` ${k.more}` : ''} for ${list(k.for.slice(0, 1).map(f => `${who(f).name} (${who(f).more})`))}${k.for.length > 1 ? ` and ${k.for.length - 1} more` : ''}` : ''; };

// Quests that shut the door on each other ------------------------------------
// Some quests are a second way out of another one: they only show up while that one is open.
const branch = (a, b) => quest(a).after.some(n => n.task === b && n.status.length === 1 && n.status[0] === 'active');
const twin = (a, b) => quest(a).name === quest(b).name;
const alive = id => !['done', 'failed', 'other'].includes(statusOf(id));
const once = ids => ids.filter((id, i) => ids.findIndex(o => twin(o, id)) === i);
export function fork(id) {
  const q = quest(id), some = ids => once(ids.filter(o => alive(o) && !twin(o, id)));
  if (!alive(id)) return null;
  const rival = o => q.shuts.includes(o) && q.fails.includes(o) || branch(id, o) || branch(o, id);
  const out = {
    either: some([...q.shuts, ...q.fails].filter(rival)), // only one of them can be finished
    first: some(q.shuts.filter(o => !rival(o))),          // these have to come before
    soon: some(q.fails.filter(o => !rival(o))),           // and this one before these
  };
  return out.either.length || out.first.length || out.soon.length ? out : null;
}
const names = ids => list(ids.map(o => quest(o).name)).replace(/ and ([^,]*)$/, ' or $1');
export function forkLine(id) {
  const f = fork(id);
  if (!f) return null;
  if (f.either.length) return `Choose: this or ${names(f.either)}`;
  if (f.first.length) return `Finish ${f.first.length > 2 ? `${f.first.length} others` : list(f.first.map(o => quest(o).name))} first`;
  return `Finish it before ${names(f.soon)}`;
}
