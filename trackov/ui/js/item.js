// One thing and all there is to know about it. It opens over any page, from the search or from its picture.
import { h, glyph, redraw, number, plural, list, roubles, short } from './dom.js';
import { calm, enter, move } from './motion.js';
import { game, you, change, get, quest, trader, lineOf, statusOf, haveOf, hold, holdRow, tell, watch } from './data.js';
import { cost, icon, owned, photo, seller, source, stepper } from './parts.js';
import { closeOver, overlay } from './over.js';
import { mark } from './marks.js';
import { keep, opens, who } from './keep.js';

const go = (page, detail) => { closeOver?.(true); document.dispatchEvent(new CustomEvent('go', { detail: { page, ...detail } })); };
const whose = to => (to === 'flea' ? 'Flea market' : trader(to).name);

const jump = id => h('button.jump', { 'data-line': lineOf(id), 'data-status': statusOf(id), 'data-k': `ask-${id}`, onclick: () => go('quests', { quest: id }) },
  h('span.ring'), h('span', quest(id).name, h('span.soft', `${trader(quest(id).trader).name}, ${opens(id)}`)));

// The answer first: keep it or not.
function verdict(d) {
  const k = keep(d);
  if (!k) return d.money ? 'Money is money' : 'No quest or upgrade left needs it';
  if (!k.for.length) return 'You have all you need';
  const first = who(k.for[0]);
  return `${k.text === 'Would do' ? 'It would do' : k.text}${k.more ? `${k.whole || k.text === 'Would do' ? '' : ','} ${k.more}` : ''}. ${k.for.length > 1 ? 'First' : 'It is'} for ${first.name}: ${first.more}`;
}

const inside = d => `up to ${number(d.fits.room)} fit in the ${game.hideout[d.fits.station].name}`;
function needs(d) {
  if (!d.needs.length && !d.asked.length) {
    const some = haveOf(d.id);
    return !d.money && h('section', h('h3', 'You have'), h('div.owed', h('div.tally', stepper(some, { label: d.name, k: 'have-spare', min: haveOf(d.id, true), set: count => hold(d.id, false, count) }), h('span.soft', d.fits ? inside(d) : some ? 'free to sell' : 'none counted'))));
  }
  const row = r => h('div.owed', { 'data-full': r.have >= r.need },
    h('div.tally', stepper(r.have, { text: `${number(r.have)} of ${number(r.need)}`, label: d.name, k: `have-${r.key}`, min: r.extra, set: count => holdRow(r, count) }),
      h('span.soft', [r.of > 1 ? `this or ${plural(r.of - 1, 'other thing')}` : '', r.fir ? 'found in raid' : ''].filter(Boolean).join(', '))),
    h('ul.why', r.for.map(f => h('li', f.kind === 'quest' ? jump(f.id)
      : h('button.jump', { 'data-k': `up-${f.id}`, onclick: () => go('hideout', { station: f.id }) }, h('span.ring'), h('span', who(f).name, h('span.soft', who(f).more))), h('b', `× ${number(f.count)}`)))));
  return h('section', h('h3', 'Who needs it'), d.needs.map(row),
    d.asked.length > 0 && h('ul.why.uses-it', { 'data-alone': !d.needs.length }, d.asked.slice(0, 6).map(a => h('li', h('div', jump(a.quest), h('p.soft', a.why === 'key' ? 'Opens a door on the way' : a.why))))),
    d.asked.length > 6 && h('p.soft', `And ${plural(d.asked.length - 6, 'more quest')}`),
    d.fits && h('p.soft', `Besides, ${inside(d)}.`));
}

function worth(d) {
  const q = d.quote, size = d.w * d.h, each = q.sell.net / size;
  if (d.money) return null;
  const rows = [
    q.sell.to && [`Sell it to ${q.sell.to === 'flea' ? 'the flea market' : whose(q.sell.to)}`, roubles(q.sell.net)],
    ...q.traders.filter(t => t.to !== q.sell.to).slice(0, 2).map(t => [whose(t.to), roubles(t.net)]),
    q.sell.to !== 'flea' && (q.banned ? ['Flea market', 'Not sold there'] : q.flea && [q.level ? `Flea market, from level ${q.level}` : 'Flea market, before the fee', roubles(q.flea)]),
  ].filter(Boolean);
  return h('section.worth', h('h3', 'Worth'),
    q.sell.net > 0 ? h('p.sum-up', h('b', roubles(each)), h('span', size > 1 ? `per cell, ${size} cells` : 'in a single cell')) : h('p', 'Nobody buys it'),
    d.beats != null && h('div.scale-of', h('span.track', h('i', { style: { left: `${d.beats * 100}%` } })), h('p.soft', d.beats > .5 ? `Better per cell than ${Math.round(d.beats * 100)}% of the loot in the maps` : `${Math.round((1 - d.beats) * 100)}% of the loot in the maps is worth more per cell`)),
    h('dl.prices', rows.map(([name, n]) => [h('dt', name), h('dd', n)])));
}

const LESS = 4;
function ways(d, open, more) {
  const seen = new Set(), rows = d.ways.filter(w => { const k = `${cost(w)} ${source(w)}`; return !seen.has(k) && seen.add(k); }), some = open.ways ? rows : rows.slice(0, LESS);
  return h('section', h('h3', 'Get it'),
    rows.length ? h('ul.ways', some.map(w => h('li', { 'data-off': !w.open }, h('span.sellers', seller(w)), w.whole && h('span', 'Complete'))))
      : !d.money && h('p.soft', d.places.length ? 'Nobody sells it. You have to find it.' : 'Nobody sells it, and it is not known to lie anywhere.'),
    rows.length > some.length && h('button.link', { 'data-k': 'more-ways', onclick: () => more('ways') }, `Show ${rows.length - some.length} more`),
    d.rewards.length > 0 && h('p.soft.aside', `Also a reward for ${d.rewards.length > 3 ? plural(d.rewards.length, 'quest') : list(d.rewards.map(q => quest(q).name))}.`));
}

function uses(d, open, more, show) {
  if (!d.uses.length) return null;
  const some = open.uses ? d.uses : d.uses.slice(0, LESS);
  const where = u => (u.how === 'craft' ? `${game.hideout[u.from].name} ${u.level}` : `${trader(u.from).name}, loyalty ${u.level}`);
  return h('section', h('h3', 'Turn it into'), h('ul.turns', some.map(u => h('li', { 'data-off': !u.open }, h('button', { 'data-k': `to-${u.makes}-${u.how}-${u.from}-${u.level}`, onclick: () => show(u.makes) }, icon(u.makes, { small: true }),
    h('span', h('b', game.items[u.makes].name, u.count > 1 && ` × ${number(u.count)}`), h('span.soft', `${where(u)}. ${u.tool ? 'You keep it' : `Takes ${number(u.takes)}`}${u.find ? ', and things you find' : ''}`)),
    u.profit != null && h('span.n', { title: 'Profit' }, `${u.profit > 0 ? '+' : ''}${short(u.profit)}`))))),
  d.uses.length > some.length && h('button.link', { 'data-k': 'more-uses', onclick: () => more('uses') }, `Show ${d.uses.length - some.length} more`));
}

function places(d, open, more) {
  const opens = d.opens.length > 0 && h('section', h('h3', 'Opens'), h('p', list(d.opens.map(([m, n]) => `${n > 1 ? plural(n, 'lock') : 'a door or box'} on ${game.maps[m].name}`)).replace(/^./, c => c.toUpperCase())), h('p.soft', 'Do you have it? ', owned(d.id)));
  if (!d.places.length) return opens;
  const most = Math.max(...d.places.map(p => p.loose || 0), 1), full = Math.max(...d.places.map(p => p.boxes), 1), loose = d.places.some(p => p.loose);
  const some = open.places ? d.places : d.places.slice(0, 6);
  return [opens, h('section.lies', h('h3', 'Where it turns up'),
    h('ul.haunts', some.map(p => h('li', h('button', { 'data-k': `on-${p.map}`, onclick: () => go('raid', { place: p.map, seek: d.id }) }, h('span.name', mark(p.map, 20), game.maps[p.map].name),
      h('span.n', p.loose ? plural(p.loose, 'spot') : plural(p.boxes, 'container')), h('span.track', h('i', { style: { transform: `scaleX(${loose ? p.loose / most : p.boxes / full})` } })))))),
    d.places.length > some.length && h('button.link', { 'data-k': 'more-places', onclick: () => more('places') }, `Show ${plural(d.places.length - some.length, 'more map')}`),
    d.held.length > 0 && h('p.soft.source', `Best containers: ${list(d.held.map(([title, n, seen]) => `${title.toLowerCase()} (${n} of ${number(seen)})`))}. Counted from the ${d.raids.raids} practice raids that come with the game; the live odds are not public.`))];
}

const LINKS = { gun: 'Rounds it fires', round: 'Compare with other rounds', gear: 'Compare with other gear' };

export async function openItem(id) {
  let d = null, open = {}, turn = 0;
  const trail = [];
  const load = async key => {
    const mine = ++turn;
    const found = await get(`/api/item/${key}`).catch(error => { tell('error', error.message); });
    if (!found || mine !== turn) return false;
    Object.assign(game.items, found.items); d = found;
    return true;
  };
  if (!await load(id)) return;
  const box = h('div.plate.card.scroll', { role: 'dialog', 'aria-label': 'Item' });
  const show = async key => { trail.push(d.id); if (await load(key)) { open = {}; draw(true); } else trail.pop(); };
  const back = async () => { if (await load(trail.at(-1))) { trail.pop(); open = {}; draw(true); } };
  const more = what => { open[what] = true; draw(false); };
  const draw = first => {
    const page = d.page && Object.entries(d.page)[0];
    redraw(box,
      h('header.card-head', d.page?.gun && game.guns[d.page.gun] ? photo(game.guns[d.page.gun]) : icon(d.id, { big: true }), h('div',
        trail.length > 0 && h('button.link.back', { 'data-k': 'back', onclick: back }, glyph('back'), game.items[trail.at(-1)].name),
        h('h2', d.name), h('p.verdict', verdict(d))),
        h('button.step', { 'aria-label': 'Close', onclick: () => closeOver?.() }, glyph('cross'))),
      h('div.card-body',
        h('div', needs(d), worth(d), page && h('button.link', { 'data-k': 'page', onclick: () => go('arms', { [page[0]]: page[1] }) }, LINKS[page[0]])),
        h('div', ways(d, open, more), uses(d, open, more, show)),
        h('div', places(d, open, more))));
    for (const column of box.querySelectorAll('.card-body > div')) column.hidden = !column.childElementCount;
    if (!first) return;
    box.scrollTop = 0;
    enter(box.querySelectorAll('.card-body section'), { y: 10, step: 40, delay: 60 });
    const at = box.querySelector('.scale-of i');
    if (at && !calm.matches) move(at, { left: ['0%', at.style.left] }, { duration: 760, delay: 180 });
    box.querySelectorAll('.lies .track i').forEach((n, i) => move(n, { transform: ['scaleX(0)', n.style.transform] }, { duration: 560, delay: 160 + i * 40 }));
  };
  const stop = watch(kind => { if (kind === 'state') load(d.id).then(good => good && draw(false)); });
  overlay(() => box, { onclose: stop });
  draw(true);
}

// Any picture of a thing leads to its card, unless it is part of a button with its own job.
document.addEventListener('click', e => {
  const picture = e.target.closest?.('[data-item]');
  if (picture && !picture.closest('button, .recount')) openItem(picture.dataset.item);
});
